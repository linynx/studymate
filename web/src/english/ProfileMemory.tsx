import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { ProfileEntry } from "../api/types";
import { currentVersion, type ModelVersions } from "../lib/decisionModel";
import { hrefFor } from "../lib/route";
import { useModelVersions } from "../sections/DecisionModel";
import { useStore } from "../store";
import "./profile.css";

const status = { active: "Active", watching: "Under review", retired: "Retired" };
const source = { consolidation: "Session review", chat: "Conversation", user: "You" };
const date = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", year: "numeric" });

export function ProfileEntries({ entries }: { entries: ProfileEntry[] }) {
  if (!entries.length) return <p>No profile entries yet. Saved habits, preferences and facts will appear here.</p>;
  return <ul className="pm-list">{entries.map(entry => {
    const display = entry.text_en?.trim() || entry.text;
    return (
      <li key={entry.entry_id}>
        <div className="pm-entry">
          <strong dir="auto">{display}</strong>
          <span className="pm-state" data-status={entry.status}>{status[entry.status]}</span>
        </div>
        <p className="pm-meta">{source[entry.source]} · {entry.category} · Updated {date.format(entry.updated_ms)}</p>
        <details>
          <summary>Evidence ({entry.evidence.length})</summary>
          {display !== entry.text && <p dir="auto">Original entry · {entry.text}</p>}
          {entry.evidence.length
            ? <ul>{entry.evidence.map(id => <li key={id}><code>{id}</code></li>)}</ul>
            : <p>No evidence links recorded.</p>}
        </details>
      </li>
    );
  })}</ul>;
}

function modelName(kind?: string) {
  if (kind === "base") return "Base model";
  if (kind === "linear") return "Linear adapter";
  if (kind === "tree") return "Tree adapter";
  return "Decision model";
}

export function ModelMemory({ versions }: { versions: ModelVersions }) {
  if (versions.current === null) return <p>Rules are in use. No personal model is active.</p>;
  const current = currentVersion(versions);
  const last = versions.lastUpdate;
  const others = versions.versions.filter(item => item.version !== versions.current).reverse();
  return <>
    <div className="pm-entry">
      <strong>{modelName(current?.kind)} · {versions.current}</strong>
      <span className="pm-state" data-status="active">In use</span>
    </div>
    {current?.before && current.after && (
      <p className="pm-meta">On past feedback, false interruptions went from {current.before.falseInterruptions} to {current.after.falseInterruptions}.
        {" "}Weighted log loss went from {current.before.logLoss.toFixed(3)} to {current.after.logLoss.toFixed(3)}.</p>
    )}
    {last ? <p>Last review on {date.format(last.createdMs)} · {last.newLabels} new {last.newLabels === 1 ? "label" : "labels"}.{" "}
      {last.previous === last.current ? <>Kept {last.current}.</> : <>Switched from {last.previous} to {last.current}.</>}</p>
      : <p>There is no saved feedback review for this model yet.</p>}
    {others.length > 0 && (
      <details>
        <summary>Other versions ({others.length})</summary>
        <ul className="pm-list">{others.map(item => <li key={item.version}>
          <strong>{item.version}</strong> · {modelName(item.kind)}
          {item.createdMs !== null && <> · {date.format(item.createdMs)}</>}
        </li>)}</ul>
      </details>
    )}
  </>;
}

export function ProfileMemory() {
  const { recordVersion, health } = useStore();
  const model = useModelVersions();
  const [showModel, setShowModel] = useState(false);
  const [profile, setProfile] = useState<ProfileEntry[] | "error" | null>(null);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let active = true;
    setProfile(null);
    void api.profile().then(entries => {
      if (active) setProfile(entries);
    }).catch(() => { if (active) setProfile("error"); });
    return () => { active = false; };
  }, [recordVersion, health.value?.profile_version, reload]);

  return (
    <section id="memory" className="en-panel" aria-labelledby="pm-title">
      <div className="pm-top">
        <h2 className="en-heading" id="pm-title">Personal memory</h2>
        <div role="group" aria-label="Memory view" className="pm-switch">
          <button type="button" aria-pressed={!showModel} onClick={() => setShowModel(false)}>Profile</button>
          <button type="button" aria-pressed={showModel} onClick={() => setShowModel(true)}>Decision model</button>
        </div>
      </div>
      <div className="pm-body">
        {showModel ? <>
          {model.error && <p role="alert">{model.versions ? "Refresh failed. Showing the last saved view." : "Could not load model versions."}</p>}
          {model.versions ? <ModelMemory versions={model.versions} /> : !model.error && <p role="status">Loading model versions…</p>}
        </> : profile === "error" ? <p role="alert">Could not load the profile.</p>
          : profile ? <ProfileEntries entries={profile} /> : <p role="status">Loading profile…</p>}
      </div>
      <div className="pm-bottom">
        <a href={"./" + hrefFor("section:records")}>
          {showModel ? "Manage versions" : "Edit profile"} in the developer panel (Chinese) ↗
        </a>
        <button type="button" disabled={showModel ? model.loading : profile === null}
          onClick={() => showModel ? void model.load() : setReload(n => n + 1)}>Refresh</button>
      </div>
    </section>
  );
}
