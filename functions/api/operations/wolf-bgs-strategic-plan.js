// Owner-only, explicitly requested diagnostic. No scheduler, persistence,
// order writer, notification, or reward system integration.
import { json, readSession } from '../../../lib/auth.js';
import { evaluateWolfBgsFootprint } from '../../../lib/wolf-bgs-strategic-planner.js';
import { readWolfBgsPlanningBoard } from './wolf-bgs.js';
import { readRules } from './wolf-bgs-rules.js';
import { readState as readSliders } from './wolf-bgs-sliders.js';
import { readEconomyRules } from './wolf-bgs-economy-rules.js';

const headers = {'Cache-Control':'private, no-store','Pragma':'no-cache','Vary':'Cookie','X-Content-Type-Options':'nosniff'};
const reply = (body, status=200, extra={}) => json(body,{status,headers:{...headers,...extra}});
export async function onRequest({request,env}) {
  if(request.method!=='GET')return reply({ok:false,error:'method_not_allowed'},405,{Allow:'GET'});
  const session=await readSession(request,env);
  if(!session)return reply({ok:false,error:'authentication_required'},401);
  if(session.access!=='site_admin')return reply({ok:false,error:'site_admin_required'},403);
  if(!env?.DAILY_ORDERS||typeof env.DAILY_ORDERS.get!=='function')return reply({ok:false,error:'bgs_storage_not_configured'},503);
  try {
    // Read the owner-saved documents once. KV provides no atomic snapshot
    // across keys; this is diagnostic evidence, never a publication token.
    const now=new Date();
    const [board,rules,sliders,economy]=await Promise.all([
      readWolfBgsPlanningBoard(request,env,session,now),
      readRules(env,true),readSliders(env,true),readEconomyRules(env,true),
    ]);
    const authority={
      rules:{...rules.rules,economy:economy.settings},
      strategies:rules.systemFactionStrategies,calibrations:rules.systemCalibrations,sliders:sliders.systemSliderObjectives,
    };
    const decision=evaluateWolfBgsFootprint({systems:board.systems,authority,sourceStatus:board.planningSource,asOf:now.toISOString()});
    // Return a compact whole-footprint watchlist by default. The full
    // diagnostic is opt-in; neither view limits the systems evaluated.
    const view=new URL(request.url).searchParams.get('view')==='full'?'full':'summary';
    const systems=view==='full'?decision.systems:decision.systems.map(row=>({
      system:row.system,identity:row.identity,status:row.status,publishable:false,
      priority:row.policy.priority,queueSelected:row.policy.queueSelected,
      observation:row.observation,blockedReasons:row.blockedReasons,reviewReasons:row.reviewReasons,
      findings:row.findings,referenceTaskCount:row.referenceTasks.length,estimate:row.estimate,
    }));
    return reply({ok:true,...decision,view,systems,savedPolicyEvidence:{
      controlUpdatedAt:board.globalUpdatedAt,systemDefaultsUpdatedAt:board.systemDefaultsUpdatedAt,
      rulesUpdatedAt:rules.updatedAt,slidersUpdatedAt:sliders.updatedAt,economyUpdatedAt:economy.updatedAt,
      // An explicitly non-transactional observation of saved authority.
      atomicRevision:false,
    }});
  } catch(error) {
    console.error('Wolf BGS read-only strategy evaluation unavailable',error);
    return reply({ok:false,error:'strategic_plan_unavailable',publishable:false},503);
  }
}
