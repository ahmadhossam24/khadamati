"use client";
import {useParams} from "next/navigation";
import Shell from "../../../../components/Shell";
import SupportChat from "../../../../components/SupportChat";
export default function ConversationPage(){const {id}=useParams<{id:string}>();return <Shell>{/^[1-9]\d*$/.test(id)?<SupportChat key={id} id={id}/>:<p className="error">Invalid conversation.</p>}</Shell>}
