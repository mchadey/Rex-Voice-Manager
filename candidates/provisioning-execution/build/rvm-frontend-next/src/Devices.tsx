import {useEffect,useState} from "react";
import type {Tenant} from "./TenantRouting";

type Device={device_uuid:string;domain_uuid:string;device_address?:string|null;device_user?:string|null;device_enabled?:boolean|null;device_description?:string|null;device_label?:string|null;device_type?:string|null;device_mac_address?:string|null;device_model?:string|null;extension_uuid?:string|null};
type Report={available:boolean;relation:string|null;devices:Device[];reason?:string|null};
const value=(v:unknown)=>v==null||v===""?"Not set":String(v);
const status=(v:boolean|null|undefined)=>v===true?"Enabled":v===false?"Disabled":"Unknown";

export default function Devices({tenant,onExpired}:{tenant:Tenant;onExpired:()=>void}){
 const [report,setReport]=useState<Report|null>(null),[message,setMessage]=useState(""),[reload,setReload]=useState(0);
 useEffect(()=>{const controller=new AbortController();setReport(null);setMessage("");
  async function load(){try{const response=await fetch(`/api/devices/servers/${tenant.server_id}/${encodeURIComponent(tenant.domain_uuid)}`,{signal:controller.signal,cache:"no-store"});if(response.status===401){onExpired();return}if(!response.ok)throw Error();const result:Report=await response.json();if(!controller.signal.aborted)setReport(result)}catch{if(!controller.signal.aborted)setMessage("Device inventory could not be loaded. Reload to retry.")}}
  void load();return()=>controller.abort();
 },[tenant.server_id,tenant.domain_uuid,onExpired,reload]);
 return <section className="customer-page"><div className="pbx-heading"><div><h2>Devices · {tenant.domain_name}</h2><p>Non-secret device metadata from the tenant-scoped PBX inventory.</p></div><button onClick={()=>setReload(n=>n+1)}>Reload devices</button></div>
  {message?<p role="alert">{message}</p>:!report?<p role="status">Loading device inventory…</p>:!report.available?<article><h3>Device inventory unavailable</h3><p role="status">{report.reason||"The PBX did not expose a safe device relation."}</p><p>Credentials and SIP passwords are never returned by RVM.</p></article>:<><div className="cards">{[["Devices",report.devices.length],["Enabled",report.devices.filter(d=>d.device_enabled===true).length],["Disabled",report.devices.filter(d=>d.device_enabled===false).length]].map(([name,count])=><article key={String(name)}><h2>{name}</h2><strong>{count}</strong></article>)}</div><div className="customer-table"><table><thead><tr><th>Address</th><th>User / extension</th><th>Label</th><th>Model</th><th>Status</th></tr></thead><tbody>{report.devices.map(device=><tr key={device.device_uuid}><td><strong>{value(device.device_address)}</strong><small>{value(device.device_mac_address)}</small></td><td>{value(device.device_user)}<small>{value(device.extension_uuid)}</small></td><td>{value(device.device_label||device.device_description)}</td><td>{value(device.device_model||device.device_type)}</td><td>{status(device.device_enabled)}</td></tr>)}</tbody></table></div>{!report.devices.length&&<p>No devices are associated with this customer.</p>}</>}
 </section>;
}
