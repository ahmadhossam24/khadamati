"use client";
import {useEffect,useState} from "react";
import Shell from "../../components/Shell";
import TechnicianBookingCard from "../../components/TechnicianBookingCard";
import {businessApi,errorMessage,statusLabels} from "../../lib/api";
import type {PageData,TechnicianBooking} from "../../lib/api";

export default function TechnicianPage(){
 const [data,setData]=useState<PageData<TechnicianBooking>|null>(null),[page,setPage]=useState(1),[status,setStatus]=useState(""),[revision,setRevision]=useState(0),[error,setError]=useState("");
 useEffect(()=>{let live=true;setData(null);setError("");const q=new URLSearchParams({page:String(page)});if(status)q.set("status",status);businessApi<PageData<TechnicianBooking>>(`technician/bookings/?${q}`).then(d=>{if(live)setData(d)}).catch(e=>{if(live)setError(errorMessage(e))});return()=>{live=false}},[page,status,revision]);
 return <Shell><div className="booking-head"><div><h1>Assigned bookings</h1><p>View only · Contact your manager to change a booking.</p></div><button className="secondary" style={{width:"auto"}} onClick={()=>setRevision(n=>n+1)}>Refresh</button></div><div className="filters"><label>Status<select value={status} onChange={e=>{setStatus(e.target.value);setPage(1)}}><option value="">All statuses</option>{Object.entries(statusLabels).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label></div>
 {error?<p className="error" role="alert">{error} <a href="/account/">Sign in as a technician</a></p>:!data?<p>Loading assigned bookings…</p>:<><p>{data.count} assigned bookings</p>{!data.results.length&&<p>You have no current assignments.</p>}{data.results.map(b=><TechnicianBookingCard key={b.id} booking={b}/>)}<div className="pager"><button disabled={!data.previous} onClick={()=>setPage(p=>p-1)}>Previous</button><span>Page {page}</span><button disabled={!data.next} onClick={()=>setPage(p=>p+1)}>Next</button></div></>}
 </Shell>
}
