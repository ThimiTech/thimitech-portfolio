import type { RunEvent } from "./ai";

/** A session transcript as people read it: each tool call paired with its output ("a step"), runs of steps folded
 *  into one block, everything else (Claude's words, messages, questions, results) as is. Pure: tested in node. */
export interface Step {
  key: string;
  tool: RunEvent | null;
  result: RunEvent | null;
}
export type Item = { type: "event"; key: string; event: RunEvent } | { type: "steps"; key: string; steps: Step[] };
export type Filter = "all" | "talk" | "tools" | "problems";

const TALK = new Set(["prompt", "message", "text", "question", "result", "error", "status"]);

export function stepFailed(s: Step): boolean {
  return !!s.result?.data.is_error;
}

export function group(events: RunEvent[]): Item[] {
  const items: Item[] = [];
  const byToolId = new Map<string, Step>();
  let run: Step[] | null = null;
  for (const e of events) {
    if (e.kind === "tool" || e.kind === "tool_result") {
      const toolId = (e.data as { id?: string }).id;
      if (e.kind === "tool_result" && toolId && byToolId.has(toolId)) {
        byToolId.get(toolId)!.result = e;
        continue;
      }
      const step: Step = e.kind === "tool" ? { key: `s${e.id}`, tool: e, result: null } : { key: `s${e.id}`, tool: null, result: e };
      if (e.kind === "tool" && toolId) byToolId.set(toolId, step);
      if (!run) {
        run = [];
        items.push({ type: "steps", key: `g${e.id}`, steps: run });
      }
      run.push(step);
      continue;
    }
    run = null;
    items.push({ type: "event", key: `e${e.id}`, event: e });
  }
  return items;
}

export function filterItems(items: Item[], filter: Filter): Item[] {
  if (filter === "all") return items;
  if (filter === "talk") return items.filter((i) => i.type === "event" && TALK.has(i.event.kind));
  if (filter === "tools") return items.filter((i) => i.type === "steps");
  return items
    .map((i): Item | null => {
      if (i.type === "steps") {
        const bad = i.steps.filter(stepFailed);
        return bad.length ? { ...i, steps: bad } : null;
      }
      const e = i.event;
      return e.kind === "error" || e.kind === "question" || (e.kind === "result" && e.data.is_error) ? i : null;
    })
    .filter((i): i is Item => i !== null);
}

/** The tool call still waiting for its output: what Claude is doing right now. */
export function current(items: Item[]): Step | null {
  for (let i = items.length - 1; i >= 0; i--) {
    const it = items[i]!;
    if (it.type === "event") return null;
    const last = it.steps[it.steps.length - 1];
    return last && last.tool && !last.result ? last : null;
  }
  return null;
}

export function counts(items: Item[]) {
  const steps = items.flatMap((i) => (i.type === "steps" ? i.steps : []));
  return {
    talk: items.filter((i) => i.type === "event" && TALK.has(i.event.kind)).length,
    tools: steps.length,
    problems: steps.filter(stepFailed).length + items.filter((i) => i.type === "event" && (i.event.kind === "error" || (i.event.kind === "result" && i.event.data.is_error))).length,
  };
}
