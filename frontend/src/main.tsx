import React, {useEffect,useState} from "react";
import {createRoot} from "react-dom/client";
import "./style.css";
function App(){
 const [status,setStatus]=useState("Checking");
 const [theme,setTheme]=useState(localStorage.getItem("rex-theme")||"system");
 useEffect(()=>{document.documentElement.dataset.theme=theme;localStorage.setItem("rex-theme",theme)},[theme]);
 useEffect(()=>{let active=true;async function check(){try{const r=await fetch("/api/health/ready",{cache:"no-store"});if(active)setStatus(r.ok?"Connected":"Unavailable")}catch{if(active)setStatus("Unavailable")}};void check();const timer=setInterval(check,15000);return()=>{active=false;clearInterval(timer)}},[]);
 return <><header><strong>Rex Voice Manager</strong><select aria-label="Appearance" value={theme} onChange={e=>setTheme(e.target.value)}><option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option></select></header><main><small>DEVELOPMENT • PHASE 1A</small><h1>Application foundation</h1><p>Independent voice infrastructure management.</p><section><article><h2>Application database</h2><strong role="status">{status}</strong></article><article><h2>FusionPBX integration</h2><strong>Disabled</strong></article><article><h2>Release</h2><strong>0.1.0-alpha</strong></article></section><p>Authentication is not implemented yet. This page exposes only basic development health information.</p></main></>;
}
createRoot(document.getElementById("root")!).render(<App/>);
