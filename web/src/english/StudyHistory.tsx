import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { DecisionRecord, SessionRecord } from "../api/types";
import { isDemoProfile } from "../lib/demo";
import { actionText, decisionReason, deliveryText, feedbackText } from "./Signals";
import { localDay } from "../lib/time";
import { useStore } from "../store";
import "./history.css";

const states = [
  ["engaged", "Study", "var(--en-green)"],
  ["pause", "Pause", "#c2633e"],
  ["away", "Away", "#d4ac58"],
  ["unknown", "Unknown", "#aab7b3"],
] as const;

function elapsed(ms: number) {
  const seconds = Math.round(ms / 1000);
  const mins = Math.floor(seconds / 60);
  if (!mins) return seconds + " sec";
  return mins + " min" + (seconds % 60 ? " " + seconds % 60 + " sec" : "");
}

// The service groups sessions by the date in their saved time zone.
function clock(ms: number, timeZone: string, seconds = false) {
  const options: Intl.DateTimeFormatOptions = { hour: "2-digit", minute: "2-digit",
    second: seconds ? "2-digit" : undefined, hourCycle: "h23" };
  try {
    return new Intl.DateTimeFormat("en-US", { ...options, timeZone }).format(ms);
  } catch {
    return new Intl.DateTimeFormat("en-US", options).format(ms);
  }
}

function range(r: SessionRecord) {
  return clock(r.started_ms, r.timezone) + " – " + clock(r.ended_ms, r.timezone);
}

function DecisionLog({ decisions, zone }: { decisions: DecisionRecord[]; zone: string }) {
  const latestFirst = [...decisions].reverse();
  const row = (d: DecisionRecord) => {
    const reply = feedbackText(d);
    return <div key={d.decision_id} className="eh-decision">
      <time dateTime={new Date(d.ts_ms).toISOString()}>{clock(d.ts_ms, zone, true)}</time>
      <strong>{actionText(d)}</strong>
      <span>{decisionReason(d)}</span>
      <span>{deliveryText(d)}{reply !== "—" && <> · {reply}</>}</span>
    </div>;
  };
  return <div className="eh-log">
    <h3>Decision log</h3>
    {!decisions.length && <div>No decisions recorded.</div>}
    {latestFirst.slice(0, 3).map(row)}
    {decisions.length > 3 && <details>
      <summary>Earlier decisions ({decisions.length - 3})</summary>
      {latestFirst.slice(3).map(row)}
    </details>}
  </div>;
}

export function PastSession({ record: r }: { record: SessionRecord }) {
  const { time, environment: env } = r;
  const proportions = time.state_proportions;
  const summary = r.summary?.summary_en?.trim();
  const ppm = (n: number | null) => n === null ? "—" : Math.round(n).toLocaleString("en-US") + " ppm";
  return <article className="eh-record">
    <div className="eh-info">
      <strong>{r.note || "Study session"}</strong>
      <span>{range(r)}</span>
      {r.goal_minutes !== null && <span>{r.goal_minutes} min goal</span>}
      {(r.data_origin !== "real" || r.contains_simulated_data) &&
        <span className="eh-flag">{r.data_origin === "mixed" ? "Mixed sources" : "Simulated"}</span>}
      {r.contains_replay_data && <span className="eh-flag">Replay</span>}
      {isDemoProfile(r.config_profile) && <span className="eh-flag">Demo</span>}
      <span className="eh-mode">{r.mode === "baseline" ? "Baseline · log only" : "Live policy"}</span>
    </div>
    <dl className="eh-stats">
      <div><dt>Study timer</dt><dd>{elapsed(time.effective_ms)}</dd></div>
      <div><dt>{time.break_count === 1 ? "1 break" : time.break_count + " breaks"}</dt><dd>{elapsed(time.break_ms)}</dd></div>
      <div><dt>Mean CO₂</dt><dd>{ppm(env.co2_mean_ppm)}</dd></div>
      <div><dt>Peak CO₂</dt><dd>{ppm(env.co2_peak_ppm)}</dd></div>
    </dl>
    <div className="eh-activity">
      <h3>Estimated activity during timed study</h3>
      {time.effective_ms > 0 && states.some(([key]) => proportions[key] > 0) ? <>
        <div className="eh-bar" aria-hidden="true">{states.map(([key, , color]) =>
          <i key={key} style={{ flexGrow: proportions[key] ?? 0, background: color }} />)}</div>
        <ul>{states.map(([key, name, color]) =>
          <li key={key}><i aria-hidden="true" style={{ background: color }} />{name}
            <strong>{Math.round(100 * (proportions[key] ?? 0))}%</strong>
          </li>)}</ul>
      </> : <div>No activity estimate available.</div>}
    </div>
    <DecisionLog decisions={r.decisions} zone={r.timezone} />
    {summary && !/\p{Script=Han}/u.test(summary) && <details>
      <summary>Session summary · {r.summary?.method === "model" ? "Model" : "Template"}</summary>
      {summary}
    </details>}
  </article>;
}

export function StudyHistory() {
  const { recordVersion } = useStore();
  const [day, setDay] = useState(() => localDay(Date.now()));
  const [selection, setSelection] = useState("");
  const [retry, setRetry] = useState(0);
  const [records, setRecords] = useState<SessionRecord[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!day) return;
    let current = true;
    setFailed(false);
    api.records(day).then((rows) => {
      if (current) setRecords([...rows].sort((a, b) => b.started_ms - a.started_ms));
    }).catch(() => { if (current) setFailed(true); });
    return () => { current = false; };
  }, [day, recordVersion, retry]);

  const selected = records?.find(r => r.session_id === selection) ?? records?.[0];
  return <section id="past" className="en-panel" aria-labelledby="eh-title">
    <header className="eh-head">
      <h2 className="en-heading" id="eh-title">Session history</h2>
      <div className="eh-controls">
        <input type="date" lang="en" aria-label="Session date" value={day} onChange={e => {
          setDay(e.target.value); setRecords(null); setSelection("");
        }} />
        {records && records.length > 1 && !failed &&
          <select aria-label="Past session" value={selected?.session_id} onChange={e => setSelection(e.target.value)}>
            {records.map(r => <option key={r.session_id} value={r.session_id}>{range(r)} · {r.note || "Study session"}</option>)}
          </select>}
      </div>
    </header>
    {!day ? <p>Choose a date.</p> : failed ?
      <p role="alert">Could not load session history. <button type="button" onClick={() => setRetry(n => n + 1)}>Retry</button></p>
      : selected ? <PastSession key={selected.session_id} record={selected} />
      : <p role="status">{records ? "No completed sessions on this date." : "Loading session history…"}</p>}
  </section>;
}
