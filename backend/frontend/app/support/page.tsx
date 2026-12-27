"use client";
import {useEffect,useState} from "react";
import {useRouter} from "next/navigation";
import Link from "next/link";
import Shell from "../../components/Shell";
import {api,businessApi,csrfToken,errorMessage,supportStaff,supportCustomer} from "../../lib/api";
import {subscribeLive,liveConnected} from "../../lib/realtime";
import type {PageData,Profile,SupportConversation,SupportDetail} from "../../lib/api";

export default function SupportInbox(){
 const router=useRouter(),[profile,setProfile]=useState<Profile|null>(null),[error,setError]=useState(""),[data,setData]=useState<PageData<SupportConversation>|null>(null),[page,setPage]=useState(1),[status,setStatus]=useState(""),[assignment,setAssignment]=useState("all"),[search,setSearch]=useState(""),[busy,setBusy]=useState(false),[connected,setConnected]=useState(false);
 useEffect(()=>{let live=true;api<Profile>("me/").then(p=>{if(live){if(!supportStaff(p)&&!supportCustomer(p))setError("Customer or support access required.");else setProfile(p)}}).catch(e=>{if(live)setError(errorMessage(e))});return()=>{live=false}},[]);
 const staff=profile?supportStaff(profile):false;
 useEffect(()=>{
  if(!profile)return;
  let live=true,running=false,pending=false,last=0;setData(null);
  async function refresh(){if(!live||document.hidden)return;if(running){pending=true;return;}running=true;last=Date.now();try{const q=new URLSearchParams({page:String(page),status,assignment,search});const d=await businessApi<PageData<SupportConversation>>("support/conversations/?"+q);if(live){setData(d);setError("")}}catch(e){if(live){setError(errorMessage(e));setData(null)}}finally{running=false;if(live&&pending){pending=false;void refresh()}}}
  const unsubscribe=subscribeLive(e=>{if(!live)return;setConnected(liveConnected());if(e==="support.changed"||e==="ready"||e==="offline")void refresh()});setConnected(liveConnected());void refresh();const timer=window.setInterval(()=>{if(!liveConnected()||Date.now()-last>=30000)void refresh()},5000);window.addEventListener("focus",refresh);document.addEventListener("visibilitychange",refresh);
  return()=>{live=false;unsubscribe();clearInterval(timer);window.removeEventListener("focus",refresh);document.removeEventListener("visibilitychange",refresh)};
 },[profile,page,status,assignment,search]);
 async function start(){setBusy(true);setError("");try{const c=await businessApi<SupportDetail>("support/conversations/start/","POST",{},(await csrfToken()).csrf_token);router.push("/support/conversations/"+c.id+"/")}catch(e){setError(errorMessage(e));setBusy(false)}}
 return <Shell><div className="support-heading"><div><h1>{staff?"Support inbox":"My support conversations"}</h1><p>{staff?"View incoming conversations, reply and manage responsibility.":"Talk with FIXPRO support and view your conversation history."}</p></div>{profile&&!staff&&<button disabled={busy} onClick={()=>void start()}>{busy?"Opening…":"Talk to support"}</button>}</div>
 {error&&<p className="error" role="alert">{error} {!profile&&<Link href="/account/">Sign in</Link>}</p>}
 {profile&&<><p className="live-status" role="status"><span className={connected?"live-dot connected":"live-dot"}/>{connected?"Live updates connected":"Automatic refresh active"}</p><div className="filters"><label>Status<select value={status} onChange={e=>{setStatus(e.target.value);setPage(1)}}><option value="">All</option><option value="open">Open</option><option value="pending">Pending</option><option value="closed">Closed</option></select></label>{staff&&<><label>Assignment<select value={assignment} onChange={e=>{setAssignment(e.target.value);setPage(1)}}><option value="all">All</option><option value="mine">Assigned to me</option><option value="unassigned">Unassigned</option></select></label><label>Search<input value={search} onChange={e=>{setSearch(e.target.value);setPage(1)}} placeholder="Customer, phone, booking reference"/></label></>}</div>
 {!data?(error?null:<p>Loading conversations…</p>):<><p>{data.count} conversations</p>{!data.results.length&&<p>No conversations found.</p>}<div className="support-list">{data.results.map(c=><Link key={c.id} href={"/support/conversations/"+c.id+"/"} className={"support-row"+(c.unread_count?" support-unread":"")}><div><strong>{staff?c.customer_name:"Support conversation"} · #{c.id}</strong><small>{staff?c.customer_phone+" · "+(c.assigned_name||"Unassigned"):c.assigned?"Assigned to support":"Support team"} · Updated {new Date(c.updated_at).toLocaleString()}</small></div><div className="support-row-state"><span className={"status support-"+c.status}>{c.status_label}</span>{c.unread_count>0&&<span className="notification-count" aria-label={c.unread_count+" unread messages"}>{c.unread_count}</span>}</div></Link>)}</div><div className="pager"><button disabled={!data.previous} onClick={()=>setPage(n=>n-1)}>Previous</button><span>Page {page}</span><button disabled={!data.next} onClick={()=>setPage(n=>n+1)}>Next</button></div></>}</>}
 </Shell>
}
