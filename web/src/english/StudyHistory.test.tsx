import { describe, it, expect } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { SessionRecord } from "../api/types";
import { PastSession } from "./StudyHistory";

const start = Date.UTC(2026, 11, 14, 14);
const example: SessionRecord = {
  session_id: "history-example", started_ms: start, ended_ms: start + 1_320_000,
  timezone: "America/New_York", data_origin: "simulated", contains_simulated_data: true,
  goal_minutes: 20, note: "Review <lecture>", mode: "baseline",
  time: { effective_ms: 1_200_000, break_count: 1, break_ms: 120_000, state_changes: 6,
    state_proportions: { engaged: 0.85, pause: 0.06, away: 0.03, unknown: 0.06 } },
  environment: { co2_mean_ppm: 867, co2_peak_ppm: 1000, co2_change_ppm: 189, missing_ms: 0,
    temperature_range_c: null, humidity_range_pct: null },
  decisions: [], quality: { online_proportions: {}, invalid_counts: {}, unmapped_counts: {} },
  config_version: "cfg", profile_version: "profile", summary: null, probes: [], profile_proposals: [],
};

describe("English session history", () => {
  it("separates active time, breaks, and activity estimates in the recorded time zone", () => {
    const view = renderToStaticMarkup(<PastSession record={example} />);
    for (const text of ["09:00 – 09:22", "20 min", "1 break", "2 min", "85%", "867 ppm", "1,000 ppm",
      "Simulated", "Baseline · log only", "Review &lt;lecture&gt;", "No decisions recorded"]) {
      expect(view).toContain(text);
    }
    expect(view).not.toMatch(/\p{Script=Han}/u);
  });

  it("labels replay and mixed inputs without implying a live trial", () => {
    const view = renderToStaticMarkup(<PastSession record={{ ...example, data_origin: "mixed",
      contains_replay_data: true, config_profile: "demo", time: { ...example.time, effective_ms: 0 },
      environment: { ...example.environment, co2_mean_ppm: null, co2_peak_ppm: null } }} />);
    expect(view).toContain("No activity estimate");
    expect(view).toContain("Replay");
    expect(view).toContain("Mixed sources");
    expect(view).toContain("Demo");
    expect(view).not.toContain("0 ppm");
  });

  it("uses recorded decision fields instead of the server's localized description", () => {
    const view = renderToStaticMarkup(<PastSession record={{ ...example, decisions: [{
      decision_id: "d", session_id: example.session_id, ts_ms: start + 135_000, mode: "baseline",
      action: "silent", variant: null, rule: "pause_too_short", hard_rule: "pause_too_short", score: null,
      candidate: "entered_pause", benefit: null, acceptance_probability: null, config_version: "cfg",
      snapshot: {}, reason: "UNTRANSLATED", emitted: false, contains_simulated_data: true,
    }] }} />);
    expect(view).toContain("09:02:15");
    expect(view).not.toContain("UNTRANSLATED");
    expect(view).toContain("Pause shorter than 10 seconds");
    expect(view).toContain("Log only");
  });

  it("displays a saved English summary only when available", () => {
    const record: SessionRecord = { ...example, summary: {
      session_id: example.session_id, created_ms: example.ended_ms, effective_ms: example.time.effective_ms,
      statistics: { time: example.time, environment: example.environment },
      summary: "UNTRANSLATED", summary_en: "No suggestions.", method: "template",
      error: null, model_elapsed_ms: null, contains_simulated_data: true,
    } };
    expect(renderToStaticMarkup(<PastSession record={record} />)).toContain("No suggestions.");
    delete record.summary!.summary_en;
    const older = renderToStaticMarkup(<PastSession record={record} />);
    expect(older).not.toContain("UNTRANSLATED");
    expect(older).not.toContain("Session summary");
  });
});
