import {useEffect,useState} from "react";
import type {Tenant} from "./TenantRouting";

type Shift={id:number;day:number;start:string;end:string};
type Destination={server_id:number;domain_uuid:string;destination_uuid:string;number:string|null;enabled:boolean|null};
type HolidayPreset=""|"federal"|"ontario";
type HolidaySuggestion={name:string;date:string};
type NativeSchedule={relation:string;[key:string]:unknown};
type NativeScheduleReport={available:boolean;relations:string[];schedules:NativeSchedule[];reason:string|null;holiday_evidence?:{available:boolean;relations:string[];holidays:NativeSchedule[];reason:string|null}};
const weekdays=["Sunday","Monday","Tuesday","Wednesday","Thursday","Friday","Saturday"];
const dayLength=1440,week=dayLength*7;
function dateText(date:Date){return date.toISOString().slice(0,10)}
function nthWeekday(year:number,month:number,weekday:number,n:number){
 const first=new Date(Date.UTC(year,month-1,1));
 return new Date(Date.UTC(year,month-1,1+((weekday-first.getUTCDay()+7)%7)+(n-1)*7));
}
function easterSunday(year:number){
 const a=year%19,b=Math.floor(year/100),c=year%100,d=Math.floor(b/4),e=b%4;
 const f=Math.floor((b+8)/25),g=Math.floor((b-f+1)/3),h=(19*a+b-d-g+15)%30;
 const i=Math.floor(c/4),k=c%4,l=(32+2*e+2*i-h-k)%7,m=Math.floor((a+11*h+22*l)/451);
 const month=Math.floor((h+l-7*m+114)/31),day=((h+l-7*m+114)%31)+1;
 return new Date(Date.UTC(year,month-1,day));
}
function holidaySuggestions(year:number,preset:Exclude<HolidayPreset,"">):HolidaySuggestion[]{
 const easter=easterSunday(year);easter.setUTCDate(easter.getUTCDate()-2);
 const victoria=new Date(Date.UTC(year,4,24));
 victoria.setUTCDate(24-((victoria.getUTCDay()+6)%7));
 const canadaDay=new Date(Date.UTC(year,6,1));
 if(preset==="ontario"&&canadaDay.getUTCDay()===0)canadaDay.setUTCDate(2);
 const common=[
  {name:"New Year's Day",date:`${year}-01-01`},{name:"Good Friday",date:dateText(easter)},
  {name:"Victoria Day",date:dateText(victoria)},{name:"Canada Day",date:dateText(canadaDay)},
  {name:"Labour Day",date:dateText(nthWeekday(year,9,1,1))},
  {name:"Thanksgiving Day",date:dateText(nthWeekday(year,10,1,2))},
  {name:"Christmas Day",date:`${year}-12-25`},{name:"Boxing Day",date:`${year}-12-26`}
 ];
 return preset==="federal"?[
  ...common.slice(0,5),{name:"National Day for Truth and Reconciliation",date:`${year}-09-30`},
  ...common.slice(5,6),{name:"Remembrance Day",date:`${year}-11-11`},...common.slice(6)
 ]:[common[0],{name:"Family Day",date:dateText(nthWeekday(year,2,1,3))},...common.slice(1)];
}
function minutes(time:string){
  const [hours,mins]=time.split(":").map(Number);
  return hours*60+mins;
}
function validate(shifts:Shift[]){
  const ranges:{from:number;until:number;label:string}[]=[];
  const errors:string[]=[];
  for(const {day,start,end} of shifts){
    const label=weekdays[day]+" "+start+"–"+end;
    if(!start||!end||start===end){errors.push(label+" · Choose two different times.");continue}
    const from=day*dayLength+minutes(start);
    const until=day*dayLength+minutes(end)+(end<start?dayLength:0);
    const clash=ranges.find(r=>[-week,0,week].some(delta=>from<r.until+delta&&until>r.from+delta));
    if(clash)errors.push(label+" overlaps "+clash.label+". Adjust the hours.");
    ranges.push({from,until,label});
  }
  return {ranges,errors};
}
export default function HoursDraft({tenant,onExpired}:{tenant:Tenant;onExpired:()=>void}){
  const [destinations,destinationList]=useState<Destination[]>([]);
  const [destinationsLoaded,setDestinationsLoaded]=useState(false);
  const [destinationNotice,setDestinationNotice]=useState("");
  const [selectedDestinations,setSelectedDestinations]=useState<string[]>([]);
  const [nativeSchedules,setNativeSchedules]=useState<NativeScheduleReport|null>(null);
  useEffect(()=>{
    const controller=new AbortController();
    async function load(){
      try{
        const response=await fetch(`/api/inbound-destinations/servers/${tenant.server_id}?domain=${encodeURIComponent(tenant.domain_uuid)}`,{signal:controller.signal,cache:"no-store"});
        if(response.status===401){onExpired();throw Error("Session expired")}
        if(!response.ok)throw Error("Inbound destinations are unavailable.");
        const data=await response.json();
        if(!Array.isArray(data.destinations)||data.destinations.some((row:Destination)=>row.server_id!==tenant.server_id||row.domain_uuid!==tenant.domain_uuid))throw Error("Inbound destination scope could not be verified.");
        if(!controller.signal.aborted){destinationList(data.destinations);setDestinationsLoaded(true)}
      }catch(error){if(!controller.signal.aborted){setDestinationNotice(error instanceof Error?error.message:"Inbound destinations are unavailable.");setDestinationsLoaded(true)}}
    }
    void load();return()=>controller.abort();
  },[tenant.server_id,tenant.domain_uuid,onExpired]);
  useEffect(()=>{
    const controller=new AbortController();
    async function load(){
      try{
        const response=await fetch(`/api/schedules/servers/${tenant.server_id}/${encodeURIComponent(tenant.domain_uuid)}`,{signal:controller.signal,cache:"no-store"});
        if(response.status===401){onExpired();return}
        if(!response.ok)throw Error();
        const data:NativeScheduleReport=await response.json();
        if(!controller.signal.aborted)setNativeSchedules(data);
      }catch{if(!controller.signal.aborted)setNativeSchedules({available:false,relations:[],schedules:[],reason:"Native schedule evidence could not be loaded."})}
    }
    void load();return()=>controller.abort();
  },[tenant.server_id,tenant.domain_uuid,onExpired]);
  const [zone,setZone]=useState("");
  const [shifts,setShifts]=useState<Shift[]>([]);
  const [closures,setClosures]=useState<string[]>([]);
  const [holidayPreset,setHolidayPreset]=useState<HolidayPreset>("");
  const [holidayYear,setHolidayYear]=useState(new Date().getFullYear());
  const [date,chooseDate]=useState("");
  const [at,simulate]=useState("");
  const [next,advance]=useState(1);
  const {ranges,errors}=validate(shifts);
  let validZone=false;
  if(zone.trim()){
    try{new Intl.DateTimeFormat("en",{timeZone:zone.trim()});validZone=true}
    catch{errors.push("Choose a valid time zone.")}
  }
  function add(days:number[]){
    setShifts([...shifts,...days.map((day,i)=>({id:next+i,day,start:"09:00",end:"17:00"}))]);advance(next+days.length);
  }
  function edit(id:number,values:Partial<Shift>){
    setShifts(shifts.map(row=>row.id===id?{...row,...values}:row));
  }
  const [localDate,clock]=at.split("T");
  const pos=clock?new Date(localDate+"T00:00:00Z").getUTCDay()*dayLength+minutes(clock):NaN;
  const open=ranges.some(r=>[pos,pos+week].some(t=>t>=r.from&&t<r.until));
  const valid=validZone&&shifts.length>0&&!errors.length;
  const validHolidayYear=Number.isInteger(holidayYear)&&holidayYear>=2000&&holidayYear<=2100;
  const holidays=holidayPreset&&validHolidayYear?holidaySuggestions(holidayYear,holidayPreset):[];
  const missingHolidays=holidays.filter(h=>!closures.includes(h.date));
  function download(){
    if(!valid)return;
    const draft={schema:"rvm.hours.v1",state:"draft",server_id:tenant.server_id,domain_uuid:tenant.domain_uuid,
      timezone:zone.trim(),weekly:shifts.map(({day,start,end})=>({weekday:weekdays[day],start,end,overnight:end<start})),
      closed_dates:closures,inbound_destinations:destinations.filter(d=>selectedDestinations.includes(d.destination_uuid)).map(d=>({destination_uuid:d.destination_uuid,number:d.number})),closing_boundary:"exclusive"};
    const link=document.createElement("a");
    link.href=URL.createObjectURL(new Blob([JSON.stringify(draft,null,2)],{type:"application/json"}));
    link.download="RVM-hours-draft.json";link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),1000);
  }
  return <section className="hours-draft">
    <div className="pbx-heading"><h2>Business hours · {tenant.domain_name}</h2>
      <button disabled={!valid} onClick={download}>Export draft</button></div>
    <p><strong>Draft only.</strong> This starts blank and does not change your phone system. Export before leaving this tab to keep a copy.</p>
    <article className="native-schedule-evidence"><h3>Native PBX schedule evidence</h3>
      {!nativeSchedules?<p role="status">Checking the PBX schedule views…</p>:<>{nativeSchedules.available?<><p>The PBX exposes {nativeSchedules.relations.join(", ")}.</p><div className="customer-table"><table><thead><tr><th>Relation</th><th>Name</th><th>Enabled</th><th>Dialplan</th></tr></thead><tbody>{nativeSchedules.schedules.map((item,index)=><tr key={String(item.time_condition_uuid||item.schedule_uuid||index)}><td>{item.relation}</td><td>{String(item.time_condition_name||item.schedule_name||"Not set")}</td><td>{item.time_condition_enabled===false||item.schedule_enabled===false?"Disabled":"Enabled or not reported"}</td><td>{String(item.dialplan_uuid||"Not set")}</td></tr>)}</tbody></table></div>{!nativeSchedules.schedules.length&&<p>No schedule rows were returned for this customer.</p>}</>:<p role="status">{nativeSchedules.reason||"No native schedule relation is exposed by this PBX reader grant."}</p>}<p role="status"><strong>Holiday evidence:</strong> {nativeSchedules.holiday_evidence?.available?`Native relation ${nativeSchedules.holiday_evidence.relations.join(", ")} exposed.`:(nativeSchedules.holiday_evidence?.reason||"No native holiday relation is exposed by this PBX reader grant.")}</p>{nativeSchedules.holiday_evidence?.available&&<div className="customer-table"><table><thead><tr><th>Relation</th><th>Name</th><th>Date</th><th>Enabled</th></tr></thead><tbody>{nativeSchedules.holiday_evidence.holidays.map((item,index)=><tr key={String(item.holiday_uuid||index)}><td>{item.relation}</td><td>{String(item.holiday_name||item.description||"Not set")}</td><td>{String(item.holiday_date||"Not set")}</td><td>{item.holiday_enabled===false?"Disabled":"Enabled or not reported"}</td></tr>)}</tbody></table></div>}</>}
    </article>
    <label>Tenant time zone<input list="rvm-zones" value={zone} onChange={e=>setZone(e.target.value)} placeholder="America/Toronto"/></label>
    <datalist id="rvm-zones">{["America/St_Johns","America/Halifax","America/Toronto","America/Winnipeg","America/Regina","America/Edmonton","America/Vancouver","UTC"].map(z=><option key={z} value={z}/>)}</datalist>
    <h3>Weekly hours</h3>
    <p>Add a second shift for a split day. An earlier closing time ends the following day.</p>
    {!shifts.length&&<button onClick={()=>add([1,2,3,4,5])}>Start with Monday–Friday, 9–5</button>}
    {shifts.map(s=><div className="hours-row" key={s.id}>
      <label>Day<select value={s.day} onChange={e=>edit(s.id,{day:Number(e.target.value)})}>
        {weekdays.map((day,i)=><option key={day} value={i}>{day}</option>)}</select></label>
      <label>Opens<input type="time" value={s.start} onChange={e=>edit(s.id,{start:e.target.value})}/></label>
      <label>Closes<input type="time" value={s.end} onChange={e=>edit(s.id,{end:e.target.value})}/></label>
      <button className="customer-back" onClick={()=>setShifts(shifts.filter(r=>r.id!==s.id))}>Remove shift</button>
    </div>)}
    <button onClick={()=>add([1])}>Add shift</button>
    {errors.map((e,i)=><p key={i} role="alert">{e}</p>)}
    <h3>Holidays and closures</h3>
    <p>Enter observed dates manually. A closure overrides every shift on that local date.</p>
    <div className="customer-filters">
      <label>Holiday calendar<select value={holidayPreset} onChange={e=>setHolidayPreset(e.target.value as HolidayPreset)}>
        <option value="">Choose a jurisdiction</option><option value="ontario">Ontario public holidays</option><option value="federal">Federal general holidays</option>
      </select></label>
      <label>Calendar year<input type="number" min="2000" max="2100" value={holidayYear} onChange={e=>setHolidayYear(Number(e.target.value))}/></label>
    </div>
    {!validHolidayYear&&<p role="alert">Choose a calendar year from 2000 to 2100.</p>}
    <p>Suggested calendar dates only. Substitute days and tenant-specific closures are not inferred; verify dates for this customer before exporting. Sources: <a href="https://www.ontario.ca/document/your-guide-employment-standards-act-0/public-holidays" target="_blank" rel="noreferrer">Ontario public holidays</a> and <a href="https://www.canada.ca/en/services/jobs/workplace/federal-labour-standards/vacations-holidays.html" target="_blank" rel="noreferrer">federal general holidays</a>.</p>
    <ul aria-label="Suggested holidays">{holidays.map(h=><li key={h.name}>{h.name} · {h.date}{closures.includes(h.date)?" · Added":""}</li>)}</ul>
    <button disabled={!validHolidayYear||!holidayPreset||!missingHolidays.length} onClick={()=>setClosures([...new Set([...closures,...missingHolidays.map(h=>h.date)])].sort())}>Add missing suggested dates</button>
    <div className="hours-row"><label>Closed date<input type="date" value={date} onChange={e=>chooseDate(e.target.value)}/></label>
      <button disabled={!date||closures.includes(date)} onClick={()=>{setClosures([...closures,date].sort());chooseDate("")}}>Add closure</button></div>
    {closures.map(d=><p key={d}>{d} <button className="customer-back" onClick={()=>setClosures(closures.filter(x=>x!==d))}>Remove closure</button></p>)}
    <h3>Draft route association</h3>
    <p>Choose the inbound destinations this schedule draft is intended for. This is a planning reference; existing PBX schedule conditions are not inspected or changed.</p>
    {destinationNotice&&<p role="alert">{destinationNotice}</p>}
    {!destinationNotice&&!destinationsLoaded&&<p role="status">Loading this customer’s inbound destinations…</p>}
    {destinations.map(d=><label className="hours-route-option" key={d.destination_uuid}><input type="checkbox" checked={selectedDestinations.includes(d.destination_uuid)} onChange={e=>setSelectedDestinations(current=>e.target.checked?[...current,d.destination_uuid]:current.filter(id=>id!==d.destination_uuid))}/>{d.number?.trim()||"Unnumbered destination"}{d.enabled===false?" · Disabled":""}</label>)}
    {!destinationNotice&&destinationsLoaded&&!destinations.length&&<small>No inbound destinations were returned for this customer.</small>}
    <h3>Test the schedule</h3>
    <label>Tenant local date and time<input type="datetime-local" value={at} onChange={e=>simulate(e.target.value)}/></label>
    <p role="status">{!valid?"Set a time zone and valid shifts to preview.":!clock?"Choose a local time.":closures.includes(localDate)?"Closed for the day":open?"Within business hours":"Outside business hours"}</p>
  </section>
}
