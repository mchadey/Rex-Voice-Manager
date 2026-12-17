import {useEffect,useState} from "react";

type Assignment={server:string;enabled:boolean;domain_uuid:string};
type Event={id:number;created_at:string;username:string;action:string;account_id:string|null};
type ResponseData={username:string;account_blocks:string[];grants:Assignment[];more:boolean}|
  {events:Event[];next:number|null};

export default function AccessReview({target,back,onExpired}:{
  target:number|"history";back:()=>void;onExpired:()=>void
}){
  const [stack,setStack]=useState([0]);
  const [data,show]=useState<ResponseData|null>(null);
  const [error,fail]=useState(false);
  const cursor=stack[stack.length-1];
  useEffect(()=>{
    const c=new AbortController();
    async function load(){
      const path=target==="history"?"reviews"+(cursor?"?before="+cursor:""):target+"/assignments?offset="+cursor;
      try{
        const r=await fetch("/api/users/"+path,{signal:c.signal,cache:"no-store"});
        if(c.signal.aborted)return;
        if(r.status===401){onExpired();return}
        if(!r.ok)throw Error();
        const body=await r.json();
        if(!c.signal.aborted)show(body);
      }catch{if(!c.signal.aborted)fail(true)}
    }
    void load();
    return ()=>c.abort();
  },[target,stack]);
  const next=data&&("events" in data?data.next:data.more?cursor+50:null);
  function go(pages:number[]){show(null);fail(false);setStack(pages)}
  return <section className="customer-page">
    <div className="pbx-heading"><h1>{target==="history"?"Access review history":"Directory assignments"}</h1>
    <button className="customer-back" onClick={back}>Back to users</button></div>
    <article>
      {error?<p role="alert">Review unavailable. Return to Users and refresh access.</p>:!data?<p role="status">Loading…</p>:
        "events" in data?<>
          <p>Staff list, assignment and history views, newest first. Times are shown in your local time zone.</p>
          <div className="customer-table"><table><thead><tr><th>Time</th><th>Reviewer</th><th>Viewed</th><th>Account ID</th></tr></thead>
          <tbody>{data.events.map(e=><tr key={e.id}><td>{new Date(e.created_at).toLocaleString()}</td><td>{e.username}</td><td>{e.action}</td><td>{e.account_id??"—"}</td></tr>)}</tbody></table></div>
          {!data.events.length&&<p>No access reviews recorded.</p>}
        </>:<>
          <h2>{data.username}</h2>
          <p>{data.account_blocks.length?data.account_blocks.join(" · "):"Account requirements met. PBX connectivity has not been checked."}</p>
          {!data.grants.length?<p>No directory assignments.</p>:<div className="customer-table"><table>
          <thead><tr><th>PBX</th><th>Domain ID</th><th>Directory access</th></tr></thead>
          <tbody>{data.grants.map(g=><tr key={g.server+g.domain_uuid}><td>{g.server}</td><td>{g.domain_uuid}</td>
            <td>{!g.enabled?"PBX disabled":data.account_blocks.length?"Account blocked":"Eligible"}</td></tr>)}</tbody></table></div>}
        </>}
      <div className="pbx-actions"><button onClick={()=>go([0])}>Refresh</button>
        <button disabled={stack.length===1} onClick={()=>go(stack.slice(0,-1))}>Previous</button>
        <span>Page {stack.length}</span><button disabled={!next} onClick={()=>next&&go([...stack,next])}>Next</button></div>
    </article>
  </section>
}
