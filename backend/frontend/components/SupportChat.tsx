"use client";
import {useEffect,useRef,useState} from "react";
import Link from "next/link";
import {api,businessApi,csrfToken,errorMessage,ApiError,supportStaff,supportManager} from "../lib/api";
import {subscribeLive,liveConnected} from "../lib/realtime";
import type {Profile,SupportDetail,SupportMessage,SupportMessages,SupportBookingDetail,PageData} from "../lib/api";

const merge=(a:SupportMessage[],b:SupportMessage[])=>Array.from(new Map([...a,...b].map(m=>[m.sequence,m])).values()).sort((x,y)=>x.sequence-y.sequence);
export default function SupportChat({id}:{id:string}){
 const base="support/conversations/"+id+"/";
 const [profile,setProfile]=useState<Profile|null>(null),[data,setData]=useState<SupportDetail|null>(null),[messages,setMessages]=useState<SupportMessage[]>([]),[more,setMore]=useState(false),[error,setError]=useState(""),[syncError,setSyncError]=useState(""),[busy,setBusy]=useState(false),[olderBusy,setOlderBusy]=useState(false),[draft,setDraft]=useState(""),[agents,setAgents]=useState<{id:number;name:string}[]>([]),[agent,setAgent]=useState(""),[selected,setSelected]=useState<SupportBookingDetail|null>(null),[connected,setConnected]=useState(false);
 const cursor=useRef<number|null>(null),read=useRef(0),retry=useRef<{text:string;id:string}|null>(null),refreshRef=useRef<()=>void>(()=>{}); const scroll=useRef<HTMLDivElement>(null),follow=useRef(true);
 useEffect(()=>{let live=true;api<Profile>("me/").then(p=>{if(live)setProfile(p)}).catch(e=>{if(live)setError(errorMessage(e))});return()=>{live=false}},[]);
 useEffect(()=>{
  if(!profile)return;
  let live=true,running=false,pending=false,last=0;
  async function refresh(){
   if(!live||document.hidden)return;if(running){pending=true;return;}running=true;last=Date.now();
   try{
    const d=await businessApi<SupportDetail>(base);
    if(!live)return;setData(d);read.current=Math.max(read.current,d.read_through);
    const initial=cursor.current===null;
    let pos=cursor.current??0,keep=true,first=true;const incoming:SupportMessage[]=[];
    while(keep&&live){
     const query=initial&&first?"?limit=50":"?limit=100&after="+pos;
     const batch=await businessApi<SupportMessages>(base+"messages/"+query);
     if(!live)return;
     if(initial&&first){setMore(batch.has_more);keep=false;} else keep=batch.has_more;
     incoming.push(...batch.results);
     if(batch.results.length)pos=batch.results[batch.results.length-1].sequence;else keep=false;
     first=false;
    }
    if(!live)return;
    cursor.current=pos;
    if(incoming.length)setMessages(old=>merge(old,incoming));
    if(pos>read.current&&!document.hidden&&document.hasFocus()&&follow.current){
     const r=await businessApi<{read_through:number}>(base+"read/","POST",{through_sequence:pos},(await csrfToken()).csrf_token);
     if(live){read.current=Math.max(read.current,r.read_through);setData(old=>old?{...old,read_through:r.read_through,unread_count:0}:old)}
    }
    if(live)setSyncError("");
   }catch(e){if(live){setSyncError(errorMessage(e));if(e instanceof ApiError&&[401,403,404].includes(e.status)){setData(null);setMessages([]);setSelected(null)}}}finally{running=false;if(live&&pending){pending=false;void refresh()}}
  }
  refreshRef.current=()=>void refresh();
  const unsubscribe=subscribeLive(e=>{if(!live)return;setConnected(liveConnected());if(e==="support.changed"||e==="ready"||e==="offline")void refresh()});setConnected(liveConnected());void refresh();
  const timer=window.setInterval(()=>{if(!liveConnected()||Date.now()-last>=30000)void refresh()},5000);
  window.addEventListener("focus",refresh);document.addEventListener("visibilitychange",refresh);
  return()=>{live=false;unsubscribe();clearInterval(timer);window.removeEventListener("focus",refresh);document.removeEventListener("visibilitychange",refresh);refreshRef.current=()=>{}};
 },[profile,base]);
 useEffect(()=>{if(follow.current&&scroll.current)scroll.current.scrollTop=scroll.current.scrollHeight},[messages]);
 const staff=profile?supportStaff(profile):false,manager=profile?supportManager(profile):false;
 useEffect(()=>{if(!manager)return;let live=true;async function load(){try{let page=1,rows:{id:number;name:string}[]=[];while(live){const d=await businessApi<PageData<{id:number;name:string}>>("support/agents/?page_size=100&page="+page);rows=rows.concat(d.results);if(!d.next)break;page++}if(live)setAgents(rows)}catch(e){if(live)setError(errorMessage(e))}}void load();return()=>{live=false}},[manager]);
 useEffect(()=>{setAgent(data?.assigned_to_id?String(data.assigned_to_id):"")},[data?.assigned_to_id]);
 async function older(){if(!messages.length||olderBusy)return;setOlderBusy(true);setError("");try{follow.current=false;const el=scroll.current,oldHeight=el?.scrollHeight??0;const d=await businessApi<SupportMessages>(base+"messages/?limit=50&before="+messages[0].sequence);setMessages(old=>merge(d.results,old));setMore(d.has_more);requestAnimationFrame(()=>{if(el)el.scrollTop+=el.scrollHeight-oldHeight})}catch(e){setError(errorMessage(e))}finally{setOlderBusy(false)}}
 async function send(e:React.FormEvent){e.preventDefault();const text=draft.trim();if(!text||busy)return;setBusy(true);setError("");try{
  if(!retry.current||retry.current.text!==text)retry.current={text,id:crypto.randomUUID()};
  const m=await businessApi<SupportMessage>(base+"messages/","POST",{text,client_id:retry.current.id},(await csrfToken()).csrf_token);
  retry.current=null;setDraft("");follow.current=true;setMessages(old=>merge(old,[m]));refreshRef.current();
 }catch(e){setError(errorMessage(e))}finally{setBusy(false)}}
 async function action(path:string,body:object){setBusy(true);setError("");try{setData(await businessApi<SupportDetail>(base+path+"/","POST",body,(await csrfToken()).csrf_token));refreshRef.current()}catch(e){setError(errorMessage(e))}finally{setBusy(false)}}
 async function bookingDetails(bookingId:number){setError("");try{setSelected(await businessApi<SupportBookingDetail>(base+"bookings/"+bookingId+"/"))}catch(e){setError(errorMessage(e))}}
 return <><p><Link href="/support/">← Back to conversations</Link></p>{error&&<p className="error" role="alert">{error}</p>}{syncError&&<p className="error" role="alert">{syncError} <button className="secondary" onClick={()=>refreshRef.current()}>Retry</button></p>}
 {!data||!profile?<p>{error||syncError?"Unable to display conversation.":"Loading conversation…"}</p>:<>
 <div className="support-heading"><div><h1>{staff?data.customer_name:"FIXPRO support"} · #{data.id}</h1>{staff&&<p>{data.customer_phone} · {data.assigned_name||"Unassigned"}</p>}</div><span className={"status support-"+data.status}>{data.status_label}</span></div>
 {staff&&data.status!=="closed"&&<section className="support-controls"><div className="pager"><button disabled={busy||data.status==="open"} className="secondary" onClick={()=>void action("status",{status:"open"})}>Open</button><button disabled={busy||data.status==="pending"} className="secondary" onClick={()=>void action("status",{status:"pending"})}>Pending</button><button disabled={busy} onClick={()=>{if(window.confirm("Close this conversation? It will remain in history."))void action("status",{status:"closed"})}}>Close conversation</button></div>{manager?<div className="support-assign"><label>Assign support agent<select value={agent} onChange={e=>setAgent(e.target.value)}><option value="">Unassigned</option>{agents.map(a=><option key={a.id} value={a.id}>{a.name}</option>)}</select></label><button disabled={busy||agent===(data.assigned_to_id?String(data.assigned_to_id):"")} onClick={()=>void action("assignment",{agent_id:agent?Number(agent):null})}>Save assignment</button></div>:<div className="pager">{!data.assigned&&<button disabled={busy} onClick={()=>void action("assignment",{agent_id:profile.id})}>Claim conversation</button>}{data.assigned_to_id===profile.id&&<button disabled={busy} className="secondary" onClick={()=>void action("assignment",{agent_id:null})}>Release assignment</button>}</div>}</section>}
 <p className="live-status" role="status"><span className={connected?"live-dot connected":"live-dot"}/>{connected?"Live updates connected":"Automatic refresh active"}</p><div className="support-workspace"><section className="support-chat"><h2>Messages</h2>{more&&<button className="secondary" disabled={olderBusy} onClick={()=>void older()}>{olderBusy?"Loading…":"Load older messages"}</button>}<div className="support-messages" ref={scroll} onScroll={()=>{const el=scroll.current;if(el){const was=follow.current;follow.current=el.scrollHeight-el.scrollTop-el.clientHeight<40;if(!was&&follow.current)refreshRef.current()}}} aria-label="Conversation messages">
 {!messages.length&&<p>No messages yet.</p>}{messages.map(m=>{const ours=m.sender_side===(staff?"staff":"customer");return <article key={m.id} className={"support-message"+(ours?" support-own":"")}><strong>{m.is_mine?"You":m.sender_side==="staff"?"Support":"Customer"}</strong><p>{m.text}</p><small>{new Date(m.created_at).toLocaleString()}{ours&&" · "+(m.sequence<=data.opposite_read_through?"Seen":"Sent")}</small></article>})}
 </div>{data.status==="closed"?<p>This conversation is closed. {!staff&&<Link href="/support/">Start a new conversation</Link>}</p>:<form onSubmit={send}><label htmlFor="support-message">Your message</label><textarea id="support-message" maxLength={4000} required value={draft} disabled={busy} onChange={e=>setDraft(e.target.value)} placeholder="Write a message…"/><div className="pager"><button disabled={busy||!draft.trim()} type="submit">{busy?"Please wait…":"Send message"}</button></div></form>}</section>
 <section className="support-linked"><h2>Linked bookings</h2>{!data.bookings.length&&<p>No bookings linked.</p>}{data.bookings.map(b=><div className="support-booking" key={b.id}><strong>{b.service_name}</strong><small>{b.reference} · {b.status_label}</small><button className="secondary" onClick={()=>void bookingDetails(b.id)}>View details</button></div>)}{!staff&&data.status!=="closed"&&<p><Link href="/dashboard/">Link another booking</Link> using its Talk to support link.</p>}{selected&&<div className="support-booking-details"><h3>{selected.reference}</h3><p>{selected.customer_name} · {selected.contact_phone}</p><p>{selected.address}</p><p className="preline">{selected.description}</p><p>Preferred: {selected.preferred_date||"Not specified"}</p><p>Scheduled: {selected.scheduled_at?new Date(selected.scheduled_at).toLocaleString():"Not scheduled"}</p><button className="secondary" onClick={()=>setSelected(null)}>Hide details</button></div>}</section></div>
 </>}
 </>
}
