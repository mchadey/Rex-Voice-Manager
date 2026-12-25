import {useEffect,useState} from "react";

type RecordingTenant={server_id:number;server_name:string;domain_uuid:string;recordings:number;first_recording:string;latest_recording:string;total_seconds:number};
type Report={recordings:RecordingTenant[];next:number|null};
const date=(value:string)=>new Intl.DateTimeFormat(undefined,{dateStyle:"medium",timeStyle:"short"}).format(new Date(value));
const duration=(value:number)=>{const n=Math.max(0,Math.round(Number(value)||0));return String(Math.floor(n/3600))+":"+String(Math.floor(n/60)%60).padStart(2,"0")+":"+String(n%60).padStart(2,"0")};

export default function Recordings({onExpired}:{onExpired:()=>void}){
 const [report,setReport]=useState<Report|null>(null),[error,setError]=useState(""),[after,setAfter]=useState(0),[reload,setReload]=useState(0);
 useEffect(()=>{const c=new AbortController();async function load(){setError("");setReport(null);try{const r=await fetch("/api/recordings?after="+after,{signal:c.signal,cache:"no-store"});if(r.status===401){onExpired();return}if(!r.ok)throw Error();setReport(await r.json())}catch{if(!c.signal.aborted)setError("Recording inventory unavailable. Refresh to retry.")}}void load();return()=>c.abort()},[after,reload,onExpired]);
 return <section className="customer-page"><div className="pbx-heading"><div><h1>Recordings</h1><p>Archived audio inventory grouped by PBX tenant. Open Call history to play or download a recording.</p></div><button onClick={()=>{setAfter(0);setReload(v=>v+1)}}>Refresh</button></div>{error&&<p role="alert">{error}</p>}{!report&&!error&&<p role="status">Loading recording inventory…</p>}{report&&<article><div className="customer-table"><table><thead><tr><th>PBX server</th><th>Tenant</th><th>Recordings</th><th>First archived</th><th>Latest archived</th><th>Total audio</th></tr></thead><tbody>{report.recordings.map(row=><tr key={String(row.server_id)+":"+row.domain_uuid}><td>{row.server_name}</td><td>{row.domain_uuid}</td><td>{row.recordings}</td><td>{date(row.first_recording)}</td><td>{date(row.latest_recording)}</td><td>{duration(row.total_seconds)}</td></tr>)}</tbody></table></div>{!report.recordings.length&&<p>No archived recordings have been collected yet.</p>}{report.next!==null&&<button onClick={()=>setAfter(report.next!)}>Next page</button>}</article>}</section>;
}
