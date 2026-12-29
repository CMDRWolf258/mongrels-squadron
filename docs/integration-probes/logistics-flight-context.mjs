// Offline source assessment. No account, journal files, network, or writes.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {fileURLToPath,pathToFileURL} from 'node:url';
import path from 'node:path';
const root=process.env.MONGREL_ASSESSMENT_SITE||fileURLToPath(new URL('../../',import.meta.url));
const scout=process.env.MONGREL_ASSESSMENT_SCOUT||path.join(root,'standalone','scout');
await import(pathToFileURL(path.join(root,'js','multi-commodity-operation.js')).href);
const {calculate,pack}=globalThis.MongrelMultiCommodityOperation;
const context={mode:'direct',phase:'origin',strategy:'ready',confirmed:true,
  title:'Synthetic operation',origin:'Synthetic Origin',destination:'Synthetic Destination',
  transferAccess:true,finalAccess:true};
const manifest=[
 {commodity:'Platinum',priority:'high',target:300,origin:50,aboard:0,staged:0,delivered:0},
 {commodity:'Gold',priority:'normal',target:100,origin:0,aboard:0,staged:0,delivered:0}
];
const plan=calculate(context,manifest);
assert.equal(plan.missing,350);
const composition=pack(plan.stages.acquisition,150);
assert.equal(composition.total,350);
assert.equal(composition.loads,3);
assert.equal(composition.batches[0].items[0].tons,150);
assert.equal(calculate({...context,confirmed:false},manifest).stages.direct[0].tons,0);
const carrier=calculate({...context,mode:'carrier',carrier:'Synthetic Carrier',free:'200'},
  manifest.map((x,i)=>i?x:{...x,origin:30,aboard:20}));
assert.equal(carrier.aboard,20);
assert.equal(carrier.missing,350);
assert.equal(carrier.rows[0].loadNow,30);
assert.equal(carrier.stages.unloading[0].tons,0);
const cargo=[
 {name:'$Platinum_Name;',count:80,stolen:0},
 {name:'platinum',count:20,missionId:123,stolen:0},
 {name:'platinum',count:20,stolen:10},
 {name:'gold',count:100,stolen:40},
 {name:'drones',count:10,stolen:0}
];
const synthetic={cargo:{source:'journal',timestamp:'2026-12-28T12:00:00Z',count:230,items:cargo}};
const python=String.raw`
import json,sys
from inventory_comparison import standalone_totals,free_space,commodity_key
from mission_observation import cargo_needs
value=json.load(sys.stdin)['cargo']
rows=value['items']
totals=standalone_totals(value)
assert totals=={'drones':10,'gold':100,'platinum':120}
assert free_space(300,value['count'])==70
assert standalone_totals({**value,'count':231}) is None
assert commodity_key('$Platinum_Name;')==commodity_key('Platinum')
mission={'commodity':'platinum','commodityName':'Platinum','missionId':123,'faction':'Synthetic Faction',
 'count':100,'delivered':0,'acceptedAt':'2026-12-28T10:00:00Z','wing':True,
 'destinationSystem':'Synthetic System','destinationStation':'Synthetic Port',
 'localisedName':'Synthetic mission','name':'Synthetic mission'}
group=cargo_needs([mission],rows)[0]
assert group['inHold']==100 and group['missionReservedInHold']==20 and group['sharedInHold']==80
assert group['stillNeeded']==0 and group['delivered']==0
# This is an assessment-only arithmetic fixture, not a replacement allocator.
# Untagged legal cargo is physically present, not free of other obligations.
legal={}
for row in rows:
    key=commodity_key(row['name'])
    if key!='drones' and not row.get('missionId'):
        legal[key]=legal.get(key,0)+row['count']-row.get('stolen',0)
assert legal=={'gold':60,'platinum':90}
print(json.dumps({'totalHold':value['count'],'freeSpace':free_space(300,value['count']),
    'observedTotals':totals,'untaggedLegalIllustration':legal,
    'missionAllocation':{key:group[key] for key in ('inHold','missionReservedInHold','sharedInHold','delivered','stillNeeded')}}))
`;
const result=spawnSync(process.env.PYTHON||'python3',['-c',python],{
  input:JSON.stringify(synthetic),encoding:'utf8',env:{...process.env,PYTHONPATH:scout}});
assert.equal(result.status,0,result.stderr);
const report=JSON.parse(result.stdout);
assert.equal(report.untaggedLegalIllustration.platinum,90);
assert.equal(report.missionAllocation.sharedInHold,80);
assert.equal(plan.missing,350); // unrelated journal observations did not mutate the advisory plan
console.log(JSON.stringify({stageTons:composition.total,plannedLoads:composition.loads,
  plannedHold:composition.hold,carrierCustody:carrier.aboard,carrierLoadNow:carrier.rows[0].loadNow,
  ...report},null,2));
console.log('PASS: packing, custody separation, real Scout aggregation and mission allocation, alias, invalid manifest and no delivery inference.');
