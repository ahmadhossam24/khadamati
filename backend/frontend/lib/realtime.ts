/** One same-origin, authenticated updates socket per active browser tab.
 * Signals are invalidations, not data. REST still owns authorization and storage.
 */
export type LiveEvent = "ready" | "offline" | "support.changed" | "notifications.changed";
type Listener = (event:LiveEvent)=>void;
const listeners=new Set<Listener>();
let socket:WebSocket|null=null, connected=false, attempt=0;
let reconnectTimer:number|undefined, heartbeat:number|undefined, deadline:number|undefined;
let retryBlocked=false;
export const liveConnected=()=>connected;
function signal(event:LiveEvent){for(const fn of Array.from(listeners)){try{fn(event)}catch(e){console.error("Live update listener failed",e)}}}
function clearTimers(){window.clearInterval(heartbeat);window.clearTimeout(deadline);heartbeat=undefined;deadline=undefined;}
function retry(){
 if(!listeners.size||retryBlocked||reconnectTimer!==undefined)return;
 const delay=Math.min(30000,1000*2**Math.min(attempt++,5))+Math.random()*300;
 reconnectTimer=window.setTimeout(()=>{reconnectTimer=undefined;connect()},delay);
}
function connect(){
 if(!listeners.size||socket||retryBlocked)return;
 const scheme=window.location.protocol==="https:"?"wss:":"ws:";
 let ws:WebSocket;
 try{ws=new WebSocket(scheme+"//"+window.location.host+"/ws/updates/")}catch{signal("offline");retry();return;}
 socket=ws;
 const current=()=>socket===ws;
 deadline=window.setTimeout(()=>{if(current())ws.close()},8000);
 ws.onmessage=(ev)=>{
  if(!current()||typeof ev.data!=="string")return;
  let type:unknown;try{type=JSON.parse(ev.data).type}catch{return;}
  if(type==="ready"){
   if(connected)return;
   window.clearTimeout(deadline);deadline=undefined;connected=true;attempt=0;signal("ready");
   heartbeat=window.setInterval(()=>{
    if(!current()||ws.readyState!==WebSocket.OPEN)return;
    if(deadline!==undefined){ws.close();return;}
    ws.send('{"type":"ping"}');
    deadline=window.setTimeout(()=>{if(current())ws.close()},10000);
   },20000);
  }else if(type==="pong"&&connected){window.clearTimeout(deadline);deadline=undefined;}
  else if(connected&&(type==="support.changed"||type==="notifications.changed"))signal(type);
 };
 ws.onerror=()=>{if(current())ws.close()};
 ws.onclose=(ev)=>{
  if(!current())return;
  socket=null;connected=false;clearTimers();
  // A revoked/expired session should not cause a reconnect storm. REST will
  // identify authentication loss; a future subscriber can reconnect.
  if(ev.code===4401)retryBlocked=true;
  signal("offline");retry();
 };
}
function wake(){
 if(!listeners.size||document.hidden)return;
 if(!socket&&!retryBlocked){window.clearTimeout(reconnectTimer);reconnectTimer=undefined;connect();}
}
export function subscribeLive(listener:Listener){
 const first=listeners.size===0;listeners.add(listener);
 if(first){
  retryBlocked=false;attempt=0;
  window.addEventListener("online",wake);window.addEventListener("focus",wake);
  document.addEventListener("visibilitychange",wake);
  connect();
 }else if(connected){queueMicrotask(()=>{if(listeners.has(listener)&&connected)listener("ready")});}
 return ()=>{
  listeners.delete(listener);
  if(listeners.size)return;
  window.removeEventListener("online",wake);window.removeEventListener("focus",wake);document.removeEventListener("visibilitychange",wake);
  window.clearTimeout(reconnectTimer);reconnectTimer=undefined;clearTimers();
  const ws=socket;socket=null;connected=false;retryBlocked=false;attempt=0;ws?.close();
 };
}
