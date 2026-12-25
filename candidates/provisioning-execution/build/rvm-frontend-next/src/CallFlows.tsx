import {useEffect,useMemo,useState} from "react";
import {RefreshCw} from "lucide-react";

type Server={id:number;name:string;enabled:boolean};
type Domain={domain_uuid:string;domain_name:string};
type Destination={destination_uuid:string;dialplan_uuid:string|null;number:string|null;enabled:boolean|null;dialplan_status:"linked"|"cross_domain"|"unknown"};
type Dialplan={dialplan_uuid:string;dialplan_name:string|null;dialplan_number:string|null;dialplan_context:string|null;dialplan_destination:boolean|null;dialplan_order:number|null;dialplan_enabled:boolean|null;dialplan_description:string|null};
type ScheduleEvidence={available:boolean;relations:string[];reason:string|null};
type Route={kind:string;label:string;target:string|null};
type Option={ivr_menu_option_uuid:string;ivr_menu_option_digits:string;ivr_menu_option_enabled:boolean|null;route:Route};
type Menu={ivr_menu_uuid:string;ivr_menu_name:string;ivr_menu_extension:string;ivr_menu_enabled:boolean|null;options:Option[];exit_route:Route};

const readable=(value:unknown)=>value==null||value===""?"Not set":String(value);
const routeKind=(route:Route)=>readable(route.kind).replaceAll("_"," ");
const routeLabel=(route:Route)=>readable(route.label||route.target);

function FlowChart({destination,menu,dialplan,schedule}:{destination:Destination;menu:Menu;dialplan?:Dialplan;schedule:ScheduleEvidence}){
 const branches=[...menu.options.map(option=>({key:"Press "+readable(option.ivr_menu_option_digits),enabled:option.ivr_menu_option_enabled,route:option.route})),{key:"On exit",enabled:true,route:menu.exit_route}];
 return <section className="flow-chain" aria-label="PBX call flow diagram">
  <h2>Call flow</h2><p className="flow-chain-intro">Read-only route evidence from the inbound destination through the tenant call path.</p>
  <ol className="flow-chain-steps">
   <li className="flow-chain-step"><small>Entry</small><strong>Inbound destination</strong><p>{readable(destination.number)} - {destination.enabled===false?"Disabled":"Enabled"}</p></li>
   <li className="flow-chain-step flow-chain-step--condition"><small>Routing gate</small><strong>Time condition</strong><p>{schedule.available?"Native schedule relation exposed":"Schedule evidence unavailable"}</p></li>
   <li className="flow-chain-step"><small>Dialplan</small><strong>{dialplan?.dialplan_name||"Not linked"}</strong><p>{dialplan?.dialplan_number||"No dialplan number"}{dialplan?.dialplan_enabled===false?" - disabled":""}</p></li>
   <li className="flow-chain-step flow-chain-step--ivr"><small>Menu</small><strong>{readable(menu.ivr_menu_name)}</strong><p>IVR extension {readable(menu.ivr_menu_extension)}</p></li>
  </ol>
  <h3>IVR routes to extensions and services</h3>
  <div className="flow-chain-branches">{branches.map((branch,index)=><article className="flow-chain-branch" key={branch.key+"-"+index}><strong>{branch.key}</strong><span>{routeLabel(branch.route)}</span><small>{routeKind(branch.route)}{branch.enabled===false?" - disabled":""}</small></article>)}{!branches.length&&<p>No IVR options or exit route were returned by the PBX.</p>}</div>
  <p className="flow-chain-note">{schedule.available?`The PBX exposes ${schedule.relations.join(", ")} for schedule review; detailed condition fields remain read-only.`:(schedule.reason||"Native time-condition fields are unavailable.")} The diagram never infers a schedule result.</p>
 </section>;
}

