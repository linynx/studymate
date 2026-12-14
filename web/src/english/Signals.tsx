import { useEffect, useId } from "react";
import type { DecisionRecord } from "../api/types";
import { chartGaps } from "../components/LineChart";
import { actionsForDecision } from "../lib/actions";
import { filterDecisions, isQuiet } from "../lib/decisions";
import { environmentSource, offlineGaps } from "../lib/devices";
import { outputAuditOf } from "../lib/outputs";
import { own } from "../lib/lookup";
import { currentEnvironment, inRange, readingsFor, type Reading } from "../lib/sensors";
import { shortTime } from "../lib/time";
import { useNow, useStore } from "../store";
import "./signals.css";

const actionNames = {
  silent: "Stay quiet", deferred: "Wait", selfcheck: "Check in", exploration: "Ask for feedback",
  short_rest: "Take a short break", ventilate: "Open a window", wrapup: "Wrap up",
  suggest_wrapup: "Wrap up", suggest_break: "Suggest a break",
};

const rules = {
  output_pending: "Another action is pending", board_retry: "Waiting to retry",
  person_stale: "No recent activity signal", not_in_pause: "No pause detected",
  pause_too_short: "Pause shorter than 10 seconds", same_pause: "Already prompted at this pause",
  suggestion_spacing: "Too soon after the last suggestion", session_limit: "Session limit reached",
  rejection_cooldown: "Recent decline", repeated_rejection_cooldown: "Repeated declines",
  selfcheck_limit: "Already prompted a self-check", no_goal: "No study goal",
  score_below_threshold: "Score below threshold", environment_missing: "No recent air reading",
  conversation_active: "Conversation in progress", active_exploration: "Uncertain recommendation",
  goal_engaged: "Goal reached during study", goal_away: "Goal reached while away",
  goal_unknown: "Goal reached with uncertain activity", state_engaged: "Studying",
  state_away: "Away from desk", state_unknown: "Uncertain activity", energy_check_pending: "Waiting for energy reply",
};

export function actionText(d: DecisionRecord): string {
  return own(actionNames, d.action === "suggest_break" ? d.variant : d.action)
    ?? own(actionNames, d.action) ?? "Other decision";
}

// Only structured fields are reliable across languages. An assigned backend alone
// is not evidence of inference: eligibility checks may have stopped it first.
export function decisionReason(d: DecisionRecord): string {
  const rule = d.hard_rule || d.rule;
  if (rule) return "Rule · " + (own(rules, rule) ?? "Policy check");
  if (d.probabilities && Object.keys(d.probabilities).length) {
    return d.backend === "xgboost" ? "XGBoost prediction" : "Model prediction";
  }
  return d.backend === "rules" || d.backend === "rule" ? "Rule-based decision" : "No reason recorded";
}

export function feedbackText(d: DecisionRecord): string {
  if (d.feedback === "accept") return "Accepted";
  if (d.feedback === "wait") return "Not now";
  if (d.feedback === "state") return "State reported";
  if (d.feedback_answered) return "Answered";
  return d.emitted && !isQuiet(d) ? "No reply" : "—";
}

export function deliveryText(d: DecisionRecord): string {
  if (d.mode === "baseline") return "Log only";
  // A channel listed in delivered_outputs can still fail. Check action receipts.
  const actions = actionsForDecision({ ...d }) ?? [];
  const completed = actions.filter(a => a.result === "ok").length;
  if (completed) return actions.length === 1 ? "Action completed" : completed + " of " + actions.length + " actions completed";
  if (actions.some(a => a.result === null)) return "Awaiting action result";
  if (actions.length) return "No completed action";
  const audit = outputAuditOf({ ...d });
  if (audit?.delivered.length) return "Sent to board · no receipt";
  if (audit?.suppressed.length) return "Output withheld";
  if (isQuiet(d) && !d.emitted) return "No prompt";
  return d.emitted ? "Output recorded" : "No confirmed output";
}

