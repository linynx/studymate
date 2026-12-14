import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { ProfileEntry } from "../api/types";
import { adaptVersions } from "../lib/decisionModel";
import { ModelMemory, ProfileEntries } from "./ProfileMemory";

describe("English profile and model views", () => {
  it("renders the English field and keeps the original and evidence accessible", () => {
    const entry: ProfileEntry = {
      entry_id: "pref1", text: "Original <note>", text_en: "Translated note", source: "user",
      sample_count: 1, evidence: ["note:1"], category: "preference", status: "watching",
      created_ms: 1800000000000, updated_ms: 1800000000000,
    };
    const html = renderToStaticMarkup(<ProfileEntries entries={[entry]} />);
    expect(html).toContain("Translated note");
    expect(html).toContain("Original &lt;note&gt;");
    expect(html).toContain("Under review");
    expect(html).toContain("note:1");
    expect(renderToStaticMarkup(<ProfileEntries entries={[{ ...entry, text_en: "  " }]} />)).toContain("Original &lt;note&gt;");
  });

  it("makes absent records and rules explicit", () => {
    expect(renderToStaticMarkup(<ProfileEntries entries={[]} />)).toContain("No profile entries");
    const rules = adaptVersions({ current_version: null, versions: [] })!;
    expect(renderToStaticMarkup(<ModelMemory versions={rules} />)).toContain("Rules are in use");
  });

  it("keeps a past review distinct from the active version after a rollback", () => {
    const prior = { log_loss: 0.12, false_interruptions: 2, agreements: 3, labels: 5 };
    const versions = adaptVersions({
      current_version: "mvp+p1",
      versions: [
        { version: "mvp" },
        { version: "mvp+p1", kind: "linear", before: prior, after: { ...prior, false_interruptions: 1 } },
        { version: "mvp+p2", kind: "tree" },
      ],
      last_update: { previous_version: "mvp+p1", current_version: "mvp+p2", new_labels: 2, created_ms: 1800000000000 },
    })!;
    const html = renderToStaticMarkup(<ModelMemory versions={versions} />);
    expect(html).toContain("Linear adapter · mvp+p1");
    expect(html).toContain("false interruptions went from 2 to 1");
    expect(html).toContain("Switched from mvp+p1 to mvp+p2.");
    expect(html).not.toMatch(/\p{Script=Han}/u);
  });
});
