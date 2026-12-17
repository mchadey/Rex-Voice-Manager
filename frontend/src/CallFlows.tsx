import {useEffect,useState} from "react";
import IVRs from "./IVRs";

type Server={id:number;name:string;enabled:boolean};
type Domain={domain_uuid:string;domain_name:string};

export default function CallFlows({onExpired}:{onExpired:()=>void}){
  const [servers,setServers]=useState<Server[]>([]);
  const [server,selectServer]=useState("");
  const [domains,setDomains]=useState<Domain[]>([]);
  const [domain,selectDomain]=useState("");
  const [notice,setNotice]=useState("");
  useEffect(()=>{
    const controller=new AbortController();
    const signal=controller.signal;
    async function load(){
      setNotice("Loading…");
      try{
        const response=await fetch("/api/customers/servers"+(server?"/"+server:""),{signal});
        if(signal.aborted)return;
        if(response.status===401){onExpired();return}
        if(!response.ok)throw Error();
        const data=await response.json();
        if(signal.aborted)return;
        if(server){
          setDomains(data.customers);
          setNotice(data.truncated?"Showing the first 5,000 customers.":data.customers.length?"":"No customers found.");
        }else{
          const active=data.filter((s:Server)=>s.enabled);
          setServers(active);
          setNotice(active.length?"":"No enabled servers.");
        }
      }catch{if(!signal.aborted)setNotice("Could not load this list. Reopen Call Flows to retry.")}
    }
    void load();
    return ()=>controller.abort();
  },[server]);
  return <section className="customer-page call-flows"><div className="pbx-heading"><div><h1>Call Flows</h1>
    <p>Choose a customer and open an IVR to follow its menu options. This view is read-only.</p></div></div>
    <article>
    <div className="customer-filters">
      <label>PBX server<select value={server} onChange={e=>{
        selectDomain("");setDomains([]);selectServer(e.target.value);
      }}><option value="">Choose server</option>{servers.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
      <label>Customer<select disabled={!domains.length} value={domain} onChange={e=>selectDomain(e.target.value)}>
        <option value="">Choose customer</option>{domains.map(d=><option key={d.domain_uuid} value={d.domain_uuid}>{d.domain_name}</option>)}</select></label>
    </div>
    {notice&&<p role="status">{notice}</p>}
    </article>
    {server&&domain&&<IVRs standalone key={server+":"+domain} server={Number(server)} domain={domain} onExpired={onExpired}/>}
  </section>;
}
