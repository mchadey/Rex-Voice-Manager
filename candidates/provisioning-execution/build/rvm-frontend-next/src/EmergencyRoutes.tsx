import {useEffect,useState} from "react";
import type {Tenant} from "./TenantRouting";

type Report={available:boolean;relations:string[];routes:unknown[];reason:string|null};

export default function EmergencyRoutes({tenant,onExpired}:{tenant:Tenant;onExpired:()=>void}){
 const [report,setReport]=useState<Report|null>(null),[message,setMessage]=useState(""),[reload,setReload]=useState(0);
 useEffect(()=>{const controller=new AbortController();setReport(null);setMessage("");
  async function load(){try{const response=await fetch(`/api/emergency-routes/servers/${tenant.server_id}/${encodeURIComponent(tenant.domain_uuid)}`,{signal:controller.signal,cache:"no-store"});if(response.status===401){onExpired();return}if(!response.ok)throw Error();const result:Report=await response.json();if(!controller.signal.aborted)setReport(result)}catch{if(!controller.signal.aborted)setMessage("Emergency-route evidence could not be loaded. Reload to retry.")}}
  void load();return()=>controller.abort();
 },[tenant.server_id,tenant.domain_uuid,onExpired,reload]);
 return <section className="customer-page"><div className="pbx-heading"><div><h2>Emergency routes · {tenant.domain_name}</h2><p>Read-only E911 and emergency-route evidence for this customer.</p></div><button onClick={()=>setReload(n=>n+1)}>Reload routes</button></div>
  {message?<p role="alert">{message}</p>:!report?<p role="status">Loading emergency-route evidence…</p>:report.available?<article><h3>Native emergency relations detected</h3><p>{report.relations.join(", ")}</p><p>Detailed route fields require a reviewed native schema adapter before display.</p></article>:<article><h3>Emergency-route evidence unavailable</h3><p role="status">{report.reason||"No native emergency-route relation is exposed by this PBX."}</p><p>RVM does not infer emergency routing from ordinary dialplans.</p></article>}
 </section>;
}
