import {useEffect, useState} from "react";

type Server = {id:number; name:string; enabled:boolean};
type Entry = {time:string; source:string|null; scope:string; action:string; rule:string};
type Report = {events:Entry[]; truncated:boolean};

export default function SecurityLogs({onExpired}:{onExpired:()=>void}) {
  const [servers,setServers] = useState<Server[]>([]);
  const [sid,select] = useState("");
  const [hours,range] = useState("0");
  const [report,show] = useState<Report|null>(null);
  const [message,status] = useState("Loading servers…");
  const [refresh,reload] = useState(0);
  const [ip,search] = useState("");
  const [action,filter] = useState("");
  const [external,toggle] = useState(false);
  const [page,turn] = useState(0);

  useEffect(()=>{
    const controller = new AbortController();
    const signal = controller.signal;
    async function load(){
      status(sid ? "Reading Event Guard…" : "Loading servers…");
      const url = sid ? "/api/security-logs/"+sid+"?hours="+hours : "/api/customers/servers";
      const response = await fetch(url,{signal,cache:"no-store"});
      if(signal.aborted) return;
      if(response.status===401 || response.status===403) return onExpired();
      if(!response.ok){
        let detail="";
        try{const body=await response.json();detail=typeof body.detail==="string"?body.detail:""}catch{}
        throw Error(detail||"Report unavailable. Check server access and Event Guard permissions.");
      }
      const data = await response.json();
      if(signal.aborted) return;
      if(sid){ show(data); status(""); }
      else {
        const list = data.filter((s:Server)=>s.enabled);
        setServers(list);
        status(list.length ? "Choose a server to view its events." : "No enabled PBX servers.");
      }
    }
    load().catch(error=>{if(!signal.aborted) status(error instanceof Error&&error.message?error.message:"Report unavailable. Check server access and Event Guard permissions.")});
    return ()=>controller.abort();
  },[sid,hours,refresh]);

  const events = (report?.events??[]).filter(e=>
    (!external || e.scope==="Public") && (!action || e.action===action) &&
    (!ip.trim() || e.source?.includes(ip.trim().toLowerCase())));
  const blocks = events.filter(e=>e.action==="Blocked");
  const counts = new Map<string,number>();
  for(const e of blocks) if(e.source) counts.set(e.source,(counts.get(e.source)||0)+1);
  const repeat = [...counts].filter(([,n])=>n>1).sort((a,b)=>b[1]-a[1]);
  function reset(){show(null); turn(0); search(""); filter(""); toggle(false)}
  return <section className="guard">
    <h1>Security Logs</h1>
    <p>Event Guard · Server-wide activity. A block can cover multiple attempts. Public addresses alone do not establish malicious intent.</p>
    <div className="guard-controls">
      <label>PBX server<select value={sid} onChange={e=>{reset(); select(e.target.value)}}>
        <option value="">Choose server</option>
        {servers.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}
      </select></label>
      <label>Time range<select value={hours} onChange={e=>{reset();range(e.target.value)}}>
        <option value="0">All history</option><option value="1">Last hour</option><option value="24">Last 24 hours</option><option value="168">Last 7 days</option>
      </select></label>
      <button onClick={()=>{show(null);turn(0);reload(refresh+1)}}>Refresh</button>
    </div>
    {message && <p role="status">{message}</p>}
    {report && <>
      {report.truncated && <p role="alert">Only the latest 2,000 events are included. Narrow the time range for more detail.</p>}
      <div className="guard-controls">
        <label>Source IP<input type="search" value={ip} onChange={e=>{search(e.target.value);turn(0)}}/></label>
        <label>Action<select value={action} onChange={e=>{filter(e.target.value);turn(0)}}>
          <option value="">All actions</option>{["Blocked","Unblocked","Unknown"].map(a=><option key={a}>{a}</option>)}
        </select></label>
        <label><input type="checkbox" checked={external} onChange={e=>{toggle(e.target.checked);turn(0)}}/> Public IPs only</label>
      </div>
      <div className="guard-stats">{[["Matching events",events.length],["Blocks",blocks.length],["Public IP blocks",blocks.filter(e=>e.scope==="Public").length],["Sources blocked twice or more",repeat.length]].map(([label,n])=>
        <article key={label}>{label}<strong>{n}</strong></article>)}</div>
      {!!repeat.length && <article><h2>Most frequently blocked sources</h2>
        {repeat.slice(0,5).map(([src,n])=><button key={src} onClick={()=>{search(src);turn(0)}}>{src} · {n} blocks</button>)}</article>}
      <article style={{overflowX:"auto"}}>
        <h2>Event history</h2>
        {!events.length ? <p>{report.events.length ? "No events match these filters." : "No events returned. Confirm Event Guard is running before assuming there was no activity."}</p> :
        <><table><thead><tr>{["Time (UTC)","Source IP","Scope","Rule","Action"].map(t=><th key={t}>{t}</th>)}</tr></thead>
        <tbody>{events.slice(page*25,page*25+25).map((e,i)=><tr key={i}>
          <td>{e.time.slice(0,19).replace("T"," ")}</td><td>{e.source??"Unknown"}</td><td>{e.scope}</td><td>{e.rule}</td><td><strong>{e.action}</strong></td>
        </tr>)}</tbody></table>
        <button disabled={!page} onClick={()=>turn(page-1)}>Previous</button> {page+1} / {Math.ceil(events.length/25)} <button disabled={(page+1)*25>=events.length} onClick={()=>turn(page+1)}>Next</button></>}
      </article>
    </>}
  </section>
}
