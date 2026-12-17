import {useEffect,useState} from "react";
import type {Tenant} from "./TenantRouting";

type Summary={through:string;since:string;timezone:string;incoming:number;staff_answered:number;ivr_exit:number;unattended:number;unknown:number;heatmap:number[][]};
type Source={server_id:number;domain_uuid:string;enabled:boolean;start_at:string;timezone:string;last_success:string|null;collecting:boolean;server_enabled:boolean;revision_current:boolean};
const days=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"];
function localStart(){const d=new Date(Date.now()-7*86400000);return new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,16)}

export default function CallSummary({tenant,onExpired}:{tenant:Tenant;onExpired:()=>void}){
 const [period,setPeriod]=useState(7),[report,setReport]=useState<Summary|null>(null),[message,setMessage]=useState(""),[revision,reload]=useState(0);
 const [source,setSource]=useState<Source|null>(null),[sourceMessage,setSourceMessage]=useState(""),[sourceBusy,setSourceBusy]=useState(false);
 const [zone,setZone]=useState(()=>Intl.DateTimeFormat().resolvedOptions().timeZone||"UTC"),[start,setStart]=useState(localStart);
 useEffect(()=>{const control=new AbortController();setSource(null);setSourceMessage("");
  async function loadSource(){try{const response=await fetch("/api/calls/sources",{signal:control.signal,cache:"no-store"});
   if(response.status===401){onExpired();return}
   if(response.status===403){setSourceMessage("Set up an authenticator to manage call collection.");return}
   if(response.status===404){setSourceMessage("Source enrollment is not available in this backend build yet.");return}
   if(!response.ok)throw Error();
   const rows:Source[]=await response.json();const current=rows.find(s=>s.server_id===tenant.server_id&&s.domain_uuid===tenant.domain_uuid)||null;
   if(!control.signal.aborted){setSource(current);if(current)setZone(current.timezone)}
  }catch{if(!control.signal.aborted)setSourceMessage("Call collection settings could not be loaded.")}}
  void loadSource();return()=>control.abort();
 },[tenant.server_id,tenant.domain_uuid,revision]);
 useEffect(()=>{const control=new AbortController();setReport(null);setMessage("");
  async function load(){try{const response=await fetch(`/api/calls/${tenant.server_id}/${encodeURIComponent(tenant.domain_uuid)}/summary?days=${period}`,{signal:control.signal,cache:"no-store"});
   if(response.status===401){onExpired();return}
   if(response.status===404||response.status===409){setMessage("Call summary is not available for this tenant yet. The call archive and route evidence must be enabled and complete.");return}
   if(response.status===403){setMessage("Administrator access with MFA is required.");return}
   if(!response.ok)throw Error("summary request failed");
   const result:Summary=await response.json();
   if(!Number.isInteger(result.incoming)||!Array.isArray(result.heatmap)||result.heatmap.length!==7||result.heatmap.some(row=>!Array.isArray(row)||row.length!==24))throw Error("invalid summary");
   if(!control.signal.aborted)setReport(result);
  }catch{if(!control.signal.aborted)setMessage("Call summary could not be loaded. Reload to try again.")}}
  void load();return()=>control.abort();
 },[tenant.server_id,tenant.domain_uuid,period,revision]);
 async function changeSource(method:"POST"|"PUT",body:object){setSourceBusy(true);setSourceMessage("");
  try{const suffix=method==="POST"?"/source":"/source";const response=await fetch(`/api/calls/${tenant.server_id}/${encodeURIComponent(tenant.domain_uuid)}${suffix}`,{method,headers:{"Content-Type":"application/json"},body:JSON.stringify(body),cache:"no-store"});
   if(response.status===401){onExpired();return}
   if(response.status===403){setSourceMessage("Administrator access with MFA is required.");return}
   if(!response.ok){setSourceMessage(response.status===409?"PBX source validation failed or collection is incomplete; check the reader, schema and current source state.":response.status===422?"Check the collection start and IANA time zone.":"Call collection settings could not be saved.");return}
   reload(n=>n+1);
  }catch{setSourceMessage("Call collection settings could not be saved. Retry when the API is available.")}
  finally{setSourceBusy(false)}
 }
 const max=report?Math.max(1,...report.heatmap.flat()):1;
 return <section><div className="pbx-heading"><div><h2>Call summary · {tenant.domain_name}</h2><p>Inbound calls by local weekday and hour.</p></div><button onClick={()=>reload(n=>n+1)}>Reload summary</button></div>
  <article><h3>Call collection</h3>{sourceMessage&&<p role="status">{sourceMessage}</p>}
   {source?<><p>{source.enabled?"Collection enabled":"Collection paused"} · Starts {new Date(source.start_at).toLocaleString()} · {source.timezone}{source.last_success?` · Collected through ${new Date(source.last_success).toLocaleString()}`:" · No complete collection yet"}</p>
    {!source.revision_current&&<p role="status">PBX settings changed. Revalidate the reader before resuming collection.</p>}
    <div className="customer-filters"><label>Tenant time zone<input value={zone} onChange={e=>setZone(e.target.value)} maxLength={64} placeholder="America/Toronto"/></label></div>
    <button disabled={sourceBusy||source.collecting} onClick={()=>void changeSource("PUT",{enabled:!source.enabled,timezone:zone})}>{sourceBusy?"Saving…":source.enabled?"Pause collection":"Enable collection"}</button>{source.collecting&&<span> A collection window is in progress.</span>}
   </>:<><p>Enroll this tenant in bounded, read-only call collection. Collection starts paused.</p>
    <div className="customer-filters"><label>Collect from<input type="datetime-local" value={start} onChange={e=>setStart(e.target.value)}/></label><label>Tenant time zone<input value={zone} onChange={e=>setZone(e.target.value)} maxLength={64} placeholder="America/Toronto"/></label></div>
    <button disabled={sourceBusy||!start} onClick={()=>void changeSource("POST",{start_at:new Date(start).toISOString(),timezone:zone})}>{sourceBusy?"Enrolling…":"Enroll tenant"}</button>
   </>}
  </article>
  <div className="customer-filters"><label>Report period<select value={period} onChange={e=>setPeriod(Number(e.target.value))}><option value="1">24 hours</option><option value="7">7 days</option><option value="30">30 days</option></select></label></div>
  {message?<p role="status">{message}</p>:!report?<p role="status">Loading call summary…</p>:<>
   <p>{new Date(report.since).toLocaleString()} – {new Date(report.through).toLocaleString()} · {report.timezone}. Unknown outcomes are kept separate.</p>
   <div className="cards">{[["Incoming",report.incoming],["Staff answered",report.staff_answered],["IVR answered · no staff answer",report.ivr_exit],["Unattended",report.unattended],["Unknown outcome",report.unknown]].map(([label,count])=><article key={label}><h2>{label}</h2><strong>{count}</strong></article>)}</div>
   <p>“IVR answered · no staff answer” means an IVR leg answered and no staff leg answered in the archived records. Call-detail records do not show IVR key presses or caller wait time, so this count cannot confirm that a caller was stuck in the IVR.</p>
   <div className="customer-table" style={{overflowX:"auto"}}><table aria-label="Inbound call heat map"><thead><tr><th>Day</th>{Array.from({length:24},(_,h)=><th key={h} scope="col">{String(h).padStart(2,"0")}</th>)}</tr></thead><tbody>{report.heatmap.map((row,d)=><tr key={d}><th scope="row">{days[d]}</th>{row.map((count,h)=><td key={h} title={`${days[d]} ${String(h).padStart(2,"0")}:00 · ${count} incoming calls`} style={{backgroundColor:`rgba(21, 133, 116, ${count?0.12+0.78*count/max:0})`,textAlign:"center",minWidth:28}}>{count||"·"}</td>)}</tr>)}</tbody></table></div>
  </>}
 </section>;
}
