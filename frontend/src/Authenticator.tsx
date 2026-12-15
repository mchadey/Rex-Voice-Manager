import {useState, type FormEvent} from "react";

export default function Authenticator({enabled, onEnabled}: {
  enabled:boolean; onEnabled:()=>void
}) {
  const [pending, setPending] = useState<{seed:string;ticket:string}|null>(null);
  const [recovery, setRecovery] = useState("");
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    setError("");
    setBusy(true);
    try {
      const result = await fetch("/api/auth/mfa/enroll", {
        method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({password:fields.get("verifyPassword"),
          ticket:pending?.ticket, code:fields.get("verifyCode")??""})
      });
      const data = await result.json();
      if(!result.ok) {
        setError(typeof data.detail==="string" ? data.detail : "Check the fields and try again.");
        return;
      }
      form.reset();
      if(data.recovery) {
        setPending(null);
        setRecovery(data.recovery);
        onEnabled();
      } else setPending(data);
    } catch {
      setError("Unable to confirm enrollment. Reload Settings to check your status.");
    } finally {setBusy(false)}
  }

  return <section className="authenticator">
    <h2>Authenticator app</h2>
    {recovery ? <>
      <p role="status">Two-step sign-in is on. Save this single-use recovery code in your password manager. It appears only once.</p>
      <code>{recovery}</code>
      <button onClick={()=>setRecovery("")}>I saved my code</button>
    </> : enabled ? <p>Two-step sign-in is on.</p> :
      !window.isSecureContext ? <p>Open RVM over HTTPS to set up your authenticator.</p> :
      !open ? <button onClick={()=>setOpen(true)}>Set up authenticator</button> :
      <form onSubmit={submit}>
        {pending && <>
          <p>In your authenticator, add RVM using this time-based setup key. Confirm within five minutes.</p>
          <code>{pending.seed}</code>
          <label>Six-digit code<input name="verifyCode" inputMode="numeric" autoComplete="one-time-code" required pattern="[0-9]{6}"/></label>
        </>}
        <label>{pending?"Re-enter password":"Current password"}<input type="password" name="verifyPassword" required autoComplete="current-password"/></label>
        {error && <p role="alert">{error}</p>}
        <button disabled={busy}>{pending?"Enable two-step sign-in":"Show setup key"}</button>
        <button type="button" disabled={busy} onClick={()=>{setPending(null);setOpen(false);setError("")}}>Cancel</button>
      </form>}
  </section>;
}
