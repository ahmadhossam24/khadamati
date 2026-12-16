"use client";
import {useEffect,useState} from "react";
import Shell from "../../components/Shell";
import BookingList from "../../components/BookingList";
import ServiceManager from "../../components/ServiceManager";
import {api,errorMessage} from "../../lib/api";
export default function Staff(){const [allowed,setAllowed]=useState(false),[error,setError]=useState(""),[tab,setTab]=useState("bookings");useEffect(()=>{let live=true;api("access/manager/").then(()=>{if(live)setAllowed(true)}).catch(e=>{if(live)setError(errorMessage(e))});return()=>{live=false}},[]);return <Shell><h1>Staff portal</h1>{error?<p className="error" role="alert">Manager access required. <a href="/account/">Sign in</a> ({error})</p>:!allowed?<p>Checking permissions…</p>:<><div className="pager"><button className={tab==="bookings"?"":"secondary"} onClick={()=>setTab("bookings")}>Maintenance requests</button><button className={tab==="services"?"":"secondary"} onClick={()=>setTab("services")}>Services manager</button></div>{tab==="bookings"?<BookingList staff/>:<ServiceManager/>}</>}</Shell>}
