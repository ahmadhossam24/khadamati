"use client";
import Link from "next/link";
import {useEffect,useState} from "react";
import {businessApi,ApiError} from "../lib/api";
import {subscribeLive,liveConnected} from "../lib/realtime";

export default function NotificationNav(){
 const [count,setCount]=useState<number|null>(null);
 useEffect(()=>{
  let active=true,sequence=0,last=0;let unsubscribe:(()=>void)|undefined;
  async function refresh(){
   const current=++sequence;last=Date.now();
   try{const data=await businessApi<{unread_count:number}>("notifications/unread-count/");
     if(active&&current===sequence){setCount(data.unread_count);if(!unsubscribe)unsubscribe=subscribeLive(e=>{if(e==="notifications.changed"||e==="ready"||e==="offline")void refresh()});}
   }catch(e){if(active&&current===sequence){if(e instanceof ApiError&&[401,403].includes(e.status)){unsubscribe?.();unsubscribe=undefined;}setCount(null);}}
  }
  const visible=()=>{if(document.visibilityState==="visible")void refresh()};
  void refresh();
  const timer=window.setInterval(()=>{if(!liveConnected()||Date.now()-last>=30000)visible()},10000);
  window.addEventListener("focus",visible);
  window.addEventListener("fixpro-notifications-changed",refresh);
  document.addEventListener("visibilitychange",visible);
  return()=>{active=false;unsubscribe?.();window.clearInterval(timer);window.removeEventListener("focus",visible);window.removeEventListener("fixpro-notifications-changed",refresh);document.removeEventListener("visibilitychange",visible)};
 },[]);
 if(count===null)return null;
 return <Link className="notification-nav" href="/notifications/" aria-label={count+" unread notifications"}><svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4"/></svg><span>Notifications</span>{count>0&&<span className="notification-count">{count>99?"99+":count}</span>}</Link>
}
