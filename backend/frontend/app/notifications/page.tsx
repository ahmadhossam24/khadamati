"use client";
import {useEffect,useRef,useState} from "react";
import {useRouter} from "next/navigation";
import Shell from "../../components/Shell";
import {Pager} from "../../components/Reviews";
import {businessApi,csrfToken,errorMessage,ApiError,notificationChanged} from "../../lib/api";
import {subscribeLive,liveConnected} from "../../lib/realtime";
import type {NotificationItem,NotificationPage} from "../../lib/api";

export default function Notifications(){
 const router=useRouter();
 const [data,setData]=useState<NotificationPage|null>(null),[page,setPage]=useState(1),[unread,setUnread]=useState(false),[revision,setRevision]=useState(0),[error,setError]=useState(""),[authNeeded,setAuthNeeded]=useState(false),[busy,setBusy]=useState(false);
 const sequence=useRef(0);
 useEffect(()=>{
  let live=true,last=0;let unsubscribe:(()=>void)|undefined;
  setData(null);setError("");setAuthNeeded(false);
  async function refresh(){
   const current=++sequence.current;last=Date.now();
   try{
    const d=await businessApi<NotificationPage>("notifications/?page="+page+"&unread="+unread);
    if(live&&current===sequence.current){setData(d);setError("");setAuthNeeded(false);if(!unsubscribe)unsubscribe=subscribeLive(e=>{if(e==="notifications.changed"||e==="ready"||e==="offline")void refresh()})}
   }catch(e){if(live&&current===sequence.current){
     if(e instanceof ApiError&&e.status===404&&page>1){setPage(p=>Math.max(1,p-1));return;}
     if(e instanceof ApiError&&[401,403].includes(e.status)){setData(null);setAuthNeeded(true);unsubscribe?.();unsubscribe=undefined;}
     setError(errorMessage(e));
   }}
  }
  void refresh();
  const onVisible=()=>{if(document.visibilityState==="visible")void refresh()};
  const timer=window.setInterval(()=>{if(!liveConnected()||Date.now()-last>=30000)onVisible()},10000);
  window.addEventListener("focus",onVisible);
  document.addEventListener("visibilitychange",onVisible);
  return()=>{live=false;unsubscribe?.();window.clearInterval(timer);window.removeEventListener("focus",onVisible);document.removeEventListener("visibilitychange",onVisible)};
 },[page,unread,revision]);
 async function mark(item:NotificationItem,open=false){
  setBusy(true);setError("");
  try{
   let updated=item;
   if(!item.read_at||open)updated=await businessApi<NotificationItem>("notifications/"+item.id+"/read/","POST",{},(await csrfToken()).csrf_token);
   notificationChanged();
   if(open&&updated.target_url&&(/^\/notifications\/target\/(customer_booking|staff_booking|technician_booking|customer_complaint|staff_complaint|staff_ad_request|staff_application|public_advertisement)\/[1-9]\d*\/$/.test(updated.target_url)||/^\/support\/conversations\/[1-9]\d*\/$/.test(updated.target_url))){router.push(updated.target_url);return;}
   if(open&&!updated.target_url)setError("This related record is no longer accessible.");
   setRevision(n=>n+1);
  }catch(e){setError(errorMessage(e))}finally{setBusy(false)}
 }
 async function readAll(){
  setBusy(true);setError("");
  try{
   await businessApi("notifications/read-all/","POST",{},(await csrfToken()).csrf_token);
   notificationChanged();setPage(1);setRevision(n=>n+1);
  }catch(e){setError(errorMessage(e))}finally{setBusy(false)}
 }
 return <Shell><div className="booking-head"><div><h1>Notifications</h1>{data&&<p aria-live="polite">{data.unread_count} unread</p>}</div>{data&&<div className="pager"><button className="secondary" disabled={busy||data.unread_count===0} onClick={()=>void readAll()}>Mark all as read</button><button className="secondary" disabled={busy} onClick={()=>setRevision(n=>n+1)}>Refresh</button></div>}</div>
 {error&&<p className="error" role="alert">{error} {authNeeded&&<a href="/account/">Sign in</a>}</p>}
 <div className="notification-filters" aria-label="Notification filters"><button className={unread?"secondary":""} aria-pressed={!unread} onClick={()=>{setUnread(false);setPage(1)}} disabled={busy}>All</button><button className={unread?"":"secondary"} aria-pressed={unread} onClick={()=>{setUnread(true);setPage(1)}} disabled={busy}>Unread</button></div>
 {!data&&!error?<p>Loading notifications…</p>:data&&<>{data.results.length===0&&<section><p>{unread?"You're all caught up.":"There are no notifications yet."}</p></section>}{data.results.map(n=><article key={n.id} className={"notification-card"+(n.read_at?"":" notification-unread")}><div className="notification-content"><div className="booking-head"><h3>{n.title}</h3>{!n.read_at&&<span className="notification-dot"><span>Unread</span></span>}</div><p>{n.message}</p><time dateTime={n.occurred_at}>{new Date(n.occurred_at).toLocaleString()}</time>{!n.target_url&&<p className="notification-muted">Related record is not currently accessible.</p>}</div><div className="notification-actions">{n.target_url&&<button disabled={busy} onClick={()=>void mark(n,true)}>Open</button>}{!n.read_at&&<button className="secondary" disabled={busy} onClick={()=>void mark(n)}>Mark as read</button>}</div></article>)}<Pager data={data} page={page} setPage={setPage}/></>}
 </Shell>
}
