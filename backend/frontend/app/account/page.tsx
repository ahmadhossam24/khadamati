"use client";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { api, csrfToken, ApiError } from "../../lib/api";
import type { Profile } from "../../lib/api";

export default function Page() {
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [challenge, setChallenge] = useState("");
  const [profile, setProfile] = useState<Profile|null>(null);
  const [csrf, setCsrf] = useState("");
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  useEffect(() => {
    let live = true;
    async function initialize() {
      try {
        const token = await csrfToken();
        if (!live) return;
        setCsrf(token.csrf_token);
        try { const p = await api<Profile>("me/"); if (live) setProfile(p); }
        catch(e) { if (!(e instanceof ApiError && e.status === 403)) throw e; }
      } catch(e) { if (live) setError(e instanceof Error ? e.message : "Connection failed."); }
      finally { if (live) setReady(true); }
    }
    void initialize();
    return () => { live = false; };
  }, []);
  async function perform(action:()=>Promise<void>) {
    setBusy(true); setError(""); setNotice("");
    try { await action(); }
    catch(e) { setError(e instanceof Error ? e.message : "Request failed."); }
    finally { setBusy(false); }
  }
  async function send() {
    const result = await api<{challenge_id:string}>("request-otp/", "POST", {phone_number:phone}, csrf);
    setChallenge(result.challenge_id); setCode(""); setNotice("Code sent. In development, read it from the backend log.");
  }
  function submit(e:FormEvent) {
    e.preventDefault();
    void perform(async()=>{
      if (!challenge) return send();
      const result = await api<{user:Profile;csrf_token:string}>("verify-otp/", "POST", {phone_number:phone,challenge_id:challenge,code},csrf);
      setProfile(result.user); setCsrf(result.csrf_token); setChallenge(""); setCode(""); setPhone("");
    });
  }
  return <main><header>FIX<span>PRO</span></header><p><a href="/">Back to services</a></p><section>
    <p className="eyebrow">STAGE 1 · AUTHENTICATION</p>
    <h1>{profile ? "Your account" : "Sign in or register"}</h1>
    <p>This is a development authentication screen, not the final customer design.</p>
    {error && <p role="alert" className="error">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    {!ready ? <p>Connecting…</p> : profile ? <>
      <p><a href="/notifications/">My notifications</a></p><p><strong>Phone:</strong> {profile.phone_number}</p>
      {profile.permissions.some(p=>["accounts.access_support_portal","accounts.access_manager_portal","accounts.access_customer_portal"].includes(p))&&<p><a href="/support/">Open support conversations</a></p>}<p><strong>Role:</strong> {profile.roles.join(", ")}</p>{profile.roles.includes("Technician")&&<p><a href="/technician/">View assigned bookings</a></p>}{profile.roles.some(r=>r==="Manager"||r==="Administrator")&&<p><a href="/staff/">Open staff portal</a></p>}
      <button disabled={busy} onClick={()=>void perform(async()=>{await api("logout/","POST",{},csrf);setProfile(null);setCsrf((await csrfToken()).csrf_token);})}>Sign out</button>
    </> : <form onSubmit={submit}>
      <label htmlFor="phone">International phone number</label>
      <input id="phone" type="tel" autoComplete="tel" required placeholder="+20…" value={phone} disabled={Boolean(challenge)||busy} onChange={e=>setPhone(e.target.value)}/>
      {challenge && <><label htmlFor="code">Six-digit code</label><input id="code" value={code} onChange={e=>setCode(e.target.value)} autoComplete="one-time-code" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} required disabled={busy}/></>}
      <button disabled={busy||!csrf}>{busy ? "Working…" : challenge ? "Verify code" : "Send code"}</button>
      {challenge && <><button type="button" className="secondary" disabled={busy} onClick={()=>void perform(send)}>Resend code</button><button type="button" className="secondary" disabled={busy} onClick={()=>{setChallenge("");setCode("");setError("");setNotice("");}}>Change phone</button></>}
    </form>}
  </section></main>;
}
