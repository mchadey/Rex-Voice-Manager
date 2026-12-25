import {useEffect, useState} from "react";

type Grant = {server_id:number;domain_uuid:string};
type DirectoryData = {
  domain:string|null; truncated:boolean;
  entries:{extension:string;first:string|null;last:string|null}[]
};

export default function Directory() {
  const [grants,setGrants] = useState<Grant[]>([]);
  const [selected,choose] = useState("");
  const [data,show] = useState<DirectoryData|null>(null);
  const [status,notice] = useState("Checking assignments…");
  const [query,search] = useState("");
  const [revision,reload] = useState(0);
  const [page,turn] = useState(0);
  useEffect(()=>{
    const controller = new AbortController();
    async function load() {
      try {
        const r = await fetch("/api/directory"+selected,{signal:controller.signal,cache:"no-store"});
        if (!r.ok) throw Error();
        const body = await r.json();
        if (controller.signal.aborted) return;
        if (selected) {show(body);notice("")}
        else {
          setGrants(body);
          notice(body.length?"Select an assigned directory.":"No directories assigned.");
        }
      } catch {
        if (!controller.signal.aborted) notice("Directory unavailable. Refresh assignments or sign in again.");
      }
    }
    void load();
    return ()=>controller.abort();
  },[selected,revision]);
  function reset(value:string) {
    show(null);choose(value);turn(0);search("");notice("Loading…");
    if (!value) {setGrants([]);reload(n=>n+1)}
  }
  const rows = (data?.entries??[]).filter(row=>
    [row.extension,row.first,row.last].join(" ").toLowerCase().includes(query.trim().toLowerCase()));
  return <section className="pbx-page">
    <h1>Directory</h1>
    <button onClick={()=>reset("")}>Refresh assignments</button>
    <label>Assigned directory<select value={selected} onChange={e=>reset(e.target.value)}>
      <option value="">Choose a directory</option>
      {grants.map(g=>{
        const path = "/"+g.server_id+"/"+g.domain_uuid;
        return <option key={path} value={path}>PBX {g.server_id} · {g.domain_uuid}</option>
      })}
    </select></label>
    {status && <p role="status">{status}</p>}
    {data && <article>
      <h2>{data.domain??"Directory"}</h2>
      <label>Search by name or extension<input type="search" value={query}
        onChange={e=>{search(e.target.value);turn(0)}}/></label>
      {data.truncated && <p>Results are limited to the first 10,000 records.</p>}
      {!rows.length ? <p>No matching extensions.</p> :
        <table><thead><tr><th>Extension</th><th>Name</th></tr></thead><tbody>
        {rows.slice(page*50,page*50+50).map((row,i)=><tr key={i}>
          <td>{row.extension}</td><td>{[row.first,row.last].join(" ").trim()||"—"}</td>
        </tr>)}</tbody></table>}
      {rows.length>50 && <><button disabled={!page} onClick={()=>turn(page-1)}>Previous</button>
        <button disabled={(page+1)*50>=rows.length} onClick={()=>turn(page+1)}>Next</button></>}
    </article>}
  </section>
}
