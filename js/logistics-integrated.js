/* Compare procurement allocations and geometry with an explicit credit premium.
 * Bounded candidate strategies, not a global route/price optimum or travel-time model. */
(() => {
  const MAX_ANCHORS=18,MAX_MARKETS=20,MAX_PREMIUM=256000000000000000n;
  const fmt=x=>x.toLocaleString('en-US'),ly=x=>x.toLocaleString('en-US',{maximumFractionDigits:2});
  const dist=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y,a.z-b.z);
  const cmpBig=(a,b)=>a<b?-1:a>b?1:0;
  const idOrder=(a,b)=>a.id.localeCompare(b.id);
  const allocationKey=p=>JSON.stringify(p.purchases.map(r=>[r.id,r.tons]).sort((a,b)=>a[0].localeCompare(b[0])));
  function parseBudget(raw){
    const value=String(raw??'').trim();
    if(!/^\d{1,18}$/.test(value))return null;
    const parsed=BigInt(value);return parsed<=MAX_PREMIUM?parsed:null;
  }
  function fingerprint(input){
    return JSON.stringify([String(input.target),String(input.hold),input.settings,input.candidates.map(r=>[r.id,r.system,r.station,r.price,r.supply,r.stamp,r.pad,r.distance,r.geometry]).sort((a,b)=>a[0].localeCompare(b[0]))]);
  }
  function trustedRows(candidates,routes){
    const valid=candidates.filter(row=>!routes.systemGeometry([{...row,tons:1}]).error),conflicted=new Set();
    // Do not cherry-pick favorable coordinates out of contradictory systems.
    for(let i=0;i<valid.length;i++)for(let j=i+1;j<valid.length;j++){
      if(routes.systemGeometry([{...valid[i],tons:1},{...valid[j],tons:1}]).error){
        conflicted.add(valid[i].id);conflicted.add(valid[j].id);
      }
    }
    return {rows:valid.filter(r=>!conflicted.has(r.id)),conflicts:conflicted.size};
  }
  function orderedAllocation(order,target){
    let remaining=target;const rows=[];
    for(const row of order){if(!remaining)break;const tons=Math.min(remaining,row.supply);remaining-=tons;rows.push({id:row.id,tons});}
    return rows;
  }
  // Begin with geometric cheapest allocation, replace some tonnes toward an
  // alternative where the exact extra cost allows. No per-ton loop.
  function withinBudget(cheap,alternative,cap,byId){
    if(cheap.cost>cap)return null;
    const quantities=new Map(cheap.purchases.map(r=>[r.id,r.tons]));
    const want=new Map(alternative.purchases.map(r=>[r.id,r.tons]));
    const donors=cheap.purchases.map(r=>({id:r.id,left:r.tons-(want.get(r.id)||0)})).filter(r=>r.left>0)
      .sort((a,b)=>byId.get(b.id).price-byId.get(a.id).price||idOrder(a,b));
    let cost=cheap.cost;
    for(const r of alternative.purchases){
      let need=r.tons-(quantities.get(r.id)||0);
      if(need<=0)continue;
      for(const d of donors){
        if(!need)break;if(!d.left)continue;
        const delta=BigInt(r.price-byId.get(d.id).price);
        const affordable=delta<=0n?BigInt(Math.min(need,d.left)):(cap-cost)/delta;
        const moved=Math.min(need,d.left,Number(affordable>BigInt(need)?BigInt(need):affordable));
        if(moved<=0)continue;
        quantities.set(d.id,quantities.get(d.id)-moved);quantities.set(r.id,(quantities.get(r.id)||0)+moved);
        need-=moved;d.left-=moved;cost+=delta*BigInt(moved);
      }
    }
    return [...quantities].filter(([,tons])=>tons>0).map(([id,tons])=>({id,tons}));
  }
  const settingPoint=p=>p?{name:p.name,x:p.x,y:p.y,z:p.z}:{name:'',x:'',y:'',z:''};
  function optimize(input,budgetRaw){
    const sourcing=globalThis.MongrelCommoditySourcing,routes=globalThis.MongrelLogisticsRoutes;
    const {candidates,target,hold,settings}=input||{};
    const budget=parseBudget(budgetRaw);
    if(!sourcing||!routes||budget===null)return {error:'Enter a whole-number maximum extra purchase budget (credits).'};
    const baseline=sourcing.allocate(candidates,target,hold,'price');
    if(!baseline?.assigned)return {error:'Enter a target and include eligible purchase markets.'};
    if(baseline.hold===null)return {error:'Enter available ship cargo hold before comparing logistics.'};
    if(!['haul','loads','carrier'].includes(settings?.priority))return {error:'Choose a route optimization priority.'};
    const geometry=trustedRows(candidates,routes),rows=geometry.rows;
    const report={baseline,coverage:rows.length,eligible:candidates.length,conflicts:geometry.conflicts,budget,cap:baseline.cost+budget,settings:null,
      baselineChoice:null,recommended:null,best:null,options:[],evaluated:0,generated:0};
    if(!rows.length)return {...report,error:'No eligible markets have consistent, reliable system coordinates.'};
    const byId=new Map(rows.map(r=>[r.id,r]));
    const known=new Map();
    for(const row of rows){
      const point=routes.systemGeometry([{...row,tons:1}]).systems[0];
      if(!known.has(point.id))known.set(point.id,point);
    }
    const systems=[...known.values()];
    const destination=routes.endpoint(settings.destination,systems,'Destination');
    if(destination.error)return {...report,error:destination.error};
    const extra=routes.endpoint(settings.hub,[...systems,...(destination.point&&!known.has(destination.point.id)?[destination.point]:[])],'Additional staging system');
    if(extra.error)return {...report,error:extra.error};
    if(settings.priority==='carrier'&&!destination.point)return {...report,error:'Carrier-distance priority requires a destination with known coordinates.'};
    report.settings={priority:settings.priority,destination:settingPoint(destination.point),hub:settingPoint(extra.point)};
    const cheap=sourcing.allocate(rows,target,hold,'price');
    if(cheap.assigned!==baseline.assigned)return {...report,error:'Reliable-coordinate markets cannot cover the same proposed tonnage as the cheapest reported allocation. Refresh coordinates or narrow selected markets explicitly; incomplete routes are not comparable.'};
    const plans=new Map();
    const add=(plan,label)=>{
      if(!plan||plan.assigned!==baseline.assigned||!plan.purchases.every(r=>byId.has(r.id)))return;
      const k=allocationKey(plan);
      if(!plans.has(k))plans.set(k,{plan,label});
    };
    const materialize=allocation=>sourcing.materialize(rows,target,hold,allocation);
    add(baseline,'Lowest reported purchase cost');
    add(cheap,'Lowest cost with reliable coordinates');
    for(const mode of ['distance','markets','freshness'])add(sourcing.allocate(rows,target,hold,mode),({distance:'Reference-near markets',markets:'Largest available stocks',freshness:'Newest stock observations'})[mode]);
    // Seed anchors from explicit endpoints, then interleave cheap,
    // nearby and high-stock systems. Bound browser work on 100-row snapshots.
    const anchors=new Map();
    for(const point of [extra.point,destination.point])if(point)anchors.set(point.id,point);
    const rankings=[
      [...rows].sort((a,b)=>a.price-b.price||idOrder(a,b)),
      [...rows].sort((a,b)=>a.distance-b.distance||idOrder(a,b)),
      [...rows].sort((a,b)=>b.supply-a.supply||idOrder(a,b))];
    const keyFor=r=>routes.systemGeometry([{...r,tons:1}]).systems[0].id;
    for(let i=0;i<rows.length&&anchors.size<MAX_ANCHORS;i++)for(const order of rankings){
      if(anchors.size>=MAX_ANCHORS)break;
      const point=known.get(keyFor(order[i]));anchors.set(point.id,point);
    }
    const minPrice=Math.min(...rows.map(r=>r.price)),priceRange=Math.max(1,Math.max(...rows.map(r=>r.price))-minPrice);
    for(const anchor of anchors.values()){
      const near=new Map(rows.map(r=>[r.id,dist(r.geometry,anchor)]));
      const maxDist=Math.max(1,...near.values());
      for(const weight of [1,0.67,0.33]){
        const score=r=>weight*near.get(r.id)/maxDist+(1-weight)*(r.price-minPrice)/priceRange;
        const order=[...rows].sort((a,b)=>score(a)-score(b)||a.price-b.price||idOrder(a,b));
        add(materialize(orderedAllocation(order,baseline.assigned)),(weight===1?'Near ':'Price + distance near ')+anchor.name);
      }
    }
    // Add budget-limited partial substitutions toward each generated plan.
    // The budget is measured against the all-eligible cheapest baseline,
    // even when that baseline has unusable geometry.
    for(const {plan} of [...plans.values()])if(plan.cost>report.cap){
      const bounded=withinBudget(cheap,plan,report.cap,byId);
      if(bounded)add(materialize(bounded),'Budget-limited substitutions');
    }
    let entries=[];
    for(const {plan,label} of plans.values()){
      if(plan.markets>MAX_MARKETS)continue;
      const result=routes.compare(plan.purchases,plan.hold,settings.priority,report.settings.destination,report.settings.hub);
      if(result.error)continue;
      const route=result.choices[0];
      entries.push({id:allocationKey(plan),plan,label,route,premium:plan.cost-baseline.cost,within:plan.cost<=report.cap});
    }
    report.generated=plans.size;report.evaluated=entries.length;
    const routeOrder=(a,b)=>{
      const x=a.route,y=b.route;
      return (settings.priority==='carrier'?x.carrierLy-y.carrierLy:settings.priority==='loads'?x.chosen.loads-y.chosen.loads:0)||
        x.chosen.distance-y.chosen.distance||x.chosen.loads-y.chosen.loads||cmpBig(a.plan.cost,b.plan.cost)||a.id.localeCompare(b.id);
    };
    entries.sort(routeOrder);
    report.baselineChoice=entries.find(x=>x.id===allocationKey(baseline))||null;
    report.best=entries[0]||null;report.recommended=entries.find(x=>x.within)||null;
    // Display the baseline, recommendation, and best overall plus up to
    // three additional budget-compliant cost/route tradeoffs, without duplicates.
    const optionMap=new Map(),append=(entry,tag)=>{if(!entry)return;const prior=optionMap.get(entry.id);if(prior){prior.tags.push(tag);return;}optionMap.set(entry.id,{...entry,tags:[tag]});};
    append(report.recommended,'Recommended within budget');append(report.baselineChoice,'Cheapest reported');append(report.best,'Best geometry in tested options');
    const primary=e=>settings.priority==='carrier'?e.route.carrierLy:settings.priority==='loads'?e.route.chosen.loads:e.route.chosen.distance;
    const byCost=[...entries].filter(e=>e.within).sort((a,b)=>cmpBig(a.plan.cost,b.plan.cost)||routeOrder(a,b));
    let frontier=Infinity,extras=0;
    for(const e of byCost){if(primary(e)>=frontier)continue;frontier=primary(e);if(!optionMap.has(e.id)&&extras<3){append(e,'Cost / effort alternative');extras++;}}
    report.options=[...optionMap.values()];
    if(!report.best)report.error='No comparable pickup plan within the 20-market route limit. Your ordinary sourcing proposal is still available.';
    return report;
  }
  function connect(root,getInput,apply,onBudgetChange){
    if(!root)return null;
    const $=s=>root.querySelector(s),budget=$('[data-integrated-budget]'),status=$('[data-integrated-status]'),list=$('[data-integrated-options]'),summary=$('[data-integrated-baseline]');
    const el=(tag,cls,value)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(value!==undefined)e.textContent=value;return e;};
    let report=null,signature='';
    function invalidate(message='Compare purchase cost and pickup effort with the current route settings.'){
      report=null;signature='';list.replaceChildren();summary.textContent='';status.textContent=message;
    }
    function clear(){budget.value='0';invalidate();}
    function render(input){
      invalidate();
      if(!input){status.textContent='Enter sourcing target, ship hold and required pad.';return;}
      signature=fingerprint(input);report=optimize(input,budget.value);
      const r=report;
      if(r.baseline)summary.textContent='Lowest reported purchase cost: '+fmt(r.baseline.cost)+' Cr for '+fmt(r.baseline.assigned)+' t'+(r.baseline.remaining?' ('+fmt(r.baseline.remaining)+' t unallocated in every compared option)':'')+
        ' · Reliable coordinates: '+r.coverage+' / '+r.eligible+' eligible markets'+(r.conflicts?' ('+r.conflicts+' conflicting rows excluded)':'')+'.'+(!r.baselineChoice?' Cheapest allocation has no verified comparable geometry.':'');
      if(r.error){status.textContent=r.error;return;}
      status.textContent=r.evaluated+' distinct comparable allocations evaluated · '+r.generated+' generated. '+(r.recommended?'Recommendation respects the '+fmt(r.budget)+' Cr premium limit.':'No comparable allocation is within the '+fmt(r.budget)+' Cr premium limit. Increase the budget or keep ordinary sourcing.')+
        ' All options cover the same proposed tonnage; no actual travel time or fuel estimate.';
      for(const opt of r.options){
        const card=el('article','route-option integrated-option');
        card.append(el('strong','',opt.tags.join(' · ')),el('span','',opt.label+' — '+opt.route.hub.name),
          el('strong','',fmt(opt.plan.cost)+' Cr ('+(opt.premium>0n?'+':'')+fmt(opt.premium)+' Cr vs. cheapest)'),
          el('span','',ly(opt.route.chosen.distance)+' ly hauler geometry · '+fmt(opt.route.chosen.loads)+' loads · '+fmt(opt.route.chosen.visits)+' pickups · '+opt.plan.markets+' markets'),
          el('small','sourcing-muted',opt.route.carrierLy===null?'Carrier leg unknown':ly(opt.route.carrierLy)+' ly direct carrier distance'));
        if(r.baselineChoice){const saved=r.baselineChoice.route.chosen.distance-opt.route.chosen.distance;card.append(el('small','sourcing-muted',saved>0?'Hauler geometry reduced by '+ly(saved)+' ly vs. cheapest allocation.':saved<0?'Hauler geometry increased by '+ly(-saved)+' ly vs. cheapest allocation.':'Same hauler geometry as cheapest allocation.'));}
        card.append(el('small','sourcing-muted',opt.plan.purchases.map(p=>fmt(p.tons)+' t '+p.station+' ('+p.system+')').join(' · ')));
        if(opt.within){
          const button=el('button','btn btn-secondary','Use this plan');button.type='button';button.dataset.integratedApply='';button.addEventListener('click',()=>{
            const fresh=getInput();
            if(!fresh||fingerprint(fresh)!==signature){invalidate('Market eligibility or planning inputs changed. Compare again before applying.');return;}
            if(!apply(opt,r.settings,fresh)){invalidate('Proposal is no longer valid. Compare again.');return;}
            status.textContent='Applied '+fmt(opt.plan.assigned)+' t proposal and '+opt.route.hub.name+' staging suggestion. Review pickup circuits below; no cargo confirmation or reservation.';
            const adoptedInput=getInput();
            if(adoptedInput)signature=fingerprint(adoptedInput);else invalidate("Planning inputs are no longer available.");
          });card.append(button);
        }else card.append(el('small','sourcing-muted','Above premium limit by '+fmt(opt.plan.cost-r.cap)+' Cr (comparison only).'));
        list.append(card);
      }
    }
    $('[data-integrated-compare]').addEventListener('click',()=>render(getInput()));
    budget.addEventListener('input',()=>{invalidate('Budget changed. Compare again.');onBudgetChange();});
    return {invalidate,clear};
  }
  globalThis.MongrelIntegratedLogistics=Object.freeze({optimize,parseBudget,fingerprint,connect});
})();
