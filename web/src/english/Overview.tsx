import { useEffect, useState } from "react";
import type { Snapshot } from "../api/types";
import { useStore } from "../store";
import { useDevicePolling } from "../sections/Devices";
import { SESSION_ACTIONS, useSessionActions } from "../sections/sessionActions";
import { Signals, Decisions } from "./Signals";
import { StudyHistory } from "./StudyHistory";
import { ProfileMemory } from "./ProfileMemory";
import "./overview.css";

const activityNames: Record<string, string> = {
  engaged: "Study", pause: "Pause", away: "Away", unknown: "Unknown",
};
const controlText: Record<string, string> = {
  pause: "Pause timer", resume: "Resume", break_start: "Take a break", break_end: "End break", stop: "End session",
};
const readable = (value: unknown): number | null =>
  typeof value === "number" && Number.isFinite(value) && value >= 0 ? value : null;

export function elapsedClock(value: unknown) {
  const ms = readable(value);
  if (ms === null) return "—";
  const seconds = Math.round(ms / 1000);
  return String(Math.floor(seconds / 60)).padStart(2, "0") + ":" + String(seconds % 60).padStart(2, "0");
}

export function activityLabel(state: Snapshot["state"]) {
  const key = String(state.state);
  return Object.hasOwn(activityNames, key) ? activityNames[key] : "Unknown";
}

export function SessionSummary({ snap }: { snap: Snapshot }) {
  const state = snap.state;
  const elapsed = readable(state.continuous_ms);
  const goal = readable(state.goal_ms);
  const percent = goal && elapsed != null ? Math.round(100 * elapsed / goal) : null;
  const caption = snap.phase === "paused" ? "Timer paused" : snap.phase === "break" ? "On a break" : "Current session";
  return <div className="sm-current">
    <div><span className="en-kicker">{caption}</span><h2 className="sm-topic">{snap.note || "Study session"}</h2>
      <div className="sm-clock">{elapsedClock(elapsed)}{goal ? <small> / {elapsedClock(goal)} goal</small> : null}</div>
      {percent != null && <progress aria-label="Continuous study toward goal" value={Math.min(percent,100)} max={100}/>}
    </div>
    <div className="sm-activity">
      <span className="en-kicker">Estimated activity</span>
      <strong className={state.state === "pause" ? "sm-is-pause" : ""}>{activityLabel(state)}</strong>
      <span>Suggestions sent <b>{readable(state.suggestions_emitted) ?? "—"}</b></span>
    </div>
  </div>;
}

function Session({snap, connected}: {snap:Snapshot; connected:boolean}) {
  const {run, busy, result, setResult} = useSessionActions();
  const [goal,setGoal] = useState("");
  const [note,setNote] = useState("");
  const [confirm,setConfirm] = useState(false);
  useEffect(()=>{setConfirm(false)}, [snap.session_id]);
  const lock = !connected || !!busy;
  return <section className="sm-session" id="now" aria-label="Current session">
    {snap.session_id ? <>
      <SessionSummary snap={snap}/>
      <div className="sm-commands">
        {confirm ? <><span>End this session?</span>
          <button disabled={lock} onClick={()=>{setConfirm(false); void run("stop","End session")}}>End session</button>
          <button onClick={()=>setConfirm(false)}>Cancel</button></> : SESSION_ACTIONS.filter(c=>c.enabled(snap.phase)).map(({action})=>
          <button key={action} disabled={lock} onClick={()=>{setResult(null); if(action==="stop") setConfirm(true); else void run(action,controlText[action]);}}>
            {controlText[action]}
          </button>)}
      </div>
    </> : <form className="sm-commands" onSubmit={async event=>{
      event.preventDefault();
      if (!lock && await run("start","Start",{goal,note})) { setGoal(""); setNote(""); }
    }}>
      <label>Topic<input maxLength={200} placeholder="Optional" value={note} onChange={e=>setNote(e.target.value)}/></label>
      <label>Goal in minutes<input type="number" min="0.01" step="any" placeholder="Default" value={goal} onChange={e=>setGoal(e.target.value)}/></label>
      <button disabled={lock}>Start session</button>
    </form>}
    {result && !result.ok && <p role="alert">Session command failed. Check the connection and current session.</p>}
  </section>;
}

export function Overview() {
  const {snapshot,connection,health,interaction} = useStore();
  useDevicePolling();
  const snap = snapshot.value;
  const connected = connection.status === "open";
  const sources = Object.values(snap?.slots ?? health.value?.slots ?? {});
  const flags = [
    sources.some(s=>s.data_origin==="simulated" || s.source==="simulated") && "Simulated inputs",
    sources.some(s=>s.source==="file") && "File input",
    health.value?.config_profile==="demo" && "Demo settings",
    snap?.mode==="baseline" && "Baseline · logging only",
    snap?.mode==="live" && "Live policy",
    interaction.mode==="buddy" ? "Buddy mode" : interaction.mode==="focus" && "Focus mode",
  ].filter(Boolean);
  return <div className="sm-english">
    <main>
      <header className="sm-nav">
        <h1><i aria-hidden="true"/>StudyMate</h1>
        <nav aria-label="Study views">
          <a href="#now">Now</a><a href="#past">History</a><a href="#memory">Memory</a>
        </nav>
        <a className="sm-settings" href="./" hrefLang="zh-CN" title="Chinese development panel">Developer panel (ZH)</a>
      </header>
      <div className="sm-source">{flags.map((text,i)=><span key={i}>{text}</span>)}
        <span role="status">{connected?"Connected":connection.status==="connecting"?"Connecting…":"Disconnected · showing last update"}</span>
      </div>
      {health.value?.tick_error && <p role="alert">The service reported an update error. Readings may be stale.</p>}
      {snap ? <Session snap={snap} connected={connected}/> : <p role="status">{snapshot.error?"Session unavailable.":"Loading the study session…"}</p>}
      <div className="sm-pair"><Signals/><Decisions/></div>
      <StudyHistory/>
      <ProfileMemory/>
    </main>
  </div>;
}
