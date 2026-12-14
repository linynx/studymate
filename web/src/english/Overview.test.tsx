import { expect, test } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { Snapshot } from "../api/types";
import { activityLabel, elapsedClock, SessionSummary } from "./Overview";

test("an estimated pause can coexist with a running timer",()=>{
  const html=renderToStaticMarkup(<SessionSummary snap={{phase:"active",session_id:"test",mode:"baseline",note:null,profile_version:null,pending_probes:[],slots:{},state:{continuous_ms:1059999,goal_ms:1200000,state:"pause",suggestions_emitted:0}} as Snapshot}/>);
  expect(html).toContain("17:40");
  expect(html).toContain("Pause");
  expect(html).toContain("20:00");
  expect(html).not.toContain("Timer paused");
  expect(html).not.toMatch(/\p{Script=Han}/u);
});

test("unknown observations cannot be displayed as study",()=>{
  expect(activityLabel({state:"unknown"})).toBe("Unknown");
  expect(activityLabel({state:"constructor"})).toBe("Unknown");
  expect(elapsedClock(undefined)).toBe("—");
  expect(elapsedClock(0)).toBe("00:00");
  expect(elapsedClock(3600000)).toBe("60:00");
});
