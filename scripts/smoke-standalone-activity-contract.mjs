// Exercise the actual production server normalizer offline, not an endpoint.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {normalizeScoutActivityBatch} from '../lib/scout-activity.js';
const preview=JSON.parse(execFileSync('python3',['scripts/standalone_activity_contract_fixture.py'],{encoding:'utf8'}));
assert.equal(preview.reportingEnabled,false);
const rows=preview.rows.filter(r=>r.offlineContractRow).map(r=>r.offlineContractRow);
assert.equal(rows.length,10);
assert(!JSON.stringify(rows).includes('DO NOT COPY'));
const result=normalizeScoutActivityBatch({kind:'activity_batch',events:rows},{scope:'trusted'},{now:Date.parse('2026-12-14T00:00:00Z')});
assert.equal(result.rejected,0);
assert.equal(result.events.length,9);
assert.equal(result.excluded.length,1);
const trades=result.events.filter(e=>e.type==='market_sell');
assert.deepEqual(trades.map(e=>[e.saleOrdinal,e.profit]),[[1,100],[2,100]]);
assert.equal(trades[0].commodity,'Gold');
const exploration=result.events.filter(e=>e.type==='exploration_sale');
assert.deepEqual(exploration.map(e=>e.saleOrdinal),[1,2]);
const mission=result.events.find(e=>e.type==='mission_inf');
assert.deepEqual(mission.effects.map(e=>[e.system,e.infUnits,e.role]),[['Diaba',3,'source'],['Other',2,'secondary']]);
assert.equal(result.events.find(e=>e.type==='colonization_contribution').totalTons,50);
assert.equal(result.events.find(e=>e.type==='colonization_depot').resources[0].providedAmount,50);
assert.equal(result.excluded[0].type,'bounties_redeemed');
const limited=normalizeScoutActivityBatch({kind:'activity_batch',events:rows},
  {scope:'restricted',allowedSystems:['Other']},{now:Date.parse('2026-12-14T00:00:00Z')});
assert.equal(limited.events.length,1);
assert.equal(limited.events[0].effects[0].system,'Other');
console.log('Standalone historical contract rows accepted by existing server normalizer offline');
