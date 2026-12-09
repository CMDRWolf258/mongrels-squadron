// Display-only interpretation: retain raw upstream values and timestamps.
const keyOf=value=>String(value ?? '').trim().toLowerCase()
  .replace(/^\$system_security_/,'').replace(/;$/,'')
  .replace(/[^a-z0-9]/g,'');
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
  if(!key)return {label:'Unknown',classificationKnown:false};
  if(key==='anarchy'||key==='anarchysecurity'){
    // Only the explicitly uninhabited legacy classification can be mapped.
    const uninhabited=population!==null&&population!==undefined&&String(population).trim()!==''&&Number(population)===0;
    return uninhabited
      ? {label:'Un-policed (legacy report)',classificationKnown:true}
      : {label:'Anarchy (legacy; refresh needed)',classificationKnown:false};
  }
  if(LABELS.has(key))return {label:LABELS.get(key),classificationKnown:true};
  return {label:raw+' (unrecognized)',classificationKnown:false};
}
