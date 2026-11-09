import { describe, expect, it } from "vitest";
import type { Capabilities, Task, TaskState } from "@/shared/api/types";
import { ACTIONS_BY_STATE, canPause, canStart, rowActions } from "./actions";

/**
 * Mirrors the server's `queue.ACTIONS` map (audit A-1).
 *
 * This used to mirror the full 9×9 `LEGAL_TRANSITIONS` table, because the GUI
 * computed each button's target state. It no longer does — the server's
 * semantic endpoints decide. What still has to agree is which *intents* apply
 * in which state, which is a much smaller and more stable contract.
 *
 * If the server's ACTIONS map changes, this table must change with it, and
 * the tests below turn that into a failure rather than a wrong button.
 */
const SERVER_ACTIONS: Record<string, TaskState[]> = {
  probe: ["PARSED", "READY", "EXPIRED", "FAILED", "CANCELLED", "COMPLETED"],
  start: ["PARSED", "EXPIRED", "READY", "PAUSED"],
  pause: ["DOWNLOADING"],
  cancel: ["PARSED", "PROBING", "READY", "DOWNLOADING", "PAUSED", "EXPIRED", "FAILED"],
  retry: ["FAILED", "CANCELLED", "COMPLETED", "EXPIRED"],
};

const ALL_STATES = Object.keys(ACTIONS_BY_STATE) as TaskState[];
const ENABLED: Capabilities = { probe: true, download: true };
const FROZEN: Capabilities = { probe: false, download: false };

const taskInState = (state: TaskState) => ({ state }) as Task;

describe("ACTIONS_BY_STATE agrees with the server", () => {
  it.each(ALL_STATES)("lists exactly the intents the server accepts from %s", (state) => {
    const expected = Object.entries(SERVER_ACTIONS)
      .filter(([, states]) => states.includes(state))
      .map(([action]) => action)
      .sort();
    expect([...ACTIONS_BY_STATE[state]].sort()).toEqual(expected);
  });

  it("covers all nine states, so no state can be silently omitted", () => {
    expect(ALL_STATES).toHaveLength(9);
  });
});

describe("rowActions", () => {
  it.each(ALL_STATES)("only offers intents the server accepts from %s", (state) => {
    for (const action of rowActions(taskInState(state), ENABLED)) {
      expect(
        SERVER_ACTIONS[action.id],
        `${action.id} is not accepted from ${state}`,
      ).toContain(state);
    }
  });

  it.each(ALL_STATES)("always offers at least one control from %s", (state) => {
    expect(rowActions(taskInState(state), ENABLED).length).toBeGreaterThan(0);
  });

  it("disables rather than hides what this build cannot do", () => {
    const probe = rowActions(taskInState("PARSED"), FROZEN).find((a) => a.id === "probe");
    // Hiding it would read as "this app has no such feature".
    expect(probe).toBeDefined();
    expect(probe?.disabledReason).toBeTruthy();
  });

  it("leaves cancel available even when acquisition is frozen", () => {
    const cancel = rowActions(taskInState("PARSED"), FROZEN).find((a) => a.id === "cancel");
    expect(cancel?.disabledReason).toBeUndefined();
  });

  it("routes an expired row to a re-probe, per the O-5 ruling", () => {
    expect(rowActions(taskInState("EXPIRED"), ENABLED)[0]?.id).toBe("probe");
  });

  it("lets a completed row leave only through an explicit retry (INV-5)", () => {
    expect(rowActions(taskInState("COMPLETED"), ENABLED).map((a) => a.id)).toEqual(["retry"]);
  });

  it("never offers start on a row that is already downloading", () => {
    expect(rowActions(taskInState("DOWNLOADING"), ENABLED).map((a) => a.id)).not.toContain(
      "start",
    );
  });
});

describe("bulk eligibility", () => {
  it.each(["PARSED", "EXPIRED", "READY", "PAUSED"] as TaskState[])(
    "%s is startable",
    (state) => {
      expect(canStart(taskInState(state))).toBe(true);
    },
  );

  it.each(["PROBING", "DOWNLOADING", "COMPLETED", "FAILED", "CANCELLED"] as TaskState[])(
    "%s is not startable",
    (state) => {
      expect(canStart(taskInState(state))).toBe(false);
    },
  );

  it("only a downloading row is pausable", () => {
    expect(canPause(taskInState("DOWNLOADING"))).toBe(true);
    for (const state of ALL_STATES.filter((s) => s !== "DOWNLOADING")) {
      expect(canPause(taskInState(state))).toBe(false);
    }
  });
});
