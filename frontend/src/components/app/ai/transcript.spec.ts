import { describe, expect, it } from "vitest";
import type { RunEvent } from "./ai";
import { counts, current, filterItems, group } from "./transcript";

let n = 0;
const ev = (kind: RunEvent["kind"], data: RunEvent["data"] & { id?: string } = {}, text = ""): RunEvent =>
  ({ id: ++n, kind, text, data, author_name: null, delivered: true, created_at: "2026-12-02T10:00:00Z" }) as RunEvent;

describe("session transcript", () => {
  it("pairs each tool call with its output and folds runs of steps", () => {
    const events = [
      ev("prompt", {}, "Do it"),
      ev("text", {}, "Looking"),
      ev("tool", { name: "Read", id: "a" }),
      ev("tool", { name: "Bash", id: "b" }),
      ev("tool_result", { id: "a" }),
      ev("tool_result", { id: "b", is_error: true }),
      ev("text", {}, "Fixed"),
    ];
    const items = group(events);
    expect(items.map((i) => i.type)).toEqual(["event", "event", "steps", "event"]);
    const steps = items[2]!.type === "steps" ? items[2]!.steps : [];
    expect(steps.map((s) => [s.tool?.data.name, s.result?.data.is_error ?? false])).toEqual([["Read", false], ["Bash", true]]);
    expect(counts(items)).toEqual({ talk: 3, tools: 2, problems: 1 });
  });

  it("filters to problems only, keeping just the failed steps", () => {
    const items = group([ev("tool", { name: "Read", id: "x" }), ev("tool_result", { id: "x" }),
      ev("tool", { name: "Bash", id: "y" }), ev("tool_result", { id: "y", is_error: true }), ev("error", {}, "boom")]);
    const bad = filterItems(items, "problems");
    expect(bad).toHaveLength(2);
    expect(bad[0]!.type === "steps" && bad[0]!.steps.map((s) => s.tool?.data.name)).toEqual(["Bash"]);
    expect(filterItems(items, "talk").map((i) => i.type)).toEqual(["event"]);
  });

  it("knows what is running now", () => {
    const running = group([ev("text", {}, "Testing"), ev("tool", { name: "Bash", id: "t" }, "npm test")]);
    expect(current(running)?.tool?.text).toBe("npm test");
    expect(current(group([ev("tool", { name: "Bash", id: "u" }), ev("tool_result", { id: "u" })]))).toBeNull();
    expect(current(group([ev("tool", { name: "Bash", id: "v" }), ev("text", {}, "done")]))).toBeNull();
  });

  it("keeps an orphan output as its own step", () => {
    const items = group([ev("tool_result", { id: "missing" })]);
    expect(items[0]!.type === "steps" && items[0]!.steps[0]!.tool).toBeNull();
  });
});
