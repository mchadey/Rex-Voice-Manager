import {useEffect,useState} from "react";
import type {Tenant} from "./TenantRouting";

type Mailbox={voicemail_uuid:string;domain_uuid:string;voicemail_id:string;voicemail_description:string|null;voicemail_enabled:boolean|null;greeting_id:number|string|null};
type Report={voicemails:Mailbox[];truncated:boolean};

export default function Voicemails({tenant,onExpired}:{tenant:Tenant;onExpired:()=>void}){
 const [report,setReport]=useState<Report|null>(null),[message,setMessage]=useState(""),[revision,reload]=useState(0);
 useEffect(()=>{const control=new AbortController();setReport(null);setMessage("");
  async function load(){try{const response=await fetch(`/api/voicemails/servers/${tenant.server_id}/${encodeURIComponent(tenant.domain_uuid)}`,{signal:control.signal,cache:"no-store"});
   if(response.status===401){onExpired();return}
   if(response.status===403){setMessage("Administrator access is required to view voicemail settings.");return}
   if(response.status===404){setMessage("Voicemail inventory is unavailable for this tenant.");return}
   if(!response.ok)throw Error();
   const result:Report=await response.json();
   if(!control.signal.aborted)setReport(result);
  }catch{if(!control.signal.aborted)setMessage("Voicemail inventory could not be loaded. Reload to retry.")}}
  void load();return()=>control.abort();
 },[tenant.server_id,tenant.domain_uuid,onExpired,revision]);
 return <section><div className="pbx-heading"><div><h2>Voicemail · {tenant.domain_name}</h2><p>Mailbox configuration metadata only.</p></div><button onClick={()=>reload(n=>n+1)}>Reload voicemail</button></div>
  {message?<p role="status">{message}</p>:!report?<p role="status">Loading voicemail inventory…</p>:<>
   <p>{report.voicemails.length} mailboxes discovered. Message audio, transcripts and mailbox credentials are not included.</p>
   <div className="customer-table"><table><thead><tr><th>Mailbox</th><th>Description</th><th>Status</th><th>Greeting ID</th></tr></thead><tbody>{report.voicemails.map(mailbox=><tr key={mailbox.voicemail_uuid}><td>{mailbox.voicemail_id}</td><td>{mailbox.voicemail_description||"Not set"}</td><td>{mailbox.voicemail_enabled===null?"Unknown":mailbox.voicemail_enabled?"Enabled":"Disabled"}</td><td>{mailbox.greeting_id??"Not set"}</td></tr>)}</tbody></table></div>
   {!report.voicemails.length&&<p>No voicemail boxes are configured for this tenant.</p>}{report.truncated&&<p>Results are truncated at the discovery limit.</p>}
  </>}
 </section>;
}
