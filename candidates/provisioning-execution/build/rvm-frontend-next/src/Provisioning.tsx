import {useEffect,useState,type FormEvent} from "react";
import "./provisioning.css";
type Row={id:number;server_id:number;domain_uuid:string|null;requested_by:string;action:string;reason:string;payload:Record<string,unknown>;status:string;execution_state?:string|null;decided_by?:string|null};
type Server={id:number;name:string;enabled:boolean;connector_enabled?:boolean;connector_tenants?:string[]};
type Tenant={domain_uuid:string;domain_name:string};
type Spec={name:string;id_field:string;required:string[];fields:string[];operations:string[]};
const label=(s:string)=>s.replaceAll("_"," ");
const stateLabel=(s:string)=>({pending_activation:"Saved to PBX · activation pending",outcome_unknown:"Outcome uncertain · verify PBX before retrying",running:"Execution started · awaiting result"}[s]||label(s));
export default function Provisioning({onExpired}:{onExpired:()=>void}){
 const [rows,setRows]=useState<Row[]>([]),[servers,setServers]=useState<Server[]>([]),[specs,setSpecs]=useState<Spec[]>([]),[tenants,setTenants]=useState<Tenant[]>([]);
 const [server,setServer]=useState(""),[domain,setDomain]=useState(""),[kind,setKind]=useState("extension"),[operation,setOperation]=useState("create"),[values,setValues]=useState<Record<string,string>>({}),[reason,setReason]=useState("");
 const [busy,setBusy]=useState(false),[loading,setLoading]=useState(true),[tenantLoading,setTenantLoading]=useState(false),[message,setMessage]=useState(""),[reload,setReload]=useState(0);
 const [activationObjects,setActivationObjects]=useState<string[]>([]);
 const spec=specs.find(s=>s.name===kind), selected=servers.find(s=>String(s.id)===server), disabled=busy||loading;
 async function api(path:string,method="GET",body?:object,signal?:AbortSignal){
  const r=await fetch(path,{method,signal,cache:"no-store",headers:{"Content-Type":"application/json"},...(body?{body:JSON.stringify(body)}:{})});
  if(r.status===401){onExpired();throw Error("Session expired")}
  const d=await r.json();if(!r.ok)throw Error(typeof d.detail==="string"?d.detail:"Check the request fields and retry.");return d;
 }
 useEffect(()=>{const c=new AbortController();setLoading(true);
  Promise.all([api("/api/change-requests","GET",undefined,c.signal),api("/api/pbx/servers","GET",undefined,c.signal),api("/api/change-requests/capabilities","GET",undefined,c.signal)])
   .then(([r,s,k])=>{if(!c.signal.aborted){setRows(r.requests);setServers(s);setSpecs(k.objects);setActivationObjects(k.activation_available?k.activation_objects||[]:[])}})
   .catch(e=>{if(!c.signal.aborted)setMessage(e.message)}).finally(()=>{if(!c.signal.aborted)setLoading(false)});
  return()=>c.abort();
 },[reload]);
 useEffect(()=>{setDomain("");setTenants([]);if(!server)return;const c=new AbortController();setTenantLoading(true);
  api(`/api/customers/servers/${server}`,"GET",undefined,c.signal).then(d=>{if(!c.signal.aborted)setTenants(d.customers)})
   .catch(e=>{if(!c.signal.aborted)setMessage(e.message)}).finally(()=>{if(!c.signal.aborted)setTenantLoading(false)});return()=>c.abort();
 },[server]);
 async function submit(e:FormEvent){e.preventDefault();setBusy(true);setMessage("");try{
  const payload=Object.fromEntries(Object.entries(values).filter(([,v])=>v!=="").map(([k,v])=>[k,kind==="domain"&&k==="domain_enabled"?v==="true":v]));
  await api("/api/change-requests","POST",{server_id:Number(server),domain_uuid:kind==="domain"?null:domain,action:`${kind}.${operation}`,reason,payload});
  setValues({});setReason("");setMessage("Request saved for review. No PBX write has run.");setReload(n=>n+1);
 }catch(e){setMessage(e instanceof Error?e.message:"Request failed")}finally{setBusy(false)}}
 async function act(id:number,action:"approve"|"reject"|"execute"|"activate"){setBusy(true);setMessage("");try{
  const d=await api(`/api/change-requests/${id}/${action}`,"POST",action==="execute"?{}:{note:"Reviewed in RVM"});
  setMessage(action==="execute"||action==="activate"?stateLabel(d.state):`Request ${action==="approve"?"approved":"rejected"}.`);setReload(n=>n+1);
 }catch(e){setMessage(e instanceof Error?e.message:"Request failed")}finally{setBusy(false)}}
 const fields=spec?[...(operation==="update"?[spec.id_field]:[]),...spec.required,...spec.fields.filter(f=>!spec.required.includes(f))]:[];
 return <section className="customer-page provisioning-page"><div className="pbx-heading"><div><h1>PBX provisioning</h1><p>Submit changes for review, then execute an approved request.</p></div><button disabled={disabled} onClick={()=>setReload(n=>n+1)}>Reload requests</button></div>
  <p role="note">{activationObjects.length?"Runtime refresh is available for IVR options and ring-group members with existing native routes. Verify telephone operation after refresh. Other objects remain activation pending.":"Native PBX activation is not connected yet. A saved database change is shown as activation pending, not operational."}</p>
  {message&&<p role="status">{message}</p>}<article><h2>New request</h2><form className="provisioning-form" onSubmit={submit}>
   <label>PBX server<select required value={server} disabled={disabled} onChange={e=>setServer(e.target.value)}><option value="">Select a server</option>{servers.filter(s=>s.enabled).map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
   <label>Object<select value={kind} disabled={disabled} onChange={e=>{setKind(e.target.value);setOperation("create");setValues({})}}>{specs.map(s=><option key={s.name} value={s.name}>{label(s.name)}</option>)}</select></label>
   {kind!=="domain"&&<label>Customer<select required value={domain} disabled={disabled||tenantLoading||!server} onChange={e=>setDomain(e.target.value)}><option value="">{tenantLoading?"Loading customers…":"Select a customer"}</option>{tenants.filter(t=>!selected?.connector_enabled||selected.connector_tenants?.some(n=>n.toLowerCase()===t.domain_name.toLowerCase())).map(t=><option key={t.domain_uuid} value={t.domain_uuid}>{t.domain_name}</option>)}</select></label>}
   <label>Operation<select value={operation} disabled={disabled} onChange={e=>{setOperation(e.target.value);setValues({})}}>{spec?.operations.map(o=><option key={o} value={o}>{label(o)}</option>)}</select></label>
   {fields.map(f=><label key={f}>{label(f)}{(operation==="create"&&spec?.required.includes(f)||f===spec?.id_field)?" *":""}
    {f.endsWith("enabled")||f==="enabled"?<select value={values[f]||""} disabled={disabled} onChange={e=>setValues({...values,[f]:e.target.value})}><option value="">Leave unchanged / use default</option><option value="true">Enabled</option><option value="false">Disabled</option></select>:
    <input value={values[f]||""} disabled={disabled} maxLength={500} required={operation==="create"&&spec?.required.includes(f)||f===spec?.id_field} onChange={e=>setValues({...values,[f]:e.target.value})}/>}</label>)}
   <label className="provisioning-wide">Reason<textarea required minLength={8} maxLength={500} value={reason} disabled={disabled} onChange={e=>setReason(e.target.value)}/></label>
   <button disabled={disabled||!spec||!server||kind!=="domain"&&!domain}>Submit for review</button></form></article>
  <h2>Review and execution</h2>{loading&&<p>Loading requests…</p>}{!loading&&!rows.length&&<p>No requests yet.</p>}
  <div className="provisioning-requests">{rows.map(r=><article key={r.id}><h3>#{r.id} · {label(r.action)}</h3><p>{servers.find(s=>s.id===r.server_id)?.name||`Server ${r.server_id}`} · {r.domain_uuid||"New domain"}</p><p><strong>{stateLabel(r.execution_state||r.status)}</strong></p><p>{r.reason}</p>
   <dl>{Object.entries(r.payload).map(([k,v])=><div key={k}><dt>{label(k)}</dt><dd>{typeof v==="object"?JSON.stringify(v):String(v)}</dd></div>)}</dl><p>Requested by {r.requested_by}{r.decided_by?` · Reviewed by ${r.decided_by}`:""}</p>
   <div className="pbx-actions">{r.status==="pending"?<><button disabled={disabled} onClick={()=>void act(r.id,"approve")}>Approve</button><button disabled={disabled} className="secondary" onClick={()=>void act(r.id,"reject")}>Reject</button></>:r.status==="approved"&&!r.execution_state&&specs.some(s=>s.operations.some(o=>`${s.name}.${o}`===r.action))?<button disabled={disabled} onClick={()=>void act(r.id,"execute")}>Execute approved change</button>:null}</div>
   {r.status==="approved"&&r.execution_state==="pending_activation"&&activationObjects.includes(r.action.split(".")[0])&&<button disabled={disabled} onClick={()=>void act(r.id,"activate")}>Activate saved change</button>}
   {r.execution_state==="runtime_refresh_completed"&&<p>Runtime refreshed. Telephone acceptance has not been verified.</p>}
  </article>)}</div></section>;
}
