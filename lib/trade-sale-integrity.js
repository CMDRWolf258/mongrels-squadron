// Journal commodity tokens and legacy English display names describe the same
// commodity. Keep presentation text separate from occurrence identity.
export function tradeCommodityIdentity(value) {
  const key=String(value??'').trim().replace(/^\$/,'').replace(/_name;?$/i,'')
    .replace(/;$/,'').toLowerCase().replace(/[\s_-]+/g,'');
  return key==='limpets'?'drones':key==='lowtemperaturediamonds'?'lowtemperaturediamond':key;
}

// The original journal Type is a language-independent token, not a
// translated presentation label. Existing clients may omit the code.
export function tradeJournalCommodityCode(value) {
  if(typeof value!=='string'||value.length>128)return '';
  const raw=value.trim();
  if(!/^(?:\$[a-z0-9_-]+_name;|[a-z0-9_-]+)$/i.test(raw))return '';
  return tradeCommodityIdentity(raw);
}
export function tradeEventCommodityIdentity(event) {
  return tradeJournalCommodityCode(event?.commodityCode)||tradeCommodityIdentity(event?.commodity);
}

// Credits and tonnage in MarketSell are integers. Reject contradictory gross
// amounts rather than inferring a different price, quantity or cost.
export function tradeSaleAmounts(countValue,priceValue,totalValue,paidValue,{allowUnknownCost=false}={}) {
  const integer=value=>{
    if(typeof value!=='number'&&typeof value!=='string')return null;
    if(typeof value==='string'&&!value.trim())return null;
    const n=Number(value);
    return Number.isSafeInteger(n)&&n>=0?n:null;
  };
  const count=integer(countValue),sellPrice=integer(priceValue),total=integer(totalValue);
  if(!(count>0&&sellPrice>0&&total>0)||!Number.isSafeInteger(count*sellPrice)||total!==count*sellPrice)return null;
  if(allowUnknownCost&&(paidValue===undefined||paidValue===null)){
    return {count,sellPrice,total,avgPricePaid:null,costBasis:null,profit:null,profitKnown:false};
  }
  const avgPricePaid=integer(paidValue);
  if(avgPricePaid===null||!Number.isSafeInteger(count*avgPricePaid))return null;
  const costBasis=count*avgPricePaid;
  return {count,sellPrice,total,avgPricePaid,costBasis,profit:total-costBasis,profitKnown:true};
}

/** Historical rows are untrusted too; validate stored amounts and derived cost. */
export function tradeStoredAmountsValid(event) {
  const amounts=tradeSaleAmounts(event?.count,event?.sellPrice,event?.total,event?.avgPricePaid,{allowUnknownCost:true});
  if(!amounts||event.profitKnown!==amounts.profitKnown)return false;
  if(!amounts.profitKnown)return event.costBasis==null&&event.profit==null;
  return Number.isSafeInteger(event.costBasis)&&event.costBasis===amounts.costBasis
    && Number.isSafeInteger(event.profit)&&event.profit===amounts.profit;
}
