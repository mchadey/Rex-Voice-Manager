import {useEffect,useState} from "react";

type Event={id:number;created_at:string;username:string|null;event:string};
type Report={events:Event[];next:number|null};
const date=(value:string)=>new Intl.DateTimeFormat(undefined,{dateStyle:"medium",timeStyle:"medium"}).format(new Date(value));

export default function AuditLogs({onExpired}:{onExpired:()=>void}){
 const [report,setReport]=useState<Report|null>(null),[error,setError]=useState(""),[before,setBefore]=useState<number|null>(null),[reload,setReload]=useState(0);
 useEffect(()=>{const c=new AbortController();async function load(){setError("");setReport(null);try{const suffix=before===null?"":"?before="+before;const r=await fetch("/api/audit-logs"+suffix,{signal:c.signal,cache:"no-store"});if(r.status===401){onExpired();return}if(!r.ok)throw Error();setReport(await r.json())}catch{if(!c.signal.aborted)setError("Audit log unavailable. Refresh to retry.")}}void load();return()=>c.abort()},[before,reload,onExpired]);
 return <section className="customer-page"><div className="pbx-heading"><div><h1>Audit Logs</h1><p>Sanitized application activity for administrator review. Credentials, tokens and call audio are never included.</p></div><button onClick={()=>{setBefore(null);setReload(v=>v+1)}}>Refresh</button></div>{error&&<p role="alert">{error}</p>}{!report&&!error&&<p role="status">Loading audit events…</p>}{report&&<article><div className="customer-table"><table><thead><tr><th>Time</th><th>User</th><th>Event</th></tr></thead><tbody>{report.events.map(row=><tr key={row.id}><td>{date(row.created_at)}</td><td>{row.username||"System"}</td><td>{row.event}</td></tr>)}</tbody></table></div>{!report.events.length&&<p>No audit events have been recorded.</p>}{report.next!==null&&<button onClick={()=>setBefore(report.next)}>Older events</button>}</article>}</section>;
}
