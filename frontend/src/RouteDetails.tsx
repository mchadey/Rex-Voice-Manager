import {useEffect,useState} from "react";
import type {Group} from "./RingGroups";

type Extension={extension_uuid:string;domain_uuid:string;server_id:number;extension:string;
  enabled:boolean|null;directory_first_name:string|null;directory_last_name:string|null};
type Props={server:number;domain:string;target:string;kind:string;label:string;onExpired:()=>void};
const seconds=(n:number|null)=>n==null?"—":n+" s";
const state=(v:boolean|null)=>v===true?"Enabled":v===false?"Disabled":"Unknown";
function Destination({server,domain,target,kind,onExpired}:Props){
  const [item,setItem]=useState<Group|Extension|null>(null);
  const [error,setError]=useState(false);
  const [query,search]=useState("");
  const [page,turn]=useState(0);
  useEffect(()=>{
    const c=new AbortController();
    async function open(){
      const path=kind==="ring_group"?"ring-groups":"extensions";
      try{
        const r=await fetch("/api/"+path+"/servers/"+server+"/"+encodeURIComponent(domain)+"/"+encodeURIComponent(target),
          {signal:c.signal,cache:"no-store"});
        if(c.signal.aborted)return;
        if(r.status===401){onExpired();return}
        if(!r.ok)throw Error();
        const d=await r.json();
        if(kind==="ring_group"){
          if(d.ring_group_uuid!==target||!Array.isArray(d.members))throw Error();
        }else if(d.extension_uuid!==target||d.domain_uuid!==domain||d.server_id!==server)throw Error();
        if(!c.signal.aborted)setItem(d);
      }catch{if(!c.signal.aborted)setError(true)}
    }
    void open();
    return ()=>c.abort();
  },[server,domain,target,kind]);
  if(error)return <p role="alert">Destination unavailable. Refresh the menu to check the current route.</p>;
  if(!item)return <p role="status">Loading destination…</p>;
  if("extension_uuid" in item)return <div className="route-inspection">
    <p>{[item.directory_first_name,item.directory_last_name].filter(Boolean).join(" ")||"Extension"} · {item.extension} · {state(item.enabled)}</p>
  </div>;
  const members=(item.members??[]).filter(m=>(m.destination_number??"").includes(query.trim()));
  return <div className="route-inspection">
    <p>{state(item.ring_group_enabled)} · {item.ring_group_strategy||"Unknown strategy"} · Timeout {seconds(item.ring_group_call_timeout)}</p>
    {item.ring_group_forward_enabled&&<p>Forwarding is enabled for this group.</p>}
    {item.members_truncated&&<p>Showing the first 5,000 configured destinations.</p>}
    <label>Find member<input type="search" value={query} onChange={e=>{search(e.target.value);turn(0)}}/></label>
    {members.length?<div className="customer-table"><table><thead><tr><th>Number</th><th>Delay</th><th>Timeout</th><th>Status</th></tr></thead>
      <tbody>{members.slice(page*20,page*20+20).map(m=><tr key={m.ring_group_destination_uuid}>
        <td>{m.destination_number||"—"}</td><td>{seconds(m.destination_delay)}</td><td>{seconds(m.destination_timeout)}</td><td>{state(m.destination_enabled)}</td>
      </tr>)}</tbody></table></div>:<p>No matching members.</p>}
    {members.length>20&&<div className="pbx-actions"><button disabled={!page} onClick={()=>turn(page-1)}>Previous</button>
      <span>Page {page+1}</span><button disabled={(page+1)*20>=members.length} onClick={()=>turn(page+1)}>Next</button></div>}
  </div>;
}
export default function RouteDetails(props:Props){
  const [open,toggle]=useState(false);
  return <><button aria-expanded={open} onClick={()=>toggle(!open)}>{props.label}</button>
    <small>{props.kind==="ring_group"?"Ring group":"Extension"}</small>
    {open&&<Destination {...props}/>}</>;
}
