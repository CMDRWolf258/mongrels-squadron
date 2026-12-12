import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const readJson = path => JSON.parse(readFileSync(path,'utf8'));

const bgs=readJson('data/elite-knowledge-bgs.json');
const missions=readJson('data/elite-knowledge-crime-missions.json');
const salvage=readJson('data/elite-knowledge-salvage-piracy.json');
const assistantContext=readFileSync('lib/assistant-context.js','utf8');

const byId=(data,id)=>data.entries.find(entry=>entry.id===id);

for(const id of [
  'bgs-war-odyssey-settlement-resolution',
  'bgs-war-draw-assets-remain',
  'bgs-war-missions-need-combat-for-war-state',
]){
  assert.ok(byId(bgs,id),id+' should exist in the BGS knowledge pack');
}

const settlement=byId(bgs,'bgs-war-odyssey-settlement-resolution');
assert.match(settlement.ruleOfThumb,/overall war victory/i);
assert.match(settlement.ruleOfThumb,/Odyssey settlements/i);
assert.ok(settlement.details.some(row=>/nobody fights/i.test(row)),'Settlement entry should explain untouched settlements');

const abandon=byId(missions,'missions-failure-abandonment');
assert.match(abandon.ruleOfThumb,/not the same BGS action/i);
assert.match(abandon.ruleOfThumb,/does not apply the negative faction-influence effect/i);
assert.ok(abandon.details.some(row=>/expire/i.test(row)),'Mission failure entry should explain expiry as a true failure');

const massacre=byId(missions,'missions-massacre-stacking');
assert.match(massacre.ruleOfThumb,/different issuing factions/i);
assert.ok(massacre.details.some(row=>/War\/Civil War/i.test(row)),'Massacre entry should distinguish war/CZ missions');

const missing=byId(salvage,'salvage-mission-target-missing');
assert.match(missing.ruleOfThumb,/genuinely be bugged/i);
for(const phrase of ['Nav Beacon','Supercruise','Navigation panel','FSS','relog']){
  assert.ok(JSON.stringify(missing).includes(phrase),phrase+' should be covered in salvage troubleshooting');
}

assert.ok(
  assistantContext.includes("'/data/elite-knowledge-bgs.json'"),
  'Ask the Mongrels must load the expert BGS knowledge pack',
);

const general=readJson('data/elite-knowledge.json');
assert.match(byId(missions,'crime-notoriety').ruleOfThumb,/ship/i);
assert.match(byId(missions,'crime-notoriety').ruleOfThumb,/Crime Decay/i);
assert.match(byId(missions,'crime-interstellar-factors').ruleOfThumb,/removed/i);
assert.match(byId(missions,'crime-bounties-wanted').ruleOfThumb,/commander/i);
assert.match(byId(missions,'crime-bounty-scanning').ruleOfThumb,/removed/i);
assert.match(byId(general,'bgs-black-market').ruleOfThumb,/harm lawful.*support Criminal/i);
assert.match(byId(general,'bgs-bounties').watchFor,/unverified/i);
assert.ok(byId(salvage,'black-market-security-availability'));
assert.ok(assistantContext.includes("'record cleaner'"));
console.log('✓ Elite knowledge edge cases are valid, routed, and internally consistent');

const combat=readJson('data/elite-knowledge-combat.json');
assert.match(byId(combat,'combat-silent-running').ruleOfThumb,/Copperhead.*Emissions Sink Stabiliser/);
const equipment=byId(combat,'law-disorder-equipment-reference');
assert.ok(equipment.details.filter(row=>/Copperhead-only/.test(row)).length===2);
assert.match(equipment.ruleOfThumb,/Kill Warrant Scanner is retired/);
const merc=readJson('data/elite-knowledge-merc-modules.json');
// EDCD FDevIDs and EDDN Outfitting3, Live 4.5.0.0 at Jameson Memorial,
// 2026-12-11T00:00:23Z. These are purchase prices only.
const additions=merc.entries[0].tables.find(t=>t.id==='law-disorder-merc');
assert.deepEqual(additions.rows.map(row=>row.slice(1)),[
  ['850 MC','Unverified','129055876'],
  ['300 MC','Unverified','129055874'],
  ['300 MC','Unverified','129055873'],
]);
assert.equal(equipment.tables[0].rows.length,6);
assert.ok(equipment.tables[0].rows.some(row=>row[1]==='129051855' && row[2]==='Ivanovich Terminal'));
const pickModules=new Function(assistantContext.slice(assistantContext.indexOf('function pickModules('),
  assistantContext.indexOf('function selectNavigation('))+';return pickModules;')();
assert.ok(pickModules('rapid plasma accelerator').has('merc'));
assert.ok(pickModules('heat efficient power plant').has('knowledge'));
assert.ok(pickModules('underworldcontact').has('knowledge'));
assert.ok(!pickModules('exploration').has('merc'));
assert.ok(assistantContext.includes("'/data/elite-knowledge-merc-modules.json'"));

// Drive the real public calculator, including its async fetch and change handler.
async function planner(data){
  const select={options:[],appendChild(option){this.options.push(option)},addEventListener(type,fn){this.change=fn}};
  const output={},body={};
  const nodes={'#merc-goal-select':select,'#merc-goal-output':output,'#merc-module-rows':body};
  const document={querySelector:id=>nodes[id],createElement:()=>({})};
  new Function('document','fetch',readFileSync('js/operations-guide.js','utf8'))(document,async()=>({ok:true,json:async()=>data}));
  await new Promise(resolve=>setImmediate(resolve));
  return {select,output,body,choose(term){
    const option=select.options.find(o=>o.textContent.includes(term));
    assert.ok(option,term);
    select.value=option.value;
    select.change();
    return output.innerHTML;
  }};
}
const live=await planner(merc);
assert.match(live.choose('Abrasion Blaster'),/565 MC.*4–6 Hard completions/s);
assert.match(live.choose('Blueprint only'),/No MERC module purchase.*350 MC/s);
assert.match(live.choose('6A MERC Power Distributor — Balanced'),/775 MC/);
for (const [name,price] of additions.rows){
  const result=live.choose(name);
  assert.ok(result.includes(price));
  assert.match(result,/G5 upgrade.*Unverified.*Total savings target.*Unverified/s);
  assert.doesNotMatch(result,/>0 MC<|Hard completions|Easy completions|1,000-MC bonus bands/);
  assert.match(live.body.innerHTML.split('<tr>').find(row=>row.includes(name)),/Unverified<\/td><td>Unverified<\/td><td>—/);
}
const missingPrice=structuredClone(merc);
missingPrice.entries[0].tables[0].rows[0][1]='Unverified';
assert.match((await planner(missingPrice)).choose('Abrasion Blaster'),/Purchase.*Unverified.*Total savings target.*Unverified/s);
console.log('✓ MERC offers, unknown upgrades, original savings and blueprint-only targets');
