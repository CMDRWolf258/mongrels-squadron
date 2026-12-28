// Initial headless reference implementation of the existing browser preview.
// Pure, no IO or order authority. Retain the browser as the independent parity oracle
// until the UI migration; smoke-wolf-bgs-strategic-planner compares the implementations.
// Existing workloads, scoring and max-not-sum rules are heuristics, not Frontier's formula.
export const MONGREL = 'Regiment of Imperial Mongrels';
const CONFLICT_RE = /\b(civil\s+war|war|election)\b/i;
const norm = value => String(value || '').trim().toLowerCase().replace(/\s+/g,' ');
const num = value => value === null || value === undefined || value === '' ? null : (Number.isFinite(Number(value)) ? Number(value) : null);
const round = value => Math.max(0, Math.round(Number(value) || 0));

function balanceMath(activity, workload, rules, calibration) {
  const balancing=rules.balancing||{};
  const security=activity==='security';
  const baselineM=Number(security?balancing.bountyBaselineMillions:balancing.tradeBaselineMillions);
  const baselineInf=security?num(balancing.bountyCounterInf):num(balancing.tradeCounterInf);
  const pct=Number(security?calibration.bountyPercentAdjustment:calibration.tradePercentAdjustment)||0;
  const flat=Number(security?calibration.bountyFlatInfAdjustment:calibration.tradeFlatInfAdjustment)||0;
  if (!Number.isFinite(baselineM) || baselineM <= 0 || baselineInf === null) return { calibrated:false, activity, workload, pct, flat };
  const scaled=baselineInf*(Number(workload)||0)/baselineM;
  const afterPercent=scaled*(1+pct/100);
  const final=round(afterPercent+flat);
  return { calibrated:true, activity, workload, baselineM, baselineInf, scaled, pct, flat, final };
}

function sourceNeedsBalance(faction, rules) {
  const trigger=Number(rules.balancing?.triggerHeadroomPct??2);
  if (faction.intent==='avoid-interaction') return { blocked:true, reason:'Faction is set to Avoid interaction.' };
  if (faction.intent==='allow-retreat') return { blocked:true, reason:'Faction is set to Allow Retreat; positive slider work would oppose that objective.' };
  if (faction.intent==='suppress') return { needed:true, reason:'Positive slider work conflicts with the Suppress / lower objective.' };
  if (faction.influence!==null && faction.targetMin!==null && faction.influence < faction.targetMin) return { needed:false, reason:`${faction.name} is below its ${faction.targetMin}% target floor, so positive slider work also helps the influence objective.` };
  if (faction.intent==='maintain') return { needed:true, reason:'Maintain / hold requires counter-support against expected positive influence pressure.' };
  if (faction.influence!==null && faction.targetMax!==null && faction.influence >= faction.targetMax-trigger) return { needed:true, reason:`Only ${Math.max(0,faction.targetMax-faction.influence).toFixed(2)} percentage points of target headroom remain.` };
  return { needed:false, reason:'Influence headroom does not currently require automatic counter-support.' };
}

function candidateList(board, source, rules, controllerName) {
  const warning=Number(rules.safety?.retreatWarning??5), expansion=Number(rules.safety?.expansionWarning??67);
  const controller=board.find(row=>norm(row.name)===norm(controllerName));
  const rejected=[], eligible=[];
  for (const row of board) {
    if (norm(row.name)===norm(source.name) || row.influence===null) continue;
    const reasons=[];
    if (row.intent==='avoid-interaction') reasons.push('Avoid interaction');
    if (row.intent==='suppress') reasons.push('Suppress / lower');
    if (row.intent==='allow-retreat') reasons.push('Allow Retreat');
    if (CONFLICT_RE.test(row.state)) reasons.push(`active ${row.state}`);
    if (row.targetMax!==null && row.influence>=row.targetMax) reasons.push('at/above target ceiling');
    if (row.targetMax===null && row.influence>=expansion) reasons.push(`at/above ${expansion}% expansion warning`);
    if (row.intent==='maintain' && !(row.targetMin!==null && row.influence<row.targetMin)) reasons.push('Maintain / hold is already satisfied');
    if (row.controlObjective==='avoid-control' && controller && norm(controller.name)!==norm(row.name) && controller.influence!==null && controller.influence-row.influence<=3) reasons.push('Avoid control and close to controller crossover');
    if (reasons.length) { rejected.push({name:row.name,reasons}); continue; }
    let score=0, why=[];
    if (row.intent==='protect-retreat' && row.influence<=warning) { score+=140; why.push('Retreat protection needed'); }
    if (row.intent==='support') { score+=120; why.push('Support / raise intent'); }
    if (row.targetMin!==null && row.influence<row.targetMin) { score+=80; why.push(`below ${row.targetMin}% target floor`); }
    if (row.intent==='maintain') { score+=75; why.push('below Maintain / hold band'); }
    if (row.intent==='flexible') { score+=55; why.push('Flexible / available'); }
    if (row.controlObjective==='prefer-control') { score+=8; why.push('control objective compatible'); }
    const headroom=row.targetMax===null?Math.max(0,expansion-row.influence):Math.max(0,row.targetMax-row.influence);
    score+=Math.min(20,headroom);
    eligible.push({...row,score,headroom,why:why.join(' + ')||'safe available faction'});
  }
  eligible.sort((a,b)=>b.score-a.score || b.headroom-a.headroom || a.name.localeCompare(b.name));
  return {eligible,rejected};
}

