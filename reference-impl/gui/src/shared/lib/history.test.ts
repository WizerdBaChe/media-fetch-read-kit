/**
 * One step back, and exactly one.
 *
 * The rule under test is the user's ruling: 「只要保留一個上一次動作快照」. The
 * failures it has to prevent are on both sides -- a stack that grows without
 * bound, and a slot that quietly keeps a stale screen after it has been used.
 */

import { describe, expect, it } from "vitest";
import { back, go, replace, start } from "./history";

type View = { kind: string };

const queue: View = { kind: "queue" };
const brief: View = { kind: "brief" };
const stack: View = { kind: "quotestack" };

describe("start", () => {
  it("has nowhere to go back to", () => {
    expect(start(queue)).toEqual({ view: queue, previous: null });
  });
});

describe("go", () => {
  it("remembers the screen being left, with what it was holding", () => {
    const state = go(start(queue), brief, { view: queue, label: "佇列" });
    expect(state.view).toBe(brief);
    expect(state.previous).toEqual({ view: queue, label: "佇列" });
  });

  it("keeps ONE slot: the third screen forgets the first", () => {
    let state = go(start(queue), brief, { view: queue, label: "佇列" });
    state = go(state, stack, { view: brief, label: "貼文解說" });

    expect(state.previous?.label).toBe("貼文解說");
    expect(state.previous?.view).toBe(brief);
  });
});

describe("back", () => {
  it("returns to the remembered view", () => {
    const state = back(go(start(queue), brief, { view: queue, label: "佇列" }));
    expect(state.view).toBe(queue);
  });

  it("empties the slot, so 上一步 is not a toggle between two screens", () => {
    const state = back(go(start(queue), brief, { view: queue, label: "佇列" }));
    expect(state.previous).toBeNull();
  });

  it("is a no-op with nothing remembered, rather than an error", () => {
    const nothing = start(queue);
    expect(back(nothing)).toBe(nothing);
  });

  it("brings the state back, not just the kind of screen", () => {
    const held = { kind: "brief", restore: { lines: 158 } };
    const state = back(go(start(held), stack, { view: held, label: "貼文解說" }));
    expect(state.view).toBe(held);
  });
});

describe("replace", () => {
  it("changes the screen without spending the slot", () => {
    const state = replace(
      go(start(queue), brief, { view: queue, label: "佇列" }),
      stack,
    );
    expect(state.view).toBe(stack);
    expect(state.previous?.label).toBe("佇列");
  });
});