export default function CallFlows({onExpired}:{onExpired:()=>void}){
 const [servers,setServers]=useState<Server[]>([]),[server,selectServer]=useState(""),[domains,setDomains]=useState<Domain[]>([]),[domain,selectDomain]=useState("");
 const [destinations,setDestinations]=useState<Destination[]>([]),[destinationId,selectDestination]=useState(""),[menus,setMenus]=useState<Menu[]>([]),[menuId,selectMenu]=useState(""),[dialplans,setDialplans]=useState<Dialplan[]>([]),[schedule,setSchedule]=useState<ScheduleEvidence>({available:false,relations:[],reason:"Choose a customer to inspect schedule evidence."});
 const [notice,setNotice]=useState(""),[busy,setBusy]=useState(false);
 const selectedDestination=useMemo(()=>destinations.find(item=>item.destination_uuid===destinationId)||destinations[0],[destinations,destinationId]);
 const selectedMenu=useMemo(()=>menus.find(item=>item.ivr_menu_uuid===menuId)||menus[0],[menus,menuId]);
 const selectedDialplan=useMemo(()=>selectedDestination?.dialplan_uuid?dialplans.find(item=>item.dialplan_uuid===selectedDestination.dialplan_uuid):undefined,[selectedDestination,dialplans]);

 useEffect(()=>{const controller=new AbortController();async function load(){setBusy(true);setNotice("");try{const response=await fetch("/api/customers/servers"+(server?"/"+server:""),{signal:controller.signal,cache:"no-store"});if(response.status===401){onExpired();return}if(!response.ok)throw Error();const data=await response.json();if(server){setDomains(Array.isArray(data.customers)?data.customers:[]);setNotice(data.truncated?"Showing the first 5,000 customers.":data.customers?.length?"":"No customers found.");}else{const active=(Array.isArray(data)?data:[]).filter((item:Server)=>item.enabled);setServers(active);setNotice(active.length?"":"No enabled servers.");}}catch{if(!controller.signal.aborted)setNotice("Could not load this list. Reopen Call Flows to retry.");}finally{if(!controller.signal.aborted)setBusy(false)}}void load();return()=>controller.abort()},[server,onExpired]);

 useEffect(()=>{if(!server||!domain){setDestinations([]);setMenus([]);setDialplans([]);setSchedule({available:false,relations:[],reason:"Choose a customer to inspect schedule evidence."});selectDestination("");selectMenu("");return}const controller=new AbortController();async function load(){setBusy(true);setNotice("");try{const [destinationResponse,ivrResponse,dialplanResponse]=await Promise.all([fetch("/api/inbound-destinations/servers/"+server+"?domain="+encodeURIComponent(domain),{signal:controller.signal,cache:"no-store"}),fetch("/api/ivrs/servers/"+server+"/"+encodeURIComponent(domain),{signal:controller.signal,cache:"no-store"}),fetch("/api/dialplans/servers/"+server+"/"+encodeURIComponent(domain),{signal:controller.signal,cache:"no-store"})]);if([destinationResponse,ivrResponse,dialplanResponse].some(response=>response.status===401)){onExpired();return}if(!destinationResponse.ok||!ivrResponse.ok||!dialplanResponse.ok)throw Error();const destinationData=await destinationResponse.json(),ivrData=await ivrResponse.json(),dialplanData=await dialplanResponse.json();const nextDestinations:Array<Destination>=Array.isArray(destinationData.destinations)?destinationData.destinations:[],nextMenus:Array<Menu>=Array.isArray(ivrData.menus)?ivrData.menus:[],nextDialplans:Array<Dialplan>=Array.isArray(dialplanData.dialplans)?dialplanData.dialplans:[];setDestinations(nextDestinations);setMenus(nextMenus);setDialplans(nextDialplans);setSchedule(dialplanData.schedule_evidence||{available:false,relations:[],reason:"Schedule evidence unavailable."});selectDestination(nextDestinations[0]?.destination_uuid||"");selectMenu(nextMenus[0]?.ivr_menu_uuid||"");setNotice(nextDestinations.length&&nextMenus.length?"":"No linked inbound destination and IVR data was returned for this customer.");}catch{if(!controller.signal.aborted)setNotice("PBX route discovery failed. Check connectivity and reader permissions.");}finally{if(!controller.signal.aborted)setBusy(false)}}void load();return()=>controller.abort()},[server,domain,onExpired]);

 return <section className="customer-page call-flows"><div className="pbx-heading"><div><h1>Call flows</h1><p>Follow the customer route from time condition to IVR and extension destinations.</p></div><button disabled={busy} onClick={()=>selectDomain(domain)}><RefreshCw size={17}/> Refresh</button></div>
  <article><div className="customer-filters"><label>PBX server<select value={server} onChange={event=>{selectDomain("");setDomains([]);setDestinations([]);setMenus([]);selectServer(event.target.value)}}><option value="">Choose server</option>{servers.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select></label><label>Customer<select disabled={!domains.length} value={domain} onChange={event=>selectDomain(event.target.value)}><option value="">Choose customer</option>{domains.map(item=><option key={item.domain_uuid} value={item.domain_uuid}>{item.domain_name}</option>)}</select></label></div>{notice&&<p role="status">{notice}</p>}</article>
  {server&&domain&&<article><div className="customer-filters"><label>Inbound destination<select disabled={!destinations.length} value={destinationId} onChange={event=>selectDestination(event.target.value)}><option value="">Choose destination</option>{destinations.map(item=><option key={item.destination_uuid} value={item.destination_uuid}>{readable(item.number)}</option>)}</select></label><label>IVR menu<select disabled={!menus.length} value={menuId} onChange={event=>selectMenu(event.target.value)}><option value="">Choose IVR</option>{menus.map(item=><option key={item.ivr_menu_uuid} value={item.ivr_menu_uuid}>{readable(item.ivr_menu_extension)} - {readable(item.ivr_menu_name)}</option>)}</select></label></div>{selectedDestination&&selectedMenu?<FlowChart destination={selectedDestination} menu={selectedMenu} dialplan={selectedDialplan} schedule={schedule}/>:<p role="status">Select a destination and IVR menu to view the flow.</p>}</article>}
 </section>;
}
