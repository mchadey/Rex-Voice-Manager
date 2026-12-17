import {useEffect,useState} from "react";
import {RefreshCw} from "lucide-react";
import type {Group} from "./RingGroups";

export type Tenant={server_id:number;server_name:string;domain_uuid:string;domain_name:string;domain_description:string|null;domain_enabled:boolean|null};
type Server={id:number;name:string;enabled:boolean};
const identity=(t:Tenant)=>t.server_id+":"+t.domain_uuid;
const title=(t:Tenant)=>[t.domain_description?.trim(),t.domain_name].filter(Boolean).join(" · ");

export function TenantRouting({onExpired,children}:{onExpired:()=>void;children:(t?:Tenant)=>React.ReactNode}){
  const [tenants,setTenants]=useState<Tenant[]>([]);
  const [choice,choose]=useState("");
  const [filter,filterBy]=useState("");
  const [warnings,warn]=useState<string[]>([]);
  const [loading,load]=useState(true);
  const [version,reload]=useState(0);
  const [audit,inspect]=useState(false);
  const [revision,refresh]=useState(0);
  useEffect(()=>{
    const controller=new AbortController(), signal=controller.signal;
    async function get(path:string){
      const r=await fetch("/api/customers/servers"+path,{signal,cache:"no-store"});
      if(r.status===401&&!signal.aborted){controller.abort();onExpired()}
      if(!r.ok)throw Error();
      return r.json();
    }
    async function list(){
      try{
        const servers:Server[]=await get("");
        const enabled=servers.filter(s=>s.enabled);
        const found:Tenant[]=[];
        const messages:string[]=[];
        for(let i=0;i<enabled.length&&!signal.aborted;i+=4){
          await Promise.all(enabled.slice(i,i+4).map(async s=>{
            try{
              const body=await get("/"+s.id);
              if(!Array.isArray(body.customers)||body.customers.some((t:Tenant)=>t.server_id!==s.id||!t.domain_uuid))throw Error();
              found.push(...body.customers);
              if(body.truncated)messages.push(s.name+" · Only the first 5,000 tenants are available.");
            }catch{messages.push(s.name+" · Could not load tenants.")}
          }));
        }
        if(signal.aborted)return;
        if(!enabled.length)messages.push("No enabled PBX servers.");
        else if(!found.length&&!messages.length)messages.push("No tenants returned. Choose All tenants to check unassigned numbers.");
        setTenants(found.sort((a,b)=>title(a).localeCompare(title(b))));
        warn(messages);
      }catch{if(!signal.aborted)warn(["Unable to load PBX servers. Retry the tenant list."])}
      finally{if(!signal.aborted)load(false)}
    }
    void list();
    return ()=>controller.abort();
  },[version]);
  const selected=tenants.find(t=>identity(t)===choice);
  const matches=tenants.filter(t=>(title(t)+" "+t.server_name).toLowerCase().includes(filter.trim().toLowerCase()));
  function change(id:string){choose(id);inspect(false)}
  function update(){
    if(choice){refresh(revision+1);return}
    load(true);warn([]);setTenants([]);reload(version+1);
  }
  return <section className="customer-page tenant-routing">
    <div className="pbx-heading"><div><h1>Inbound Destinations</h1>
      <p>Choose a tenant to review its numbers and routing.</p></div>
      <button disabled={loading} onClick={update}><RefreshCw size={17}/> Refresh</button></div>
    <article>
      <div className="customer-filters">
        <label>Find tenant<input value={filter} disabled={loading} placeholder="Name, domain or PBX" onChange={e=>{filterBy(e.target.value);change("")}}/></label>
        <label>Tenant<select disabled={loading} value={choice} onChange={e=>change(e.target.value)}>
          <option value="">{loading?"Loading tenants…":"Choose tenant"}</option>
          {matches.map(t=><option key={identity(t)} value={identity(t)}>{title(t)} · {t.server_name}{t.domain_enabled===false?" (disabled)":""}</option>)}
          <option value="all">All tenants (including unassigned)</option>
        </select></label>
      </div>
      {!!filter&&!matches.length&&!loading&&<p role="status">No tenants match your search.</p>}
      {warnings.map((m,i)=><p role="alert" key={i}>{m}</p>)}
      {selected&&<div className="customer-tabs">
        <button aria-pressed={!audit} onClick={()=>inspect(false)}>Inbound numbers</button>
        <button aria-pressed={audit} onClick={()=>inspect(true)}>Routing audit</button>
      </div>}
    </article>
    {(selected||choice==="all")&&<div key={choice+":"+revision}>
      {selected&&audit?<RoutingAudit tenant={selected} onExpired={onExpired}/>:children(selected)}
    </div>}
  </section>
}

type Route={kind:string;target:string|null};
type Menu={ivr_menu_name:string;ivr_menu_uuid:string;ivr_menu_enabled:boolean|null;exit_route:Route;options:{ivr_menu_option_enabled:boolean|null;ivr_menu_option_digits:string;route:Route}[]};
type NumberRow={server_id:number;domain_uuid:string;number:string|null;duplicate:boolean;dialplan_status:string};
type Finding={area:string;item:string;reason:string;focus:string};
type Report={counts:[string,number][];issues:Finding[];warnings:string[]};

