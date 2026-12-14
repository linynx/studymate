import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { DecisionRecord } from "../api/types";
import type { Reading } from "../lib/sensors";
import { Signals, Decisions, co2Series, decisionReason, actionText, feedbackText, deliveryText } from "./Signals";

const sample = (ts: number, co2: number | null, origin: Reading["origin"] = "simulated"): Reading => ({
  ts, co2, id: String(ts), temperature: null, humidity: null, origin,
});

const decision: DecisionRecord = {
  decision_id: "d1", session_id: "current", action: "silent", ts_ms: 2000, mode: "baseline",
  variant: null, candidate: "entered_pause", score: null, rule: null, hard_rule: "pause_too_short",
  backend: "xgboost", benefit: null, acceptance_probability: null, config_version: "1", snapshot: {},
  reason: "\u539f\u56e0", emitted: false, contains_simulated_data: true,
};

const store = {
  health: { value: { valid_seconds: 120 } },
  devices: { state: { entries: {}, offline: {} } },
  readings: [sample(500, 611), sample(1500, 622), sample(1600, 633, "real"), sample(1900, 644)],
  snapshot: { value: {
    session_id: "current", started_ms: 1000, slots: { environment: { source: "simulated" } },
    state: { environment_available: true, co2_ppm: 644, humidity_pct: 45.1, temperature_c: 20.5 },
  } },
  decisions: { value: [decision, { ...decision, session_id: "past", action: "selfcheck" }] },
};
vi.mock("../store", () => ({ useNow: () => 3000, useStore: () => store }));

describe("English live dashboard", () => {
  it("renders current-session readings from the selected source", () => {
    const view = renderToStaticMarkup(<Signals />);
    for (const text of ["Simulated", "20.5", "45.1", "622 ppm", "644 ppm"]) expect(view).toContain(text);
    expect(view).not.toMatch(/611 ppm|633 ppm|NaN|\p{Script=Han}/u);
  });

  it("breaks the line at missing measurements, recorded outages and stale intervals", () => {
    const { lines, gaps } = co2Series([
      sample(0, 600), sample(1000, 601), sample(2000, null), sample(3000, 603),
      sample(4000, 604), sample(5000, 605), sample(12000, 606),
    ], [0, 12000], [{ from: 3500, to: 5000 }], 3000);
    expect(lines.map(line => line.map(p => p.ppm))).toEqual([[600, 601], [603], [605], [606]]);
    expect(gaps.map(g => g.kind)).toEqual(["offline", "missing"]);
  });

  it("keeps hard rules distinct from inference and excludes other sessions and raw text", () => {
    const view = renderToStaticMarkup(<Decisions />);
    expect(view).toContain("Rule · Pause shorter than 10 seconds");
    expect(view).toContain("Log only");
    expect(view).toContain("Simulated");
    expect(view).not.toMatch(/Check in|XGBoost|\p{Script=Han}/u);
    expect(decisionReason({ ...decision, hard_rule: null, probabilities: { silent: 0.8 } })).toBe("XGBoost prediction");
    expect(decisionReason({ ...decision, hard_rule: null })).toBe("No reason recorded");
  });

  it("separates feedback, requested channels and actual action receipts", () => {
    const row = { ...decision, mode: "active", action: "suggest_break", variant: "ventilate",
      emitted: true, feedback: "wait", delivered_outputs: ["display"] };
    expect(actionText(row)).toBe("Open a window");
    expect(feedbackText(row)).toBe("Not now");
    expect(deliveryText(row)).toBe("Sent to board · no receipt");
    const action = { action_id: "a", ts_ms: 2500, target: "oled", result: "ok" };
    const confirmed = { ...row, actions: [action] };
    expect(deliveryText(confirmed)).toBe("Action completed");
    const failed = { ...row, actions: [{ ...action, result: "error" }] };
    expect(deliveryText(failed)).toBe("No completed action");
  });
});
