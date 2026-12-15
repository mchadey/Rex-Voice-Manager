import {useEffect,useState} from "react";
import type {Tenant} from "./TenantRouting";

type Summary={through:string;since:string;timezone:string;incoming:number;staff_answered:number;ivr_exit:number;unattended:number;unknown:number;heatmap:number[][]};
const days=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"];

export default function CallSummary({tenant,onExpired}:{tenant:Tenant;onExpired:()=>void}){
 const [period,setPeriod]=useState(7),[report,setReport]=useState<Summary|null>(null),[message,setMessage]=useState(""),[revision,reload]=useState(0);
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
 const max=report?Math.max(1,...report.heatmap.flat()):1;
 return <section><div className="pbx-heading"><div><h2>Call summary · {tenant.domain_name}</h2><p>Inbound calls by local weekday and hour.</p></div><button onClick={()=>reload(n=>n+1)}>Reload summary</button></div>
  <div className="customer-filters"><label>Report period<select value={period} onChange={e=>setPeriod(Number(e.target.value))}><option value="1">24 hours</option><option value="7">7 days</option><option value="30">30 days</option></select></label></div>
  {message?<p role="status">{message}</p>:!report?<p role="status">Loading call summary…</p>:<>
   <p>{new Date(report.since).toLocaleString()} – {new Date(report.through).toLocaleString()} · {report.timezone}. Unknown outcomes are kept separate.</p>
   <div className="cards">{[["Incoming",report.incoming],["Staff answered",report.staff_answered],["Ended in IVR",report.ivr_exit],["Unattended",report.unattended],["Unknown outcome",report.unknown]].map(([label,count])=><article key={label}><h2>{label}</h2><strong>{count}</strong></article>)}</div>
   <div className="customer-table" style={{overflowX:"auto"}}><table aria-label="Inbound call heat map"><thead><tr><th>Day</th>{Array.from({length:24},(_,h)=><th key={h} scope="col">{String(h).padStart(2,"0")}</th>)}</tr></thead><tbody>{report.heatmap.map((row,d)=><tr key={d}><th scope="row">{days[d]}</th>{row.map((count,h)=><td key={h} title={`${days[d]} ${String(h).padStart(2,"0")}:00 · ${count} incoming calls`} style={{backgroundColor:`rgba(21, 133, 116, ${count?0.12+0.78*count/max:0})`,textAlign:"center",minWidth:28}}>{count||"·"}</td>)}</tr>)}</tbody></table></div>
  </>}
 </section>;
}