export function RoutingAudit({tenant,onExpired,onNavigate}:{tenant:Tenant;onExpired:()=>void;onNavigate?:(area:string,focus:string)=>void}){
  const [report,set]=useState<Report|null>(null);
  const [page,turn]=useState(0);
  const [revision,retry]=useState(0);
  const {server_id:sid,domain_uuid:domain}=tenant;
  useEffect(()=>{
    const c=new AbortController(),signal=c.signal;
    const result:Report={counts:[],issues:[],warnings:[]};
    const add=(area:string,item:string,reason:string,focus:string)=>result.issues.push({area,item,reason,focus});
    const id=encodeURIComponent(domain);
    async function read(name:string,path:string,key:string,review:(items:any[])=>void){
      try{
        const response=await fetch("/api/"+path,{signal,cache:"no-store"});
        if(response.status===401&&!signal.aborted){c.abort();onExpired()}
        if(!response.ok)throw Error();
        const data=await response.json(),items=data[key];
        if(!Array.isArray(items))throw Error();
        review(items);
        result.counts.push([name,items.length]);
        if(data.truncated)result.warnings.push(name+" · Results are truncated.");
      }catch{result.warnings.push(name+" · Data unavailable.")}
    }
    const numbers=read("Inbound numbers","inbound-destinations/servers/"+sid+"?domain="+id,"destinations",(rows:NumberRow[])=>{
      if(rows.some(r=>r.server_id!==sid||r.domain_uuid!==domain))throw Error();
      for(const r of rows){
        const label=r.number?.trim()||"Unnumbered destination";
        if(!r.number?.trim())add("Inbound",label,"Missing number",label);
        if(r.duplicate)add("Inbound",label,"Duplicate number in this tenant",label);
        if(r.dialplan_status!=="linked")add("Inbound",label,r.dialplan_status==="cross_domain"?"Dialplan belongs to a different tenant":"Dialplan link unknown",label);
      }
    });
    const groups=read("Ring groups","ring-groups/servers/"+sid+"/"+id,"groups",(rows:Group[])=>{
      for(const r of rows)if(r.ring_group_enabled===true&&r.member_count===0)
        add("Ring group",r.ring_group_name||r.ring_group_extension,"Enabled group has no members. Check forwarding and timeout routing.",r.ring_group_name||r.ring_group_extension);
    });
    const menus=read("IVR menus","ivrs/servers/"+sid+"/"+id,"menus",(rows:Menu[])=>{
      const map=new Map(rows.map(m=>[m.ivr_menu_uuid,m]));
      for(const m of rows){
        if(m.ivr_menu_enabled===false)continue;
        const digits=new Set<string>();
        function inspect(route:Route,key:string){
          const dest=route.target?map.get(route.target):undefined;
          if(route.kind==="ivr"&&(!dest||dest.ivr_menu_enabled===false))add("IVR",m.ivr_menu_name+" · "+key,dest?"Nested menu disabled":"Nested menu missing",m.ivr_menu_name);
          if(["unresolved","ambiguous","cross-domain"].includes(route.kind))add("IVR",m.ivr_menu_name+" · "+key,"Review "+route.kind+" route",m.ivr_menu_name);
        }
        for(const o of m.options){
          if(o.ivr_menu_option_enabled===false)continue;
          const digit=o.ivr_menu_option_digits;
          if(digit&&digits.has(digit))add("IVR",m.ivr_menu_name,"Repeated key "+digit,m.ivr_menu_name);
          digits.add(digit);
          inspect(o.route,"Key "+digit);
        }
        inspect(m.exit_route,"Exit");
      }
    });
    void Promise.all([numbers,groups,menus]).then(()=>{
      if(!signal.aborted){result.counts.sort();result.issues.sort((a,b)=>a.area.localeCompare(b.area));set(result)}
    });
    return ()=>c.abort();
  },[sid,domain,revision]);
  if(!report)return <p role="status">Checking tenant routing…</p>;
  const {counts,issues,warnings}=report;
  return <section>
    <div className="cards">{counts.map(([key,total])=><article key={key}><h2>{key}</h2><strong>{total}</strong></article>)}
      <article><h2>Findings</h2><strong>{counts.length?issues.length:"—"}</strong></article></div>
    <article><div className="pbx-heading"><h2>Routing audit · {tenant.domain_name}</h2>
      <button onClick={()=>{set(null);turn(0);retry(revision+1)}}>Run again</button></div>
      <p>Read-only checks of configured routes. Call outcomes require call records.</p>
      {warnings.map(m=><p role="alert" key={m}>{m}</p>)}
      {issues.length?<div className="customer-table"><table><thead><tr><th>Area</th><th>Item</th><th>Review</th>{onNavigate&&<th>Open</th>}</tr></thead>
        <tbody>{issues.slice(page*50,page*50+50).map((f,i)=><tr key={i}><td>{f.area}</td><td>{f.item}</td><td>{f.reason}</td>{onNavigate&&<td><button onClick={()=>onNavigate(f.area,f.focus)}>Open {f.area==="Inbound"?"Inbound Destinations":f.area==="Ring group"?"Ring Groups":"IVRs"}</button></td>}</tr>)}</tbody>
      </table></div>:<p>{warnings.length?"Incomplete audit. Retry unavailable checks.":"No issues found in the checks performed."}</p>}
      {issues.length>50&&<div className="pbx-actions"><button disabled={!page} onClick={()=>turn(page-1)}>Previous</button>
        <span>Page {page+1}</span><button disabled={(page+1)*50>=issues.length} onClick={()=>turn(page+1)}>Next</button></div>}
    </article>
  </section>
}
