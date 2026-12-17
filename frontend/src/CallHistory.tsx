import {useEffect,useState} from "react";
import type {Tenant} from "./TenantRouting";

type Entry={started:string;direction:string;duration:number;answered:boolean;missed:boolean|null};
type Report={through:null}|{through:string;since:string;more:boolean;entries:Entry[];totals:{legs:number;answered:number;missed:number;unclassified:number}};
const time=(t:string)=>new Date(t).toLocaleString();
export default function CallHistory({tenant,onExpired}:{tenant:Tenant;onExpired:()=>void}){
  const [report,set]=useState<Report|null>(null);
  const [message,notify]=useState("");
  const [days,range]=useState(0);
  const [missed,onlyMissed]=useState(false);
  const [offset,page]=useState(0);
  const [revision,refresh]=useState(0);
  const {server_id:sid,domain_uuid:domain}=tenant;
  useEffect(()=>{
    const controller=new AbortController(),signal=controller.signal;
    async function load(){
      set(null);notify("");
      try{
        const params=new URLSearchParams({days:String(days),offset:String(offset),missed_only:String(missed)});
        const response=await fetch("/api/calls/"+sid+"/"+encodeURIComponent(domain)+"?"+params,{signal,cache:"no-store"});
        if(signal.aborted)return;
        if(response.status===401){onExpired();return}
        if(response.status===404){notify("No enabled call archive for this tenant and PBX configuration.");return}
        if(response.status===403){notify("Administrator access with MFA is required.");return}
        if(!response.ok)throw Error();
        const body=await response.json();
        if(!signal.aborted)set(body);
      }catch{if(!signal.aborted)notify("Call history unavailable. Refresh to retry.")}
    }
    void load();
    return ()=>controller.abort();
  },[sid,domain,offset,days,missed,revision]);
  return <section>
    <div className="pbx-heading"><h2>Call history · {tenant.domain_name}</h2>
      <button onClick={()=>{page(0);refresh(revision+1)}}>Reload history</button></div>
    <div className="customer-filters">
      <label>Report period<select value={days} onChange={e=>{range(Number(e.target.value));page(0)}}>
        <option value="0">All archived history</option>
        <option value="1">24 hours</option><option value="7">7 days</option><option value="30">30 days</option>
        <option value="90">90 days</option><option value="365">1 year</option><option value="730">2 years</option></select></label>
      <label>Show records<select value={missed?"missed":"all"} onChange={e=>{onlyMissed(e.target.value==="missed");page(0)}}>
        <option value="all">All call legs</option><option value="missed">Missed only</option></select></label>
    </div>
    {message?<p role="status">{message}</p>:!report?<p role="status">Loading call history…</p>:report.through===null?
      <p role="status">Waiting for a complete collection window.</p>:<>
      <p>{time(report.since)} – {time(report.through)} · Local time. Totals cover the full period. Multiple legs can belong to one call.</p>
      <div className="cards">{[["Call legs",report.totals.legs],["Answered",report.totals.answered],["Marked missed",report.totals.missed],
        ["Missed status unknown",report.totals.unclassified]].map(([k,v])=><article key={k}><h2>{k}</h2><strong>{v}</strong></article>)}</div>
      {report.entries.length?<div className="customer-table"><table><thead><tr><th>Started</th><th>Direction</th><th>Duration</th><th>Answered</th><th>Missed</th></tr></thead>
        <tbody>{report.entries.map((row,i)=><tr key={i}><td>{time(row.started)}</td><td>{row.direction}</td><td>{row.duration} s</td>
          <td>{row.answered?"Yes":"No"}</td><td>{row.missed===null?"Unknown":row.missed?"Yes":"No"}</td></tr>)}</tbody></table></div>:<p>No matching call legs in this period.</p>}
      <div className="pbx-actions"><button disabled={!offset} onClick={()=>page(offset-50)}>Previous</button>
        <span>Page {offset/50+1}</span><button disabled={!report.more} onClick={()=>page(offset+50)}>Next</button></div>
    </>}
  </section>
}
