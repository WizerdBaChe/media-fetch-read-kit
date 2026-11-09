import { describe, expect, it } from "vitest";
import { ERROR_PRESENTATION, hintOrCost, presentError } from "./errors";

/**
 * PSM §11's governing rule: no row may end in a state with neither a recovery
 * action nor an explanation. These tests are that rule, mechanised.
 */
describe("error presentation", () => {
  it("gives every mapped code a non-empty label", () => {
    for (const [code, presentation] of Object.entries(ERROR_PRESENTATION)) {
      expect(presentation.label, `${code} has no label`).not.toBe("");
    }
  });

  it("never leaves a row with no recovery AND no explanation", () => {
    for (const [code, presentation] of Object.entries(ERROR_PRESENTATION)) {
      const hasWayOut = presentation.recovery !== "none" || Boolean(presentation.hint);
      const isInformational = presentation.recovery === "none";
      expect(
        hasWayOut || (isInformational && presentation.label.length > 0),
        `${code} is a dead end`,
      ).toBe(true);
    }
  });

  it("covers every code in the §11 table", () => {
    for (const code of [
      "unsupported_url",
      "upstream_structure_change",
      "link_expired",
      "budget_exhausted",
      "dependency_missing",
      "media_transfer_failed",
      "path_too_long",
      "chrome_default_profile",
      "forbidden_host",
      "cross_origin_denied",
    ]) {
      expect(ERROR_PRESENTATION[code], `${code} missing`).toBeDefined();
    }
  });

  it("explains an unrecognized code instead of rendering blank", () => {
    const presentation = presentError("something_new_from_the_backend");
    expect(presentation.label).toContain("something_new_from_the_backend");
    expect(presentation.recovery).toBe("retry");
  });

  it("handles a null errorCode", () => {
    expect(presentError(null).label).toBe("未知錯誤");
  });
});

/**
 * A cost is not a hint (UX walkthrough F6, and tours.ts's own rule 3
 * 「說出代價」).
 *
 * 「重新分析會消耗 1 個配額單位」 was written into `hint` because that was the
 * field that existed, and `hint` is rendered into a `title` -- so the one
 * fact a person needs BEFORE pressing 重新分析 was reachable only by hovering
 * a mouse over the row. The separation is enforced here rather than
 * remembered, because the way it was lost the first time was by writing the
 * sentence in the field that happened to be there.
 */
describe("a cost is declared as a cost", () => {
  const NAMES_A_COST = /配額|消耗|扣除/;

  it("has at least one, so the rule below is not vacuous", () => {
    // The instrument, before the reading. A table with no costs in it would
    // pass the next test whatever anyone wrote.
    const costs = Object.values(ERROR_PRESENTATION).filter((row) => row.cost);
    expect(costs.length).toBeGreaterThan(0);
    expect(costs.every((row) => NAMES_A_COST.test(row.cost ?? ""))).toBe(true);
  });

  it("keeps every cost out of the hint, where only a mouse could read it", () => {
    const buried = Object.entries(ERROR_PRESENTATION)
      .filter(([, row]) => row.hint && NAMES_A_COST.test(row.hint))
      .map(([code]) => code);
    expect(
      buried,
      "these name a cost in `hint`, which is rendered as a title: move it to `cost`",
    ).toEqual([]);
  });

  it("still gives a one-line surface something to say", () => {
    // A workspace that shows a failure as one line must not be the surface
    // that drops the sentence entirely when it moved fields.
    expect(hintOrCost(ERROR_PRESENTATION.link_expired!)).toContain("配額");
    expect(hintOrCost(ERROR_PRESENTATION.no_media_in_post!)).toContain("貼文");
    expect(hintOrCost({ label: "x", recovery: "none" })).toBeUndefined();
  });
});