function allocateCounterweight(amount, candidates, rules) {
  if (!amount || !candidates.length) return [];
  const maxFactions=Math.max(1,Math.min(2,Number(rules.balancing?.maxCounterweightFactions??2)));
  const first=candidates[0];
  if (maxFactions===1 || candidates.length===1) return [{faction:first.name,amount,reason:first.why}];
  const trigger=Math.max(1,Number(rules.balancing?.triggerHeadroomPct??2));
  if (first.targetMax!==null && first.headroom<=trigger) {
    const firstAmount=Math.max(1,Math.floor(amount/2));
    return [{faction:first.name,amount:firstAmount,reason:`${first.why}; close to its ceiling so counterweight is split`},{faction:candidates[1].name,amount:amount-firstAmount,reason:candidates[1].why}];
  }
  return [{faction:first.name,amount,reason:first.why}];
}

function addPreference(task, preference){
  if(!preference)return; task.preferences=task.preferences||[]; if(!task.preferences.includes(preference))task.preferences.push(preference);
}

function addMissionTask(tasks, faction, amount, reason, stop, preference='') {
  if (!amount) return;
  let task=tasks.find(item=>item.kind==='mission-inf'&&norm(item.faction)===norm(faction));
  if (!task) { task={kind:'mission-inf',faction,amount,reason:[reason],stop:[stop].filter(Boolean),preferences:[]}; addPreference(task,preference); tasks.push(task); return; }
  task.amount=Math.max(task.amount,amount); if(reason&&!task.reason.includes(reason))task.reason.push(reason); if(stop&&!task.stop.includes(stop))task.stop.push(stop); addPreference(task,preference);
}

function addWorkTask(tasks, task){
  const existing=tasks.find(item=>item.kind===task.kind&&norm(item.faction)===norm(task.faction));
  if(!existing){tasks.push({...task,reason:[...(task.reason||[])],stop:[...(task.stop||[])]});return;}
  existing.amount=Math.max(Number(existing.amount)||0,Number(task.amount)||0);
  for(const reason of task.reason||[])if(!existing.reason.includes(reason))existing.reason.push(reason);
  for(const stop of task.stop||[])if(!existing.stop.includes(stop))existing.stop.push(stop);
}

function missionTaskFor(tasks,faction){return tasks.find(item=>item.kind==='mission-inf'&&norm(item.faction)===norm(faction));}
function counterPreference(row){
  if(row?.economy==='raise'&&row?.security==='raise')return 'Prefer mission choices that support the configured Economy and Security objectives where practical.';
  if(row?.economy==='raise')return 'Prefer economic missions where practical so the counterweight also supports Economy.';
  if(row?.security==='raise')return 'Prefer security/combat-aligned missions where practical so the counterweight also supports Security.';
  return '';
}

function explorationTier(priority,rules){
  const e=rules.economy||{};
  if(priority==='critical')return {amount:Number(e.explorationEmergencyMillionsPerCmdr??10),tier:'emergency',optional:false};
  if(priority==='high')return {amount:Number(e.explorationStrongMillionsPerCmdr??5),tier:'strong',optional:true};
  return {amount:Number(e.explorationRoutineMillionsPerCmdr??2),tier:'routine',optional:true};
}

