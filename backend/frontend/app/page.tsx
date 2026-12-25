"use client";
import {useEffect,useState} from "react";
import Link from "next/link";
import {PublicReviews} from "../components/Reviews";
import Shell from "../components/Shell";
import {PublicAds,JoinBanner} from "../components/PublicOpportunities";
import {businessApi,errorMessage} from "../lib/api";
import type {Service,PageData} from "../lib/api";
export default function Home(){const [data,setData]=useState<PageData<Service>|null>(null),[error,setError]=useState(""),[page,setPage]=useState(1);useEffect(()=>{let live=true;setData(null);setError("");businessApi<PageData<Service>>(`services/?page=${page}`).then(d=>{if(live)setData(d)}).catch(e=>{if(live)setError(errorMessage(e))});return()=>{live=false}},[page]);return <Shell><div className="hero"><p className="eyebrow">Professional home & business maintenance</p><h1>Your trusted partner for every repair.</h1><p>Browse our services and request help from FIXPRO.</p><a className="action" href="#services">Explore services</a></div><PublicAds home/><h2 id="services">Our services</h2>{error?<p role="alert" className="error">{error}</p>:!data?<p>Loading services…</p>:data.results.length===0?<p>No published services yet.</p>:<><div className="service-grid">{data.results.map(s=><Link className="service-card" key={s.id} href={`/services/${s.slug}/`}>{s.cover_url&&<img src={s.cover_url} alt=""/>}<h3>{s.name}</h3><p>{s.short_description}</p><strong>View service →</strong></Link>)}</div><div className="pager"><button disabled={!data.previous} onClick={()=>setPage(p=>p-1)}>Previous</button><span>Page {page}</span><button disabled={!data.next} onClick={()=>setPage(p=>p+1)}>Next</button></div></>}<JoinBanner/><PublicReviews featured/></Shell>}
