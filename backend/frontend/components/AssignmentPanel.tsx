"use client";
import {useEffect,useState} from "react";
import {businessApi,csrfToken,errorMessage} from "../lib/api";
import type {AssignmentHistory,PageData,Technician,TechnicianAssignment} from "../lib/api";

export default function AssignmentPanel({bookingId,status}:{bookingId:number;status:string}){
 const [open,setOpen]=useState(false),[history,setHistory]=useState<AssignmentHistory|null>(null),[directory,setDirectory]=useState<PageData<Technician>|null>(null),[search,setSearch]=useState(""),[page,setPage]=useState(1),[selected,setSelected]=useState(""),[replacing,setReplacing]=useState<TechnicianAssignment|null>(null),[reason,setReason]=useState(""),[busy,setBusy]=useState(false),[error,setError]=useState(""),[notice,setNotice]=useState("");
 const base=`staff/bookings/${bookingId}/assignments/`;
 const editable=status==="under_review"||status==="processing";
 useEffect(()=>{if(!open)return;let live=true;setHistory(null);setError("");businessApi<AssignmentHistory>(base).then(d=>{if(live)setHistory(d)}).catch(e=>{if(live)setError(errorMessage(e))});return()=>{live=false}},[open,base]);
 useEffect(()=>{if(!open||!editable)return;let live=true;setDirectory(null);setSelected("");const q=new URLSearchParams({page:String(page),search});businessApi<PageData<Technician>>(`staff/technicians/?${q}`).then(d=>{if(live)setDirectory(d)}).catch(e=>{if(live)setError(errorMessage(e))});return()=>{live=false}},[open,editable,search,page]);
 async function change(path:string,body:object,message:string){
  setBusy(true);setError("");setNotice("");
  try{const token=await csrfToken();await businessApi(base+path,"POST",body,token.csrf_token);
   setSelected("");setReplacing(null);setReason("");setNotice(message);
   setHistory(await businessApi<AssignmentHistory>(base));
  }catch(e){setError(errorMessage(e));try{setHistory(await businessApi<AssignmentHistory>(base))}catch{/* original error retained */}}
  finally{setBusy(false)}
 }
 const active=history?.assignments.filter(a=>a.is_active)||[];
 const eligible=directory?.results.filter(t=>!active.some(a=>a.technician_id===t.id))||[];
 return <div className="assignment-panel"><div className="booking-head"><strong>Technician team</strong><button type="button" className="secondary" disabled={busy} onClick={()=>{setOpen(!open);setNotice("");setReplacing(null);setReason("")}}>{open?"Hide assignments":"Manage assignments"}</button></div>
 {open&&<><p className="assignment-hint">{editable?"Add multiple technicians or replace an existing assignment.":"New assignments are closed. End any remaining assignment to revoke access."}</p>{error&&<p className="error" role="alert">{error}</p>}{notice&&<p role="status" className="success">{notice}</p>}
 {history?<><h4>Current assignments ({active.length})</h4>{active.length===0&&<p>No currently assigned technicians.</p>}
 {active.map(a=><div className="assignment-row" key={a.id}><div><strong>{a.technician_name}</strong><small>Assigned {new Date(a.assigned_at).toLocaleString()}</small></div><div className="assignment-actions">{editable&&<button type="button" className="secondary" disabled={busy} onClick={()=>{setReplacing(a);setSelected("");setReason("")}}>Replace</button>}<button type="button" className="secondary danger-text" disabled={busy} onClick={()=>{if(window.confirm(`Remove ${a.technician_name}? They will lose access to this booking.`))void change(`${a.id}/unassign/`,{},"Assignment ended.")}}>Remove</button></div></div>)}
 {editable&&<div className="assignment-form"><h4>{replacing?`Replace ${replacing.technician_name}`:"Add a technician"}</h4><label>Find technician<input value={search} disabled={busy} placeholder="Search name or phone" onChange={e=>{setSearch(e.target.value);setPage(1)}}/></label><label>Technician<select disabled={busy||!directory} value={selected} onChange={e=>setSelected(e.target.value)}><option value="">{directory?"Choose an available technician":"Loading technicians…"}</option>{eligible.map(t=><option key={t.id} value={String(t.id)}>{t.name} · {t.phone_number}</option>)}</select></label>{directory&&<><p>{directory.count} matching staff accounts. Assigned technicians are excluded from this page's choices.</p><div className="pager"><button type="button" disabled={busy||!directory.previous} onClick={()=>setPage(n=>n-1)}>Previous</button><small>Page {page}</small><button type="button" disabled={busy||!directory.next} onClick={()=>setPage(n=>n+1)}>Next</button></div></>}
 {replacing&&<label>Reason (optional)<input value={reason} disabled={busy} maxLength={500} onChange={e=>setReason(e.target.value)}/></label>}
 <div className="assignment-actions"><button type="button" disabled={!selected||busy} onClick={()=>void change(replacing?`${replacing.id}/replace/`:"",{technician_id:Number(selected),...(replacing?{reason}:{})},replacing?"Technician replaced.":"Technician assigned.")}>{busy?"Saving…":replacing?"Confirm replacement":"Assign technician"}</button>{replacing&&<button type="button" className="secondary" disabled={busy} onClick={()=>{setReplacing(null);setReason("");setSelected("")}}>Cancel replacement</button>}</div></div>}
 <details><summary>Assignment history ({history.assignments.length})</summary>{history.assignments.map(a=><div className="assignment-history" key={a.id}><strong>{a.technician_name} — {a.is_active?"Active":"Ended"}</strong><small>Assigned {new Date(a.assigned_at).toLocaleString()} by user #{a.assigned_by_id}</small>{a.unassigned_at&&<small>Ended {new Date(a.unassigned_at).toLocaleString()} by user #{a.unassigned_by_id} {a.end_reason&&` · ${a.end_reason}`}</small>}</div>)}</details>
 {status==="finished"&&<div><h4>Team recorded at completion</h4>{history.completion_technicians.length?history.completion_technicians.map(t=><p key={t.technician_id}>{t.technician_name}</p>):<p>No technicians recorded at completion.</p>}<small>This snapshot is used for future rating attribution and does not change when an assignment ends.</small></div>}</>:!error&&<p>Loading assignments…</p>}</>}
 </div>
}
