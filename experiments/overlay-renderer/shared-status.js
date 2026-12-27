// Presentation-only chrome for existing, bounded status labels.
const mongrelLiveStatus=new Set([
  "ACTIVE","ROUTE ACTIVE","LOCAL SCAN","BODY VERIFIED","LOCAL TELEMETRY",
  "OBSERVED","CURRENT","OWNER SCOPED","OBSERVED HOLD","TRANSFER TRACKED",
  "JOURNAL OBSERVED","NEAREST FIRST","GALAXY ROUTE","NEUTRON ROUTE","NEUTRON WAYPOINTS"
]);
const mongrelAttentionStatus=new Set([
  "REFUEL REQUIRED","SAVED · UNVERIFIED","SAVED / UNVERIFIED","KNOWN SHIP CARGO",
  "REPORT UNCERTAIN","CONFIRMING","DELIVERY ESTIMATE","ACQUIRING FIX",
  "NAVIGATE TO SITE","SCANNING","READING","FAILED","PARTIAL","STALE","UNVERIFIED","REPORT ERROR",
  "STALE / UNVERIFIED","CONFIRM WITH RAVEN","TELEMETRY UNAVAILABLE","POSITION UNAVAILABLE"
]);
const mongrelPositiveStatus=new Set(["ARRIVED","COMPLETE","COMPLETED"]);
// These labels describe routine evidence, rather than a pilot action or
// operating mode. All other statuses retain the normal instrument chip.
const mongrelRoutineSourceStatus=new Set([
  "OBSERVED","CURRENT","LOCAL SCAN","LOCAL TELEMETRY","JOURNAL OBSERVED"
]);
function overlayStatusEmphasis(text){
  return mongrelRoutineSourceStatus.has(text)?"source":"operational";
}

function overlayStatusTone(text){
  if(mongrelPositiveStatus.has(text))return "positive";
  if(mongrelAttentionStatus.has(text))return "attention";
  if(mongrelLiveStatus.has(text))return "live";
  return "neutral"; // Includes offline, standby, historical and unknown labels.
}
function writeOverlayText(element,value){
  if(!element.matches("header .state,header .status,.discovery-meta .status,.instrument .head #state")){
    element.textContent=value;
    return;
  }
  const text=String(value??"");
  if(element.textContent!==text)element.textContent=text;
  const tone=overlayStatusTone(text);
  if(element.dataset.tone!==tone)element.dataset.tone=tone;
  const emphasis=overlayStatusEmphasis(text);
  if(element.dataset.emphasis!==emphasis)element.dataset.emphasis=emphasis;

}
