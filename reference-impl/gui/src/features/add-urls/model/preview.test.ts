import { describe, expect, it } from "vitest";
import type { ParseReport, ParseResult } from "@/shared/api/types";
import { foundNothing, inlineNote, needsConfirmation, summarizeReport } from "./preview";

const EMPTY: ParseReport = {
  glued: 0,
  extracted: 0,
  trackingStripped: [],
  duplicatesInBatch: 0,
  alreadyInQueue: 0,
  unrecognized: [],
};

const item = (postId: string) =>
  ({
    platform: "instagram",
    postId,
    canonicalUrl: `https://www.instagram.com/p/${postId}/`,
    sourceUrl: `https://www.instagram.com/p/${postId}/`,
    hintIndex: null,
  }) as ParseResult["items"][number];

const result = (items: string[], report: Partial<ParseReport> = {}): ParseResult => ({
  items: items.map(item),
  report: { ...EMPTY, ...report },
});

describe("needsConfirmation", () => {
  it("does not interrupt the common case: one clean link", () => {
    expect(needsConfirmation(result(["ABC"]))).toBe(false);
  });

  it("does not interrupt for cosmetic cleanup on a single link", () => {
    // The IG share button always appends ?igsh=. A dialog every time would
    // turn the app's most frequent action into two clicks.
    expect(needsConfirmation(result(["ABC"], { trackingStripped: ["igsh"], extracted: 1 }))).toBe(
      false,
    );
  });

  it("confirms when there is more than one result", () => {
    expect(needsConfirmation(result(["ABC", "DEF"]))).toBe(true);
  });

  it("confirms when something was not understood", () => {
    expect(needsConfirmation(result(["ABC"], { unrecognized: ["nonsense"] }))).toBe(true);
  });

  it("confirms when something was merged as a duplicate", () => {
    expect(needsConfirmation(result(["ABC"], { duplicatesInBatch: 1 }))).toBe(true);
  });

  it("confirms when something is already queued", () => {
    expect(needsConfirmation(result(["ABC"], { alreadyInQueue: 1 }))).toBe(true);
  });

  it("confirms when nothing usable was found at all", () => {
    expect(needsConfirmation(result([], { unrecognized: ["just some text"] }))).toBe(true);
  });
});

describe("summarizeReport", () => {
  it("names the stripped parameters, not just their count (INV-7)", () => {
    const lines = summarizeReport({ ...EMPTY, trackingStripped: ["igsh", "utm_source"] });
    expect(lines.join(" ")).toContain("igsh");
    expect(lines.join(" ")).toContain("utm_source");
  });

  it("reports glued and extracted separately", () => {
    const lines = summarizeReport({ ...EMPTY, glued: 2, extracted: 1 });
    expect(lines[0]).toContain("2");
    expect(lines[1]).toContain("1");
  });

  it("says nothing when nothing changed", () => {
    expect(summarizeReport(EMPTY)).toEqual([]);
  });

  it("covers every reportable field, so no change can go unmentioned", () => {
    const lines = summarizeReport({
      glued: 1,
      extracted: 1,
      trackingStripped: ["igsh"],
      duplicatesInBatch: 1,
      alreadyInQueue: 1,
      unrecognized: [],
    });
    expect(lines).toHaveLength(5);
  });
});

describe("inlineNote", () => {
  it("reports cosmetic cleanup on the fast path (INV-7 still holds)", () => {
    expect(inlineNote(result(["ABC"], { trackingStripped: ["igsh"] }))).toContain("igsh");
  });

  it("is empty when the dialog will show the report instead", () => {
    expect(inlineNote(result(["ABC", "DEF"], { glued: 1 }))).toBe("");
  });

  it("is empty when nothing changed", () => {
    expect(inlineNote(result(["ABC"]))).toBe("");
  });
});

describe("foundNothing", () => {
  it("is true when no item was produced", () => {
    expect(foundNothing(result([], { unrecognized: ["text"] }))).toBe(true);
  });

  it("is false when at least one item was produced", () => {
    expect(foundNothing(result(["ABC"], { unrecognized: ["leftover"] }))).toBe(false);
  });
});
