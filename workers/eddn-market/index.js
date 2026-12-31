import { DurableObject } from 'cloudflare:workers';

function deadline(env) {
  const start=Date.parse(env.PILOT_START_UTC);
  const until=start+86400000, now=Date.now();
  return start<=now && now<until ? Math.floor(until/1000) : 0;
}

const unavailable=()=>new Response(null,{status:503});
const singleton=env=>env.RELAY.getByName('public-commodity-v1');

export class MarketListener extends DurableObject {
  // Searches cannot start containers. The scheduled event owns the only start path.
  async tick(){
    const container=this.ctx.container;
    const until=deadline(this.env);
    if(!until){
      if(container.running)await container.destroy();
      return;
    }
    if(!container.running){
      container.start({image:container.images.base,instance:'lite',enableInternet:true,
        env:{PILOT_UNTIL:String(until)}});
    }
    await container.setInactivityTimeout(12*60*1000);
  }

  async fetch(request){
    const container=this.ctx.container;
    if(!deadline(this.env)||!container.running)return unavailable();
    return container.getTcpPort(8080).fetch('http://listener/lookup',{
      method:'POST',body:await request.arrayBuffer(),headers:{'Content-Type':'application/json'},
    });
  }
}

export default {
  async scheduled(_event,env){
    await singleton(env).tick();
  },
  async fetch(request,env){
    if(!deadline(env)||request.method!=='POST'||new URL(request.url).pathname!=='/lookup')return unavailable();
    const n=Number(request.headers.get('content-length'));
    if(!Number.isInteger(n)||n<1||n>8192)return new Response(null,{status:400});
    // The private service accepts only the lookup request. No member headers.
    try{return await singleton(env).fetch(new Request('https://internal/lookup',{
      method:'POST',body:await request.arrayBuffer()
    }));}catch{return unavailable();}
  }
};