function Decision({ row }: { row: DecisionRecord }) {
  const evidence = [
    row.contains_simulated_data && "Simulated",
    row.contains_replay_data && "Replay",
    row.config_profile === "demo" && "Demo",
  ].filter(Boolean).join(" · ");
  const ppm = row.snapshot.co2_ppm;
  const feedback = feedbackText(row);
  return <details className="en-decision">
    <summary>
      <time dateTime={new Date(row.ts_ms).toISOString()}>{shortTime(row.ts_ms)}</time>
      <span><strong>{actionText(row)}{row.feedback_answered && feedback !== "—" && <em> · {feedback}</em>}</strong><small>{decisionReason(row)}</small></span>
    </summary>
    <div className="en-decision-facts">
      {evidence && <span>{evidence}</span>}
      <span>{deliveryText(row)}</span>
      {row.snapshot.environment_available === true && typeof ppm === "number" && <span>{ppm} ppm CO₂</span>}
      {feedback !== "—" && <span>Reply · {feedback}</span>}
    </div>
  </details>;
}

export function Decisions() {
  const { snapshot, decisions } = useStore();
  const sessionId = snapshot.value?.session_id ?? null;
  const rows = filterDecisions(decisions.value ?? [], { onlyActive: false, currentOnly: !!sessionId, sessionId });
  const simulated = rows.some(d => d.contains_simulated_data);
  const replay = rows.some(d => d.contains_replay_data);
  const demo = rows.some(d => d.config_profile === "demo");
  return <section id="decisions" className="en-panel" aria-labelledby="en-decision-title">
    <div className="en-signal-head">
      <h2 id="en-decision-title" className="en-heading">Decision log</h2>
      <span className="en-kicker">{sessionId ? "This session" : "Recent"}</span>
    </div>
    {decisions.error && <p className="en-signal-note" role="status">Could not refresh the log.</p>}
    {!rows.length && !decisions.error && <p className="en-signal-note">
      {decisions.loading ? "Loading decisions…" : "No decisions recorded yet."}</p>}
    {rows.slice(0, 3).map(row => <Decision key={row.decision_id} row={row} />)}
    {rows.length > 3 && <details className="en-older">
      <summary>Earlier decisions ({rows.length - 3})</summary>
      {rows.slice(3).map(row => <Decision key={row.decision_id} row={row} />)}
    </details>}
    {!!rows.length && <p className="en-signal-note">{[
      simulated && (rows.every(d => d.contains_simulated_data) ? "Simulated" : "Includes simulation"),
      replay && "Includes replay", demo && "Includes demo",
      rows.every(d => d.mode === "baseline") && "Log only",
      "Expand for details",
    ].filter(Boolean).join(" · ")}</p>}
  </section>;
}

type Range = [number, number];
type Outage = { from: number; to: number };

export function co2Series(readings: Reading[], range: Range, outages: Outage[], validity: number) {
  const gaps = chartGaps(readings, range, outages, validity);
  const lines: { ts: number; ppm: number }[][] = [];
  let previous: number | undefined;
  for (const reading of readings) {
    const { ts, co2 } = reading;
    if (co2 === null || outages.some(o => o.from <= ts && o.to > ts)) {
      previous = undefined;
      continue;
    }
    const prev = previous;
    if (prev === undefined || ts - prev > validity || gaps.some(g => g.from < ts && g.to > prev)) lines.push([]);
    lines[lines.length - 1].push({ ts, ppm: co2 });
    previous = ts;
  }
  return { lines, gaps };
}

