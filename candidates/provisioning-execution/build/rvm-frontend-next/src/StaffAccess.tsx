import AccessReview from "./AccessReview";
import {useEffect,useState} from "react";

type Staff={id:number;username:string;role:string;active:boolean;mfa_enabled:boolean;assignments:number};
type Page={users:Staff[];next:number|null};

export default function StaffAccess({onExpired}:{onExpired:()=>void}){
  const [target,review]=useState<number|"history"|null>(null);
  const [pages,setPages]=useState([0]);
  const [data,setData]=useState<Page|null>(null);
  const [error,setError]=useState("");
  const [filter,setFilter]=useState("");
  const [status,setStatus]=useState("all");
  useEffect(()=>{
    const controller=new AbortController();
    const signal=controller.signal;
    async function load(){
      setError("");setData(null);
      try{
        const r=await fetch("/api/users?after="+pages[pages.length-1],{signal,cache:"no-store"});
        if(signal.aborted)return;
        if(r.status===401){onExpired();return}
        if(!r.ok){setError(r.status===403?"An administrator account with MFA is required.":"Account list unavailable.");return}
        const body=await r.json();
        if(!signal.aborted)setData(body);
      }catch{if(!signal.aborted)setError("Unable to load accounts. Try Refresh.")}
    }
    void load();
    return ()=>controller.abort();
  },[pages]);
  if(target!==null)return <AccessReview target={target} back={()=>{review(null);setPages([...pages])}} onExpired={onExpired}/>;
  const rows=data?.users??[];
  const visible=rows.filter(u=>u.username.toLowerCase().includes(filter.toLowerCase().trim())&&
    (status==="all"||(status==="disabled"?!u.active:u.active&&!u.mfa_enabled)));
  return <section className="customer-page">
    <div className="pbx-heading"><div><h1>Users</h1><p>Review staff access and authenticator enrollment.</p></div>
      <button onClick={()=>review("history")}>Review history</button><button onClick={()=>setPages([0])}>Refresh</button></div>
    {error?<p role="alert">{error}</p>:!data?<p role="status">Loading accounts…</p>:<>
      <div className="cards">{[["Accounts on page",rows.length],["Active without MFA",rows.filter(u=>u.active&&!u.mfa_enabled).length],
        ["Disabled on page",rows.filter(u=>!u.active).length]].map(([k,v])=><article key={k}><h2>{k}</h2><strong>{v}</strong></article>)}</div>
      <article><div className="customer-filters">
        <label>Search this page<input type="search" value={filter} onChange={e=>setFilter(e.target.value)}/></label>
        <label>Account status<select value={status} onChange={e=>setStatus(e.target.value)}>
          <option value="all">All accounts</option><option value="missing">Active without MFA</option><option value="disabled">Disabled</option>
        </select></label></div>
        <div className="customer-table"><table><thead><tr><th>Username</th><th>Role</th><th>Status</th><th>MFA</th><th>Directory assignments</th></tr></thead>
          <tbody>{visible.map(u=><tr key={u.id}><td>{u.username}</td><td>{u.role}</td><td>{u.active?"Active":"Disabled"}</td>
            <td>{u.mfa_enabled?"Enrolled":"Not enrolled"}</td><td><button aria-label={"Assignments for "+u.username} onClick={()=>review(u.id)}>View ({u.assignments})</button></td></tr>)}</tbody></table></div>
        {!visible.length&&<p>No matching accounts on this page.</p>}
        <p>Assignments are configured grants. Access also requires an active operator account, MFA and an enabled PBX.</p>
        <div className="pbx-actions"><button disabled={pages.length===1} onClick={()=>setPages(pages.slice(0,-1))}>Previous</button>
          <span>Page {pages.length}</span><button disabled={data.next===null} onClick={()=>{if(data.next!==null)setPages([...pages,data.next])}}>Next</button></div>
      </article>
    </>}
  </section>
}
