import {TenantRouting} from "./TenantRouting";
import {useEffect,useState} from "react";
import {RefreshCw} from "lucide-react";

type Server={id:number;name:string;enabled:boolean};
type Destination={
  destination_uuid:string;server_id:number;server_name:string;
  domain_uuid:string|null;domain_name:string|null;number:string|null;
  enabled:boolean|null;duplicate:boolean;dialplan_status:"linked"|"cross_domain"|"unknown"
};
type Scope={server_id:number;domain_uuid:string};
type Result={server:string;rows:Destination[];error?:string;truncated?:boolean};
const labels={linked:"Linked",cross_domain:"Cross-domain",unknown:"Unknown"};
const size=50;
function review(row:Destination){
  return row.duplicate || !row.number?.trim() || !row.domain_uuid || row.dialplan_status!=="linked";
}
function message(status:number,missing:boolean){
  if(status===404)return missing?"The running RVM API does not provide Inbound Destinations. The API needs an update.":"This server is no longer registered. Refresh the list.";
  if(status===401)return "Your session expired. Sign in again.";
  if(status===403)return "Access denied. Check the administrator role and approved PBX address.";
  if(status===409)return "This PBX is disabled or changed during the request. Refresh to retry.";
  if(status===503)return "PBX read failed. Check connectivity, TLS and reader permissions for destinations and dialplans.";
  if(status===422)return "The server or customer identifier is invalid.";
  return "Destination request failed (HTTP "+status+").";
}
export default function InboundDestinations({onExpired,scope,initialSearch=""}:{onExpired:()=>void;scope?:Scope;initialSearch?:string}){
  if(scope)return <Inventory key={scope.server_id+":"+scope.domain_uuid} scope={scope} onExpired={onExpired} initialSearch={initialSearch} embedded/>;
  return <TenantRouting onExpired={onExpired}>{tenant=><Inventory scope={tenant} onExpired={onExpired}/>}</TenantRouting>;
}
function Inventory({scope,onExpired,embedded=false,initialSearch=""}:{scope?:Scope;onExpired:()=>void;embedded?:boolean;initialSearch?:string}){
  const [version,reload]=useState(0);
  const [results,show]=useState<Result[]>([]);
  const [notice,setNotice]=useState("");
  const [busy,loading]=useState(true);
  const [search,find]=useState(initialSearch);
  const [filter,select]=useState("all");
  const [page,turn]=useState(0);
  const sid=scope?.server_id,domain=scope?.domain_uuid;
  useEffect(()=>{
    const controller=new AbortController(),signal=controller.signal;
    async function read(url:string){
      const r=await fetch(url,{signal,cache:"no-store"});
      if(!r.ok){
        if(r.status===401&&!signal.aborted){controller.abort();onExpired()}
        const body=await r.json().catch(()=>null);
        throw new Error(message(r.status,body?.detail==="Not Found"));
      }
      return r.json();
    }
    async function load(){
      show([]);loading(true);setNotice("");turn(0);
      try{
        if(scope&&(!sid||!domain))throw Error();
        const servers:Server[]=await read("/api/customers/servers");
        const active=servers.filter(s=>s.enabled&&(sid===undefined||sid===s.id));
        if(signal.aborted)return;
        if(!active.length)setNotice(sid===undefined?"No enabled PBX servers. Check PBX Servers.":"The customer’s PBX is unavailable or disabled.");
        const combined:Result[]=[];
        for(let i=0;i<active.length;i+=4){
          const batch=await Promise.all(active.slice(i,i+4).map(async server=>{
            try{
              const data=await read("/api/inbound-destinations/servers/"+server.id+(domain?"?domain="+encodeURIComponent(domain):""));
              if(!Array.isArray(data.destinations)||data.destinations.some((r:Destination)=>
                !r||r.server_id!==server.id||(domain&&r.domain_uuid!==domain)||typeof r.destination_uuid!=="string"||
                (r.number!=null&&typeof r.number!=="string")))throw Error("Unexpected destination data. Refresh or check the API version.");
              return {server:server.name,rows:data.destinations,truncated:!!data.truncated};
            }catch(e){
              return {server:server.name,rows:[],error:e instanceof Error&&e.constructor===Error?e.message:"PBX request unavailable. Refresh to retry."};
            }
          }));
          if(signal.aborted)return;
          combined.push(...batch);
        }
        show(combined);
      }catch{
        if(!signal.aborted)setNotice("Unable to load registered servers. Check the RVM API and refresh.");
      }finally{if(!signal.aborted)loading(false)}
    }
    void load();
    return ()=>controller.abort();
  },[sid,domain,version]);

  const rows=results.flatMap(r=>r.rows);
  const successful=results.filter(r=>!r.error);
  const query=search.trim().toLowerCase();
  const visible=rows.filter(r=>(filter==="all"||(filter==="review"?review(r):filter==="duplicate"?r.duplicate:r.dialplan_status===filter))&&
    [r.number,r.domain_name,r.server_name].join(" ").toLowerCase().includes(query));
  const pages=Math.ceil(visible.length/size),current=Math.min(page,Math.max(0,pages-1));
  const Panel=embedded?"div":"article",Heading=scope?"h2":"h1";
  return <section className="customer-page">
    {embedded&&<div className="pbx-heading"><div><Heading>Inbound Destinations</Heading>
      <p>Read-only inbound numbers and dialplan links{scope?" for this customer":""}.</p></div>
      <button disabled={busy} onClick={()=>reload(version+1)}><RefreshCw size={17}/> Refresh</button></div>}
    {busy?<p role="status">Loading inbound destinations…</p>:<>
      {notice&&<Panel><p role="alert">{notice}</p></Panel>}
      {results.some(r=>r.error||r.truncated)&&<Panel>
        <h2>{successful.length?"Partial results":"Destinations unavailable"}</h2>
        {results.map((r,i)=>r.error||r.truncated?<p role="alert" key={i}>{r.server} · {r.error??"Showing the first 5,000 destinations."}</p>:null)}
      </Panel>}
      {successful.length>0&&<>
        <div className="cards">{[["Loaded numbers",rows.length],["Enabled",rows.filter(r=>r.enabled===true).length],
          ["Linked dialplans",rows.filter(r=>r.dialplan_status==="linked").length],["Needs review",rows.filter(review).length]].map(([name,n])=>
          <article key={name}><h2>{name}</h2><strong>{n}</strong></article>)}</div>
        <Panel>
          <div className="customer-filters">
            <label>Search<input type="search" placeholder="Number, domain or server" value={search} onChange={e=>{find(e.target.value);turn(0)}}/></label>
            <label>Dialplan or issue<select value={filter} onChange={e=>{select(e.target.value);turn(0)}}>
              <option value="all">All destinations</option><option value="review">Needs review</option>
              <option value="duplicate">Duplicate number</option>
              {Object.entries(labels).map(([key,name])=><option value={key} key={key}>{name}</option>)}
            </select></label>
          </div>
          {visible.length?<div className="customer-table"><table><thead><tr><th>Number</th><th>Domain</th><th>PBX server</th><th>Configuration</th><th>Inbound dialplan</th></tr></thead>
            <tbody>{visible.slice(current*size,(current+1)*size).map(r=><tr key={r.server_id+":"+r.destination_uuid}>
              <td><strong>{r.number?.trim()||"Not set"}</strong>{r.duplicate&&<small>Duplicate in domain</small>}</td>
              <td>{r.domain_name||(r.domain_uuid?"Unknown domain":"Unassigned")}</td><td>{r.server_name}</td>
              <td>{r.enabled==null?"Unknown":r.enabled?"Enabled":"Disabled"}</td><td>{labels[r.dialplan_status]??"Unknown"}</td>
            </tr>)}</tbody></table></div>:rows.length?<><p>No destinations match these filters.</p>
              <button onClick={()=>{find("");select("all");turn(0)}}>Clear filters</button></>:
            <p role="status">{domain?"No inbound numbers returned for this customer.":"No inbound numbers returned by the responding PBX servers."}</p>}
          <p>{visible.length} matching · {successful.length} of {results.length} PBX servers responded successfully</p>
          {pages>1&&<div className="pbx-actions"><button disabled={!current} onClick={()=>turn(current-1)}>Previous</button>
            <span>Page {current+1} of {pages}</span><button disabled={current+1>=pages} onClick={()=>turn(current+1)}>Next</button></div>}
        </Panel>
      </>}
    </>}
  </section>
}
