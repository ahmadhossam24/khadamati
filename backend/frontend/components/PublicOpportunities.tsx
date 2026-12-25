"use client";
import {useEffect,useState} from "react";
import type {FormEvent} from "react";
import Link from "next/link";
import {businessApi,csrfToken,errorMessage,ApiError} from "../lib/api";
import type {PageData,Advertisement,Service} from "../lib/api";
import {Pager} from "./Reviews";

export function AdvertisementCard({ad}:{ad:Advertisement}){
 return <article className="ad-card">{ad.image_url&&<img className="ad-image" src={ad.image_url} alt={ad.title}/>}<div className="ad-copy"><span className="ad-label">Advertisement</span><h3>{ad.title}</h3><p className="preline">{ad.description}</p>{ad.destination_url&&/^https?:\/\//i.test(ad.destination_url)&&<a className="action" href={ad.destination_url} target="_blank" rel="noopener noreferrer">Visit advertiser</a>}</div></article>
}
export function PublicAds({home=false}:{home?:boolean}){
 const [data,setData]=useState<PageData<Advertisement>|null>(null),[page,setPage]=useState(1),[error,setError]=useState("");
 useEffect(()=>{
  let live=true,sequence=0;setData(null);setError("");
  async function refresh(){
   const current=++sequence;
   try{const d=await businessApi<PageData<Advertisement>>("advertisements/?page="+page+"&page_size="+(home?6:20));if(live&&current===sequence){setData(d);setError("")}}
   catch(e){if(live&&current===sequence){setData(null);if(e instanceof ApiError&&e.status===404&&page>1){setPage(p=>Math.max(1,p-1));return;}setError(errorMessage(e))}}
  }
  const visible=()=>{if(document.visibilityState==="visible")void refresh()};
  void refresh();const timer=window.setInterval(visible,10000);
  window.addEventListener("focus",visible);document.addEventListener("visibilitychange",visible);
  return()=>{live=false;window.clearInterval(timer);window.removeEventListener("focus",visible);document.removeEventListener("visibilitychange",visible)};
 },[page,home]);
 return <div className="advertising-section">{(data?.results.length||0)>0&&<><div className="booking-head"><h2>Advertisements</h2>{home&&<Link href="/advertisements/">View all</Link>}</div><div className="ad-grid">{data?.results.map(ad=><AdvertisementCard key={ad.id} ad={ad}/>)}</div>{!home&&data&&<Pager data={data} page={page} setPage={setPage}/>}</>}
 {!home&&(!data&&!error?<p>Loading advertisements…</p>:data?.results.length===0?<p>No active advertisements at the moment.</p>:null)}{error&&<p className="error" role="alert">{error}</p>}<div className="advertise-banner"><div><h3>Advertise with FIXPRO</h3><p>Promote your business, products or services to our customers.</p></div><Link className="action" href="/advertise/">Request an advertisement</Link></div></div>
}
export function JoinBanner(){
 return <section className="join-banner"><div><h2>Work or train with FIXPRO</h2><p>Are you a technician, or looking to learn a trade? Apply to join our team.</p></div><Link href="/join-us/" className="action">Apply now</Link></section>
}
export function IntakeForm({application=false}:{application?:boolean}){
 const [services,setServices]=useState<Service[]>([]),[loading,setLoading]=useState(application),[serviceError,setServiceError]=useState(""),[field,setField]=useState(""),[busy,setBusy]=useState(false),[error,setError]=useState(""),[reference,setReference]=useState("");
 const [retry,setRetry]=useState(0);
 useEffect(()=>{
  if(!application)return;
  let live=true;setLoading(true);setServiceError("");
  async function load(){
   try{const rows:Service[]=[];let page=1;while(true){const data=await businessApi<PageData<Service>>("services/?page_size=100&page="+page);if(!live)return;rows.push(...data.results);if(!data.next)break;page++;}
   if(live)setServices(rows);
   }catch(e){if(live)setServiceError(errorMessage(e))}finally{if(live)setLoading(false)}
  }
  void load();return()=>{live=false};
 },[application,retry]);
 async function submit(e:FormEvent<HTMLFormElement>){
  e.preventDefault();const form=e.currentTarget;
  setBusy(true);setError("");
  try{
   const body=new FormData(form);
   if(application){if(field==="other"){body.delete("service_id")}else{body.delete("other_field");body.set("service_id",field)}}
   const fileKey=application?"cv":"image";const file=body.get(fileKey);if(!(file instanceof File)||file.size===0)body.delete(fileKey);
   const token=await csrfToken();const row=await businessApi<{reference:string;status:string}>(application?"applications/":"advertisement-requests/","POST",body,token.csrf_token);
   setReference(row.reference);form.reset();setField("");
  }catch(e){setError(errorMessage(e))}finally{setBusy(false)}
 }
 if(reference)return <section className="intake-form"><h2>{application?"Application received":"Request received"}</h2><p role="status" className="success">Your {application?"application":"advertisement request"} was submitted successfully. Our team will review it.</p><p className="reference"><strong>Reference:</strong> {reference}</p><p>Keep this reference for any follow-up.</p><Link href="/" className="action">Back to homepage</Link></section>;
 return <section className="intake-form"><form onSubmit={submit}><label>Full name<input name="name" autoComplete="name" required maxLength={160}/></label><label>Phone number (including country code)<input name="phone" type="tel" autoComplete="tel" placeholder="+20…" required maxLength={60}/></label>
 {application?<><label>Apply for<select name="application_type" required defaultValue=""><option value="" disabled>Choose work or training</option><option value="work">Work</option><option value="train">Training</option></select></label><label>Field<select name="service_id" required value={field} disabled={loading} onChange={e=>setField(e.target.value)}><option value="">{loading?"Loading services…":"Select your field"}</option>{services.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}<option value="other">Other field</option></select></label>{serviceError&&<p className="error">Could not load services. You can choose Other or <button type="button" className="secondary" onClick={()=>setRetry(n=>n+1)}>Retry</button></p>}{field==="other"&&<label>Specify your field<input required name="other_field" maxLength={160}/></label>}<label>CV (optional, PDF up to 5 MB)<input name="cv" type="file" accept="application/pdf,.pdf"/></label><label>Notes (optional)<textarea name="notes" maxLength={3000} placeholder="Tell us about your experience or what you would like to learn."/></label></>:<><label>Business or advertiser name (optional)<input name="business_name" maxLength={160}/></label><label>Email (optional)<input type="email" name="email" autoComplete="email"/></label><label>Describe the advertisement<textarea name="description" required maxLength={5000}/></label><label>Supporting image (optional, JPEG/PNG up to 5 MB)<input name="image" type="file" accept="image/jpeg,image/png"/></label></>}
 <p className="notification-muted">Your details will be shared with authorized FIXPRO managers for review.</p><button disabled={busy||(application&&loading)}>{busy?"Submitting…":application?"Submit application":"Submit advertisement request"}</button>{error&&<p className="error" role="alert">{error}</p>}</form></section>
}
