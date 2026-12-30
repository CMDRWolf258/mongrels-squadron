// Only request station data on an explicit member search. Loading a catalogue
// or moving between workspaces never starts a Frontier lookup.
const root=document.getElementById('station-stock');
if(root)setup(root);

function setup(root){
  const form=root.querySelector('[data-stock-form]');
  const [kind,item,filter,system,pad]=['kind','item','filter','system','pad'].map(name=>form.elements.namedItem(name));
  const button=form.querySelector('button'),status=root.querySelector('[data-stock-status]');
  const list=root.querySelector('[data-stock-results]');
  let options=[],catalogue,busy=null;
  const normalize=text=>text.toLowerCase().replace(/[^a-z0-9]/g,'');
  const collator=new Intl.Collator('en',{numeric:true,sensitivity:'base'});
  function reset(){
    busy?.abort();
    busy=null;
    list.replaceChildren();
    button.disabled=!item.value;
    status.textContent=item.value?'Ready to search.':'Choose an item to search squad observations.';
  }
  function narrow(){
    const parts=filter.value.toLowerCase().trim().split(/\s+/).map(normalize).filter(Boolean);
    const matches=options.filter(row=>parts.every(part=>row.search.includes(part)));
    const nodes=matches.map(row=>new Option(row.label,row.key));
    if(matches.length!==1)nodes.unshift(new Option(matches.length?'Select from '+matches.length+' items':'No matches',''));
    item.replaceChildren(...nodes);
    item.disabled=!matches.length;
    reset();
    if(!matches.length)status.textContent='No matching item in the catalogue. Try a shorter name or check the category.';
  }
  function changeCategory(){
    filter.value='';
    filter.placeholder=kind.value==='ships'?'Panther Clipper':'5A FSD or Multi-Cannon';
    options=Object.entries(catalogue[kind.value]).map(([key,label])=>({
      key,label,search:normalize(label)+' '+normalize(label.replace(/Frame Shift Drive/gi,'FSD'))
    })).sort((a,b)=>collator.compare(a.label,b.label));
    narrow();
  }
  function field(tag,text){
    const node=document.createElement(tag);
    node.textContent=text;
    return node;
  }
  async function search(event){
    event.preventDefault();
    if(!item.value||busy)return;
    reset();
    const controller=new AbortController();
    busy=controller;
    button.disabled=true;
    status.textContent='Checking recent station reports…';
    const timer=setTimeout(()=>controller.abort(),12000);
    const params=new URLSearchParams({kind:kind.value,item:item.value,pad:pad.value,system:system.value.trim()});
    try{
      const response=await fetch('/api/frontier/station-stock?'+params,{
        cache:'no-store',credentials:'same-origin',signal:controller.signal
      });
      if(busy!==controller)return;
      if([401,403].includes(response.status)){
        status.textContent='Sign in with a squadron member account to search inventory.';
        return;
      }
      const data=await response.json();
      if(busy!==controller)return;
      if(!response.ok||!data.ok||!Array.isArray(data.stations))throw Error('unconfirmed');
      const count=data.stations.length;
      status.textContent=data.label+' · '+(count?
        (data.more?'Showing the 50 newest matches':count+(count===1?' station':' stations'))+' · Newest first':
        'No recent matching reports. Stock may exist at stations the squad has not checked.');
      const rows=data.stations.map(row=>{
        const li=document.createElement('li'),who=document.createElement('div');
        who.append(field('strong',row.station),field('span',row.system));
        const when=new Date(row.observedAt),minutes=Math.max(0,Math.floor((Date.now()-when)/60000));
        const age=minutes<1?'Just now':minutes<60?minutes+' min ago':
          minutes<1440?Math.floor(minutes/60)+' h ago':Math.floor(minutes/1440)+' d ago';
        const seen=field('time',age);
        seen.dateTime=when.toISOString();
        seen.title=when.toLocaleString();
        seen.append(field('span',seen.title));
        li.append(who,field('span',['Pad unknown','Small pad','Medium pad','Large pad'][row.pad||0]),seen);
        return li;
      });
      list.replaceChildren(...rows);
    }catch{
      if(busy===controller)status.textContent='Station reports are unavailable. Please retry.';
    }finally{
      clearTimeout(timer);
      if(busy===controller){busy=null;button.disabled=!item.value;}
    }
  }
  form.addEventListener('submit',search);
  async function open(){
    if(root.hasAttribute('data-trade-inactive'))return;
    observer.disconnect();
    root.hidden=false;
    button.disabled=true;
    status.textContent='Loading ship and module names…';
    try{
      catalogue=await import('./station-stock-catalogue.js?v=1');
      kind.addEventListener('change',changeCategory);
      filter.addEventListener('input',narrow);
      item.addEventListener('change',reset);
      system.addEventListener('input',reset);
      pad.addEventListener('change',reset);
      changeCategory();
    }catch{
      status.textContent='Could not load the catalogue. Reload this page to retry.';
    }
  }
  const observer=new MutationObserver(open);
  observer.observe(root,{attributes:true,attributeFilter:['data-trade-inactive']});
  open();
}
