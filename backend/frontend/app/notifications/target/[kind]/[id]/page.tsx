"use client";
import {useEffect,useState} from "react";
import {useParams} from "next/navigation";
import Link from "next/link";
import Shell from "../../../../../components/Shell";
import {BookingCard} from "../../../../../components/BookingList";
import {ComplaintCard} from "../../../../../components/Complaints";
import TechnicianBookingCard from "../../../../../components/TechnicianBookingCard";
import {businessApi,ApiError,errorMessage} from "../../../../../lib/api";
import type {Booking,ComplaintDetail,TechnicianBooking} from "../../../../../lib/api";

const paths:Record<string,string>={customer_booking:"bookings/",staff_booking:"staff/bookings/",technician_booking:"technician/bookings/",customer_complaint:"complaints/",staff_complaint:"staff/complaints/"};
export default function NotificationTarget(){
 const {kind,id}=useParams<{kind:string;id:string}>();
 const prefix=Object.hasOwn(paths,kind)?paths[kind]:"";
 const valid=Boolean(prefix&&/^[1-9]\d*$/.test(id));
 const [data,setData]=useState<Booking|ComplaintDetail|TechnicianBooking|null>(null),[error,setError]=useState(""),[revision,setRevision]=useState(0);
 const reload=()=>setRevision(n=>n+1);
 useEffect(()=>{
  let live=true;setData(null);setError("");
  if(!valid){setError("Unknown notification target.");return;}
  businessApi<Booking|ComplaintDetail|TechnicianBooking>(prefix+id+"/").then(d=>{if(live)setData(d)}).catch(e=>{if(live)setError(e instanceof ApiError&&[403,404].includes(e.status)?"This record is no longer accessible.":errorMessage(e))});
  return()=>{live=false};
 },[prefix,id,valid,revision]);
 const complaint=kind==="staff_complaint"||kind==="customer_complaint";
 return <Shell><p><Link href="/notifications/">← Back to notifications</Link></p><h1>{complaint?"Complaint":"Booking"} details</h1>{error?<p className="error" role="alert">{error}</p>:!data?<p>Loading record…</p>:complaint?<ComplaintCard key={kind+id+revision} row={data as ComplaintDetail} prefix={prefix} staff={kind==="staff_complaint"} reload={reload} initialDetail={data as ComplaintDetail}/>:kind==="technician_booking"?<TechnicianBookingCard booking={data as TechnicianBooking}/>:<BookingCard key={kind+id+revision} b={data as Booking} staff={kind==="staff_booking"} prefix={prefix} reload={reload}/>}</Shell>
}
