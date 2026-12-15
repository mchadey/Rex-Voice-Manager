import {useState} from "react";
import type {Tenant} from "./TenantRouting";

type Shift={id:number;day:number;start:string;end:string};
const weekdays=["Sunday","Monday","Tuesday","Wednesday","Thursday","Friday","Saturday"];
const dayLength=1440,week=dayLength*7;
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
export default function HoursDraft({tenant}:{tenant:Tenant}){
  const [zone,setZone]=useState("");
  const [shifts,setShifts]=useState<Shift[]>([]);
  const [closures,setClosures]=useState<string[]>([]);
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
  function download(){
    if(!valid)return;
    const draft={schema:"rvm.hours.v1",state:"draft",server_id:tenant.server_id,domain_uuid:tenant.domain_uuid,
      timezone:zone.trim(),weekly:shifts.map(({day,start,end})=>({weekday:weekdays[day],start,end,overnight:end<start})),
      closed_dates:closures,closing_boundary:"exclusive"};
    const link=document.createElement("a");
    link.href=URL.createObjectURL(new Blob([JSON.stringify(draft,null,2)],{type:"application/json"}));
    link.download="RVM-hours-draft.json";link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),1000);
  }
  return <section className="hours-draft">
    <div className="pbx-heading"><h2>Business hours · {tenant.domain_name}</h2>
      <button disabled={!valid} onClick={download}>Export draft</button></div>
    <p><strong>Draft only.</strong> This starts blank and does not change your phone system. Export before leaving this tab to keep a copy.</p>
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
    <div className="hours-row"><label>Closed date<input type="date" value={date} onChange={e=>chooseDate(e.target.value)}/></label>
      <button disabled={!date||closures.includes(date)} onClick={()=>{setClosures([...closures,date].sort());chooseDate("")}}>Add closure</button></div>
    {closures.map(d=><p key={d}>{d} <button className="customer-back" onClick={()=>setClosures(closures.filter(x=>x!==d))}>Remove closure</button></p>)}
    <h3>Test the schedule</h3>
    <label>Tenant local date and time<input type="datetime-local" value={at} onChange={e=>simulate(e.target.value)}/></label>
    <p role="status">{!valid?"Set a time zone and valid shifts to preview.":!clock?"Choose a local time.":closures.includes(localDate)?"Closed for the day":open?"Within business hours":"Outside business hours"}</p>
  </section>
}
