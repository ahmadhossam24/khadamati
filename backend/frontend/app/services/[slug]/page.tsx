"use client";
import {useEffect,useState} from "react";
import {useParams} from "next/navigation";
import {PublicReviews} from "../../../components/Reviews";
import Shell from "../../../components/Shell";
import BookingForm from "../../../components/BookingForm";
import {businessApi,errorMessage} from "../../../lib/api";
import type {Service} from "../../../lib/api";
export default function ServicePage(){const {slug}=useParams<{slug:string}>();const [service,setService]=useState<Service|null>(null),[error,setError]=useState("");useEffect(()=>{let live=true;setService(null);setError("");businessApi<Service>(`services/${encodeURIComponent(slug)}/`).then(d=>{if(live)setService(d)}).catch(e=>{if(live)setError(errorMessage(e))});return()=>{live=false}},[slug]);return <Shell><a href="/">← All services</a>{error?<p role="alert" className="error">{error}</p>:!service?<p>Loading service…</p>:<><div className="hero"><h1>{service.name}</h1><p>{service.short_description}</p></div><div className="two detail-grid"><section>{service.cover_url&&<img className="cover" src={service.cover_url} alt=""/>}<h2>About this service</h2><p className="preline">{service.description}</p></section><BookingForm serviceId={service.id}/></div><PublicReviews serviceId={service.id}/></>}</Shell>}