export function referencePlan({system,controllerName,priority,rules,calibration,board:inputBoard}) {
  const board=inputBoard.map(row=>({...row,cardSystem:system})), tasks=[],warnings=[],checks=[],math=[];
  const missionGoal=round(rules.workload?.missionInfPerCmdr??25), missionStretch=round(rules.workload?.missionInfStretchPerCmdr??40), retreatWarning=Number(rules.safety?.retreatWarning??5), retreatEmergency=Number(rules.safety?.retreatEmergency??3);
  const diversify=rules.workload?.diversifyBuckets!==false && Number(rules.workload?.preferredOperators??3)>1;

  const mongrelRow=board.find(row=>norm(row.name)===norm(MONGREL));
  const mongrelRetreatPending=Boolean(mongrelRow&&norm(mongrelRow.pending).includes('retreat'));
  if(mongrelRetreatPending){
    addMissionTask(tasks,MONGREL,missionStretch,'Retreat is pending for the Mongrels. Emergency support bypasses the Queue Selector.','Reassess the verified Retreat phase and danger after the next trusted observation.');
    warnings.push('RETREAT PENDING: this system is eligible for emergency auto-queueing even when its Queue Selector is off.');
  }

  const findCounterweight=(source,amount,reason)=>{
    const candidates=candidateList(board,source,rules,controllerName), allocated=allocateCounterweight(amount,candidates.eligible,rules);
    if (!allocated.length) { warnings.push(`No safe counterweight faction found for ${source.name}: ${reason}`); return; }
    allocated.forEach(item=>{
      const target=board.find(row=>norm(row.name)===norm(item.faction));
      addMissionTask(tasks,item.faction,item.amount,`Counterweight for ${source.name}: ${reason}. ${item.reason}`,`Stop/review before ${item.faction} reaches its configured ceiling or enters a conflict.`,counterPreference(target));
    });
    checks.push(`Counterweight candidates for ${source.name}: selected ${allocated.map(item=>item.faction).join(' + ')}${candidates.rejected.length?`; excluded ${candidates.rejected.slice(0,3).map(item=>`${item.name} (${item.reasons.join(', ')})`).join('; ')}`:''}.`);
  };

  for (const row of board) {
    const below=row.targetMin!==null&&row.influence!==null&&row.influence<row.targetMin;
    const above=row.targetMax!==null&&row.influence!==null&&row.influence>row.targetMax;
    if (norm(row.name)===norm(MONGREL) && below) addMissionTask(tasks,row.name,missionGoal,`Mongrels are below the ${row.targetMin}% target floor.`,`Stop normal support once Mongrels return to the configured target band.`);
    if (row.intent==='protect-retreat' && row.influence!==null && row.influence<=retreatWarning) addMissionTask(tasks,row.name,row.influence<=retreatEmergency?missionStretch:missionGoal,`Protect from Retreat at ${row.influence.toFixed(2)}%.`,`Continue only until Retreat danger is cleared; then reassess.`);
    if (row.intent==='support') {
      const shouldRaise=row.targetMax===null?true:(row.influence!==null&&row.influence<row.targetMax), alreadyInBand=row.targetMin!==null&&row.targetMax!==null&&row.influence!==null&&row.influence>=row.targetMin&&row.influence<=row.targetMax;
      if (shouldRaise&&!alreadyInBand) addMissionTask(tasks,row.name,missionGoal,`Support / raise intent${below?` and below ${row.targetMin}% floor`:''}.`,`Stop at the configured target ceiling${row.targetMax!==null?` (${row.targetMax}%)`:''}.`);
    }
    if(row.intent==='suppress'){
      const floorReached=row.targetMin!==null&&row.influence!==null&&row.influence<=row.targetMin;
      if(floorReached)checks.push(`${row.name} Suppress / lower is already at/below its configured ${row.targetMin}% floor.`);
      else{
        const candidates=candidateList(board,row,rules,controllerName), recipient=candidates.eligible[0];
        if(recipient)addMissionTask(tasks,recipient.name,missionGoal,`Suppress / lower ${row.name} using positive redistribution to ${recipient.name}; automated direct negative work is disabled.`,row.targetMin!==null?`Stop/review when ${row.name} reaches about ${row.targetMin}% or ${recipient.name} reaches its own ceiling.`:`Reassess after the next trusted tick; no lower floor is configured for ${row.name}.`,counterPreference(recipient));
        else warnings.push(`${row.name} is set to Suppress / lower, but no safe positive-work recipient is available. Automated direct negative work is disabled.`);
      }
    }
    if (row.intent==='maintain') {
      if (below) addMissionTask(tasks,row.name,missionGoal,`Maintain / hold faction is below its target band.`,`Stop once ${row.name} returns to its target band.`);
      if (above) { const candidates=candidateList(board,row,rules,controllerName), recipient=candidates.eligible[0]; if(recipient)addMissionTask(tasks,recipient.name,missionGoal,`Maintain / hold ${row.name} is above its target band; redirect positive work to ${recipient.name}.`,`Stop/review once ${row.name} returns to its target band.`,counterPreference(recipient)); else warnings.push(`${row.name} is above its Maintain / hold band but no safe positive-work recipient is available.`); }
    }
    if (norm(row.name)===norm(MONGREL) && above && row.economy!=='raise' && row.security!=='raise') {
      const candidates=candidateList(board,row,rules,controllerName), recipient=candidates.eligible[0];
      if(recipient)addMissionTask(tasks,recipient.name,missionGoal,`Mongrels are above the ${row.targetMax}% ceiling; use positive work elsewhere rather than pushing Mongrels.`,`Stop/review when Mongrels return to the target band or ${recipient.name} reaches its own ceiling.`,counterPreference(recipient));
      else warnings.push(`Mongrels are above the ${row.targetMax}% ceiling and no safe counter-support faction is available.`);
    }

    for (const activity of ['security','economy']) {
      const objective=row[activity], label=activity==='security'?'Security':'Economy';
      if (activity==='security'&&objective==='locked') { checks.push(`Security for ${row.name} is Locked / not actionable.`); continue; }
      if(objective==='hold'){checks.push(`${label} ↔ for ${row.name}: avoid deliberate large ${activity} workloads unless a higher-priority objective requires them.`);continue;}
      if(objective==='lower'){warnings.push(`${label} ↓ for ${row.name} is configured, but automated negative-work actions are disabled. Manual planning is required for deliberate slider reduction.`);continue;}
      if (objective!=='raise') continue;
      const guard=sourceNeedsBalance(row,rules);
      if (guard.blocked) { warnings.push(`${label} ↑ for ${row.name} is not generated: ${guard.reason}`); continue; }

      if(activity==='security'){
        const workload=Number(rules.workload?.bountyMillionsPerCmdr??20);
        addWorkTask(tasks,{kind:'bounties',faction:row.name,amount:workload,reason:['Raise Security objective.'],stop:[row.targetMax!==null?`Reassess if ${row.name} influence moves beyond ${row.targetMax}%.`:'Reassess after the next trusted board update.']});
        const mission=missionTaskFor(tasks,row.name); if(mission)addPreference(mission,'Prefer security/combat-aligned missions where practical so existing INF work also supports Security.');
        if(guard.needed){const calc=balanceMath(activity,workload,rules,calibration);math.push({...calc,source:row.name,reason:guard.reason});if(!calc.calibrated)warnings.push(`Security ↑ for ${row.name} needs influence balancing, but no bounty counterweight baseline is configured.`);else if(calc.final>0)findCounterweight(row,calc.final,guard.reason);}else checks.push(`Security ↑ for ${row.name}: ${guard.reason}`);
        continue;
      }

      const existingMission=missionTaskFor(tasks,row.name), tradeWorkload=Number(rules.workload?.tradeProfitMillionsPerCmdr??20), urgent=['high','critical'].includes(priority);
      if(existingMission){
        addPreference(existingMission,'Prefer economic missions where practical so existing INF work also supports Economy.');
        checks.push(`Economy ↑ for ${row.name}: existing positive mission-INF work is aligned toward economic missions before adding another full Economy bucket.`);
      }
      const useTrade=!existingMission||urgent;
      if(useTrade){
        addWorkTask(tasks,{kind:'trade',faction:row.name,amount:tradeWorkload,reason:[existingMission?'Additional Economy pressure for a high-priority objective.':'Primary Economy workload because no existing positive mission-INF task is serving both objectives.'],stop:[row.targetMax!==null?`Reassess if ${row.name} influence moves beyond ${row.targetMax}%.`:'Reassess after the next trusted board update.'],assetNote:`Manual asset check: use a profitable market owned by ${row.name}; asset ownership is not yet verified by automation.`});
        if(guard.needed){const calc=balanceMath(activity,tradeWorkload,rules,calibration);math.push({...calc,source:row.name,reason:guard.reason});if(!calc.calibrated)warnings.push(`Economy ↑ for ${row.name} needs influence balancing, but no trade counterweight baseline is configured.`);else if(calc.final>0)findCounterweight(row,calc.final,guard.reason);}else checks.push(`Economy ↑ for ${row.name}: ${guard.reason}`);
      }
      if(diversify){
        const exploration=explorationTier(priority,rules);
        if(exploration.amount>0)addWorkTask(tasks,{kind:'exploration',faction:row.name,amount:exploration.amount,optional:exploration.optional,tier:exploration.tier,reason:[`${exploration.tier[0].toUpperCase()+exploration.tier.slice(1)} exploration-data diversification for Economy/Influence; do not grind this bucket repeatedly when nearby valuable scans are exhausted.`],stop:['Do not exceed the configured exploration tier for this CMDR/cycle.'],assetNote:`Manual asset check: sell at a station/asset owned by ${row.name} with Universal Cartographics. Ownership and services are not yet verified by automation.`});
      }
    }
  }

  return {system,rules,calibration,board,tasks,warnings:[...new Set(warnings)],checks:[...new Set(checks)],math};
}

