"use client";
import {useEffect,useState} from "react";
import {useParams,useRouter} from "next/navigation";
import Link from "next/link";
import Shell from "../../../../components/Shell";
import {businessApi,csrfToken,errorMessage} from "../../../../lib/api";
import type {SupportDetail} from "../../../../lib/api";
export default function StartSupport(){
 const {bookingId}=useParams<{bookingId:string}>(),router=useRouter(),[error,setError]=useState("");
 useEffect(()=>{let live=true;
  if(!/^[1-9]\d*$/.test(bookingId)){setError("Invalid booking.");return;}
  csrfToken().then(({csrf_token})=>businessApi<SupportDetail>("support/conversations/start/","POST",{booking_id:Number(bookingId)},csrf_token)).then(c=>{if(live)router.replace("/support/conversations/"+c.id+"/")}).catch(e=>{if(live)setError(errorMessage(e))});
  return()=>{live=false};
 },[bookingId,router]);
 return <Shell><h1>Talk to support</h1>{error?<p className="error" role="alert">{error}</p>:<p>Opening your support conversation…</p>}<p><Link href="/dashboard/">Back to my bookings</Link></p></Shell>
}
