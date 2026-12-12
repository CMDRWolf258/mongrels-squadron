// Display-only interpretation: retain raw upstream values and timestamps.
const keyOf=value=>String(value ?? '').trim().toLowerCase()
  .replace(/^\$system_security_/,'').replace(/;$/,'')
  .replace(/[^a-z0-9]/g,'');
// Exact Live journal tokens from 4.5.0.0, EDCD FDevIDs security.csv.
const JOURNAL=new Map([
  ['$galaxy_map_security_low_criminal;', 'Low Criminal'],
  ['$galaxy_map_security_medium_criminal;', 'Medium Criminal'],
  ['$galaxy_map_security_high_criminal;', 'High Criminal'],
]);
const LABELS=new Map([
  ['high','High Security'],['highsecurity','High Security'],
  ['medium','Medium Security'],['mediumsecurity','Medium Security'],
  ['low','Low Security'],['lowsecurity','Low Security'],
  ['unpoliced','Un-policed'],
  ['lowcriminal','Low Criminal'],['lowcriminalsecurity','Low Criminal'],
  ['mediumcriminal','Medium Criminal'],['mediumcriminalsecurity','Medium Criminal'],
  ['highcriminal','High Criminal'],['highcriminalsecurity','High Criminal'],
]);
export function systemSecurityDisplay(value,population=null){
  const raw=String(value ?? '').trim();
  const key=keyOf(raw);
  if(!raw)return {label:'Unknown',classificationKnown:false};
  const token=raw.toLowerCase();
  if(JOURNAL.has(token))return {label:JOURNAL.get(token),classificationKnown:true};
  const emptySystem=population===0 || (typeof population==='string' && population.trim()==='0');
  if(token==='$galaxy_map_info_state_anarchy;'){
    return emptySystem ? {label:'Un-policed',classificationKnown:true}
      : {label:'Anarchy (legacy, refresh needed)',classificationKnown:false};
  }
  if(key==='anarchy'||key==='anarchysecurity'){
    // Only the explicitly uninhabited legacy classification can be mapped.
    return emptySystem
      ? {label:'Un-policed (legacy report)',classificationKnown:true}
      : {label:'Anarchy (legacy; refresh needed)',classificationKnown:false};
  }
  if(LABELS.has(key))return {label:LABELS.get(key),classificationKnown:true};
  return {label:raw+' (unrecognized)',classificationKnown:false};
}