function AirChart({ readings, range, outages, validity }: {
  readings: Reading[]; range: Range; outages: Outage[]; validity: number;
}) {
  const gradient = useId();
  const { lines, gaps } = co2Series(readings, range, outages, validity);
  const points = lines.flat();
  if (!points.length) return <p className="en-signal-note">No CO₂ samples for this session.</p>;
  const high = Math.ceil(Math.max(...points.map(p => p.ppm)) / 50) * 50;
  const low = Math.min(high - 100, Math.floor(Math.min(...points.map(p => p.ppm)) / 50) * 50);
  const x = (t: number) => (t - range[0]) / Math.max(1, range[1] - range[0]) * 500;
  const y = (ppm: number) => 5 + 90 * (high - ppm) / (high - low);
  const values = (p: { ts: number; ppm: number }) => x(p.ts).toFixed(2) + "," + y(p.ppm).toFixed(2);
  return <div className="en-air-chart">
    <div className="en-air-caption">CO₂ · ppm{gaps.length > 0 && <span>Shaded gaps · no data</span>}</div>
    <div className="en-air-axis">
      <div><span>{high}</span><span>{(high + low) / 2}</span><span>{low}</span></div>
      <svg role="img" aria-label={`Session CO₂ from ${points[0].ppm} to ${points[points.length - 1].ppm} ppm`}
        viewBox="0 0 500 100" preserveAspectRatio="none">
        <defs><linearGradient id={gradient} x1="0" y1="0" x2="0" y2="1">
          <stop stopColor="currentColor" stopOpacity=".19"/><stop offset="1" stopColor="currentColor" stopOpacity="0"/>
        </linearGradient></defs>
        {[5, 50, 95].map(row => <line key={row} x1="0" x2="500" y1={row} y2={row} stroke="var(--en-line)"/>)}
        {gaps.map((g, i) => <rect key={i} x={x(g.from)} width={x(g.to) - x(g.from)} height="100" fill="#ebece5"/>)}
        {lines.map(line => {
          const start = x(line[0].ts), end = x(line[line.length - 1].ts);
          const d = "M" + line.map(values).join("L");
          return <g key={line[0].ts}>
            <path fill={`url(#${gradient})`} d={d + "L" + end + ",100L" + start + ",100Z"}/>
            <path fill="none" d={d} stroke="currentColor" strokeWidth="2.5" vectorEffect="non-scaling-stroke"/>
            {(points.length < 48 ? line : line.slice(-1)).map(p =>
              <circle key={p.ts} cx={x(p.ts)} cy={y(p.ppm)} r={p === points[points.length - 1] ? 4.2 : 2.4} fill="currentColor">
                <title>{shortTime(p.ts) + " · " + p.ppm + " ppm"}</title>
              </circle>)}
          </g>;
        })}
      </svg>
      <footer><span>{shortTime(range[0])}</span><span>{shortTime(range[1])}</span></footer>
    </div>
  </div>;
}

export function Signals() {
  const { snapshot, health, devices, readings, loadEnvironment } = useStore();
  const now = useNow();
  const snap = snapshot.value;
  const start = snap?.session_id ? snap.started_ms : null;
  useEffect(() => { if (start != null) void loadEnvironment(start); }, [start, loadEnvironment]);
  const source = environmentSource(devices.state);
  const slot = snap?.slots.environment ?? health.value?.slots.environment;
  const origin = source.origin ?? (slot?.source === "simulated" || slot?.data_origin === "simulated"
    ? "simulated" : slot?.data_origin === "real" ? "real" : null);
  const env = currentEnvironment(snap?.state ?? {}, source.device?.status ?? null);
  const range: Range | null = start != null && start <= now ? [start, now] : null;
  const available = range ? readingsFor(inRange(readings, range), origin === "replay" ? null : origin) : [];
  const simulated = origin === "simulated" || available.some(r => r.origin === "simulated");
  const co2Flag = env.co2 === null ? null : snap?.state.co2_high ? "High" : snap?.state.co2_rising ? "Rising" : null;
  return <section id="air" className="en-panel" aria-labelledby="en-air-title">
    <div className="en-signal-head">
      <h2 id="en-air-title" className="en-heading">Room conditions</h2>
      {simulated && <span className="en-kicker">Simulated</span>}
      {origin === "replay" && <span className="en-kicker">Replay</span>}
    </div>
    <dl className="en-air-metrics">
      <div><dt>CO₂{co2Flag && <b> · {co2Flag}</b>}</dt><dd>{env.co2?.toFixed(0) ?? "—"} <small>ppm</small></dd></div>
      <div><dt>Temperature</dt><dd>{env.temperature?.toFixed(1) ?? "—"}<small> °C</small></dd></div>
      <div><dt>Humidity</dt><dd>{env.humidity?.toFixed(1) ?? "—"}<small> %</small></dd></div>
    </dl>
    {env.missing && <p className="en-signal-note">{env.missing === "offline" ? "Sensor offline." : "No current reading."}</p>}
    {range ? <AirChart readings={available} range={range} outages={offlineGaps(devices.state, source.deviceId, now)}
      validity={(health.value?.valid_seconds ?? 300) * 1000} /> :
      <p className="en-signal-note">The CO₂ chart starts with a study session.</p>}
  </section>;
}
