import RouteDetails from "./RouteDetails";
import React,{useEffect,useState,useRef} from "react";
import {RefreshCw,ArrowLeft} from "lucide-react";
type Route={kind:string;label:string;target:string|null};
type Option={ivr_menu_option_uuid:string;ivr_menu_option_digits:string;ivr_menu_option_action:string;ivr_menu_option_order:number|null;ivr_menu_option_description:string|null;ivr_menu_option_enabled:boolean|null;route:Route};
type Menu={ivr_menu_uuid:string;ivr_menu_name:string;ivr_menu_extension:string;ivr_menu_enabled:boolean|null;ivr_menu_description:string|null;options:Option[];exit_route:Route;return_path:boolean;[key:string]:unknown};
const status=(v:unknown)=>v===true?"Enabled":v===false?"Disabled":"Unknown";
const val=(v:unknown)=>v==null||v===""?"Not set":String(v);
export default function IVRs({server,domain,onExpired,standalone=false,initialSearch=""}:{standalone?:boolean;server:number;domain:string;onExpired:()=>void;initialSearch?:string}){
 const [rows,setRows]=useState<Menu[]>([]),[selected,setSelected]=useState(""),[busy,setBusy]=useState(true),[error,setError]=useState(""),[search,setSearch]=useState(initialSearch),[filter,setFilter]=useState("all");
 const [reviewOnly,review]=useState(false);
 const gen=useRef(0);
 async function refresh(){const g=++gen.current;setBusy(true);setError("");setRows([]);setSelected("");try{const r=await fetch("/api/ivrs/servers/"+server+"/"+encodeURIComponent(domain));if(r.status===401){onExpired();throw Error("Session expired")}if(!r.ok)throw Error("IVR discovery unavailable; check reader permissions and connection.");const d=await r.json();if(g===gen.current)setRows(d.menus)}catch(e){if(g===gen.current)setError(String(e))}finally{if(g===gen.current)setBusy(false)}}
 useEffect(()=>{void refresh();return()=>{gen.current++}},[server,domain]);
 const m=rows.find(x=>x.ivr_menu_uuid===selected);
 const fields=[["Description","description"],["Context","context"],["Long greeting reference","greet_long"],["Short greeting reference","greet_short"],["Invalid sound","invalid_sound"],["Exit sound","exit_sound"],["Timeout (ms)","timeout"],["Inter-digit timeout (ms)","inter_digit_timeout"],["Maximum failures","max_failures"],["Maximum timeouts","max_timeouts"],["Digit length","digit_len"],["Direct dialing","direct_dial"],["Ringback","ringback"],["Caller ID prefix","cid_prefix"],["Language","language"],["Dialect","dialect"],["Voice","voice"],["Parent IVR UUID","parent_uuid"]];
 const ids=new Set(rows.map(x=>x.ivr_menu_uuid));
 function concern(r:Route){
   if(r.kind==="ivr" && (!r.target || !ids.has(r.target)))return "Menu unavailable";
   if(r.kind==="ambiguous")return "Multiple matches";
   if(r.kind==="unresolved")return "Unresolved";
   if(r.kind==="cross-domain")return "Outside this customer";
   return "";
 }
 function branches(menu:Menu){
   return [...menu.options.map(o=>({id:o.ivr_menu_option_uuid,key:"Press "+val(o.ivr_menu_option_digits),
     enabled:o.ivr_menu_option_enabled,route:o.route})),
     {id:"exit",key:"On exit",enabled:true,route:menu.exit_route}];
 }
 const counts=rows.map(x=>({menu:x,count:branches(x).filter(b=>b.enabled!==false&&concern(b.route)).length}));
 const visible=counts.filter(({menu:x,count})=>(!reviewOnly||count>0)
   &&(filter==="all"||status(x.ivr_menu_enabled)===filter)
   &&[x.ivr_menu_name,x.ivr_menu_extension,x.ivr_menu_description].join(" ").toLowerCase().includes(search.toLowerCase()));
 function route(r:Route,enabled=true){
   const issue=concern(r);
   if(enabled&&r.target&&(r.kind==="ring_group"||r.kind==="extension"))return <RouteDetails key={[server,domain,selected,r.kind,r.target].join(":")} server={server} domain={domain} target={r.target} kind={r.kind} label={r.label} onExpired={onExpired}/>;
   return <>{r.kind==="ivr"&&enabled&&r.target&&!issue
     ?<button onClick={()=>setSelected(r.target!)}>{r.label}</button>:<strong>{r.label}</strong>}
     <small className={issue&&enabled?"route-review":""}>{issue&&enabled?issue:r.kind.replaceAll("_"," ")}</small></>;
 }
 function flow(menu:Menu){
   return <section className="flow-tree" aria-label="Call flow diagram">
     <div className="flow-root">{menu.ivr_menu_name} · {menu.ivr_menu_extension}</div>
     <ul>{branches(menu).map(b=><li key={b.id}>
       <span>{b.key}{b.enabled!==true&&<small>{status(b.enabled)}</small>}</span>
       <span aria-hidden="true">→</span><div>{route(b.route,b.enabled!==false)}</div>
     </li>)}</ul>
   </section>
 }
 const stats=[
   ["IVR menus",rows.length],
   ["Menu options",rows.reduce((n,x)=>n+x.options.length,0)],
   ["Nested IVR links",rows.reduce((n,x)=>n+x.options.filter(o=>o.route.kind==="ivr").length,0)],
   ["Routes to review",counts.reduce((n,x)=>n+x.count,0)]
 ];
 const Panel=standalone?"article":"div";
 return <section className="ivr-view">
   {standalone&&!m&&<div className="cards">{stats.map(([k,v])=>
     <article key={k}><h2>{k}</h2><strong>{busy||error?"—":v}</strong></article>)}</div>}
   <Panel className="ivr-panel">
     <div className="pbx-heading">
       {m?<button className="customer-back" onClick={()=>setSelected("")}><ArrowLeft size={16}/> All IVRs</button>:<h2>IVRs</h2>}
       <button disabled={busy} onClick={()=>void refresh()}><RefreshCw size={16}/> Refresh</button>
     </div>
     {busy?<p role="status">Loading IVRs…</p>:error?<p role="alert">{error}</p>:m?<>
       <label className="menu-picker">Choose IVR<select value={selected} onChange={e=>setSelected(e.target.value)}>
         {rows.map(x=><option key={x.ivr_menu_uuid} value={x.ivr_menu_uuid}>{x.ivr_menu_extension} · {x.ivr_menu_name}</option>)}
       </select></label>
       <p>{status(m.ivr_menu_enabled)}{m.return_path?" · Configured return path detected. This may be intentional.":""}</p>
       {flow(m)}
       <details><summary>Menu configuration</summary>
         <dl className="customer-details">{fields.map(([label,key])=><div key={key}><dt>{label}</dt>
           <dd>{key==="direct_dial"?status(m["ivr_menu_"+key]):val(m["ivr_menu_"+key])}</dd></div>)}</dl>
       </details>
       <h3>Menu options</h3>
       <div className="customer-table"><table><thead><tr><th>Key</th><th>Destination</th><th>Action</th><th>Order</th><th>Status</th></tr></thead>
         <tbody>{m.options.map(o=><tr key={o.ivr_menu_option_uuid}>
           <td>{val(o.ivr_menu_option_digits)}<small>{o.ivr_menu_option_description}</small></td>
           <td>{route(o.route,o.ivr_menu_option_enabled!==false)}</td><td>{val(o.ivr_menu_option_action)}</td>
           <td>{val(o.ivr_menu_option_order)}</td><td>{status(o.ivr_menu_option_enabled)}</td></tr>)}</tbody></table></div>
       {!m.options.length&&<p>No configured options.</p>}
       <h3>Shared exit routing</h3><p>{val(m.ivr_menu_exit_app)}</p><div>{route(m.exit_route)}</div>
       <p>Greeting references are configuration only. Audio availability is not verified.</p>
     </>:<>
       {!standalone&&<div className="cards">{stats.map(([k,v])=><article key={k}><h2>{k}</h2><strong>{v}</strong></article>)}</div>}
       <div className="customer-filters">
         <label>Search<input value={search} onChange={e=>setSearch(e.target.value)}/></label>
         <label>Status<select value={filter} onChange={e=>setFilter(e.target.value)}>
           {["all","Enabled","Disabled","Unknown"].map(x=><option key={x} value={x}>{x==="all"?"All statuses":x}</option>)}
         </select></label>
         <label>Route review<select value={reviewOnly?"review":"all"} onChange={e=>review(e.target.value==="review")}>
           <option value="all">All menus</option><option value="review">Needs review</option>
         </select></label>
       </div>
       <div className="customer-table"><table><thead><tr><th>Menu</th><th>Options</th><th>Status</th><th>Routes to review</th><th>Details</th></tr></thead>
         <tbody>{visible.map(({menu:x,count})=><tr key={x.ivr_menu_uuid}><td>{x.ivr_menu_name}<small>{x.ivr_menu_extension}</small></td>
           <td>{x.options.length}</td><td>{status(x.ivr_menu_enabled)}</td><td>{count}</td>
           <td><button onClick={()=>setSelected(x.ivr_menu_uuid)}>View</button></td></tr>)}</tbody></table></div>
       {!visible.length&&<p>No matching IVRs.</p>}
       {counts.some(x=>x.count>0)&&<p>Review includes unresolved, ambiguous, missing or non-local destinations, including exit routes. Disabled options are excluded.</p>}
     </>}
   </Panel>
 </section>
}
