import { describe, expect, it } from "vitest";
import type { Task, TaskState } from "@/shared/api/types";
import {
  TAB_STATES,
  aggregateBytesPerSec,
  allTasks,
  countInFlight,
  countsByTab,
  effectivePolicy,
  effectiveWriteSubs,
  progressRatio,
  selectedTasks,
  tasksForTab,
} from "./selectors";

let sequence = 0;

function makeTask(overrides: Partial<Task> = {}): Task {
  sequence += 1;
  const stamp = `2026-08-12T00:00:${String(sequence).padStart(2, "0")}Z`;
  return {
    id: `t${sequence}`,
    state: "PARSED",
    platform: "instagram",
    postId: `P${sequence}`,
    canonicalUrl: `https://www.instagram.com/p/P${sequence}/`,
    sourceUrl: `https://www.instagram.com/p/P${sequence}/`,
    hintIndex: null,
    author: null,
    title: null,
    policy: null,
    policyPinned: false,
    writeSubs: null,
    writeSubsPinned: false,
    variants: [],
    chosen: null,
    selected: true,
    selectedIndices: null,
    expiresAt: null,
    progress: {
      bytesDone: 0,
      bytesTotal: null,
      bytesPerSec: 0,
      etaSeconds: null,
      itemsDone: 0,
      itemsTotal: null,
    },
    outputDir: null,
    partPath: null,
    pathDegradation: "L0",
    errorCode: null,
    createdAt: stamp,
    updatedAt: stamp,
    completedAt: null,
    ...overrides,
  };
}

const byId = (tasks: Task[]) => Object.fromEntries(tasks.map((task) => [task.id, task]));

const ALL_STATES: TaskState[] = [
  "PARSED",
  "PROBING",
  "READY",
  "DOWNLOADING",
  "PAUSED",
  "EXPIRED",
  "COMPLETED",
  "FAILED",
  "CANCELLED",
];

describe("ordering", () => {
  it("orders by creation time, not by insertion into the map", () => {
    const older = makeTask({ id: "old", createdAt: "2026-08-01T00:00:00Z" });
    const newer = makeTask({ id: "new", createdAt: "2026-08-09T00:00:00Z" });
    expect(allTasks({ new: newer, old: older }).map((t) => t.id)).toEqual(["old", "new"]);
  });
});

describe("tab filtering", () => {
  it("assigns every task state to exactly one tab", () => {
    const assignments = ALL_STATES.map((state) => ({
      state,
      tabs: (Object.keys(TAB_STATES) as (keyof typeof TAB_STATES)[]).filter((tab) =>
        TAB_STATES[tab].includes(state),
      ),
    }));
    for (const { state, tabs } of assignments) {
      expect(tabs, `${state} lands in ${tabs.length} tabs`).toHaveLength(1);
    }
  });

  it("the all tab holds everything", () => {
    const tasks = byId(ALL_STATES.map((state) => makeTask({ state })));
    expect(tasksForTab(tasks, "all")).toHaveLength(ALL_STATES.length);
  });

  it("counts add up to the total", () => {
    const tasks = byId(ALL_STATES.map((state) => makeTask({ state })));
    const counts = countsByTab(tasks);
    expect(counts.downloading + counts.pending + counts.completed + counts.failed).toBe(counts.all);
  });

  it("puts a probing task in the in-progress tab, not pending", () => {
    const tasks = byId([makeTask({ state: "PROBING" })]);
    expect(tasksForTab(tasks, "downloading")).toHaveLength(1);
    expect(tasksForTab(tasks, "pending")).toHaveLength(0);
  });
});

describe("selection", () => {
  it("returns only selected rows", () => {
    const tasks = byId([makeTask({ selected: true }), makeTask({ selected: false })]);
    expect(selectedTasks(tasks)).toHaveLength(1);
  });
});

describe("countInFlight", () => {
  it("counts every non-terminal state, which is what the confirm box must name", () => {
    const live = ["PARSED", "PROBING", "READY", "DOWNLOADING", "PAUSED", "EXPIRED"] as TaskState[];
    expect(countInFlight(live.map((state) => makeTask({ state })))).toBe(live.length);
  });

  it("counts no terminal state", () => {
    const terminal = ["COMPLETED", "FAILED", "CANCELLED"] as TaskState[];
    expect(countInFlight(terminal.map((state) => makeTask({ state })))).toBe(0);
  });
});

describe("effectivePolicy", () => {
  it("inherits the global policy when the row has none", () => {
    expect(effectivePolicy(makeTask({ policy: null }), "best")).toBe("best");
  });

  it("keeps a row override even when the global policy differs", () => {
    const pinned = makeTask({ policy: "max-height:720", policyPinned: true });
    expect(effectivePolicy(pinned, "smallest")).toBe("max-height:720");
  });
});

describe("effectiveWriteSubs", () => {
  it("inherits the global setting when the row has none", () => {
    expect(effectiveWriteSubs(makeTask({ writeSubs: null }), true)).toBe(true);
  });

  it("keeps a row override even when the global setting differs", () => {
    const pinned = makeTask({ writeSubs: false, writeSubsPinned: true });
    expect(effectiveWriteSubs(pinned, true)).toBe(false);
  });
});

describe("aggregateBytesPerSec", () => {
  it("sums only tasks that are actually transferring", () => {
    const tasks = byId([
      makeTask({ state: "DOWNLOADING", progress: { ...makeTask().progress, bytesPerSec: 1000 } }),
      makeTask({ state: "DOWNLOADING", progress: { ...makeTask().progress, bytesPerSec: 500 } }),
      // A paused row keeps its last speed reading; it must not be counted.
      makeTask({ state: "PAUSED", progress: { ...makeTask().progress, bytesPerSec: 9999 } }),
    ]);
    expect(aggregateBytesPerSec(tasks)).toBe(1500);
  });
});

describe("progressRatio", () => {
  it("prefers bytes when the total is known", () => {
    const task = makeTask({
      progress: { ...makeTask().progress, bytesDone: 50, bytesTotal: 200 },
    });
    expect(progressRatio(task)).toBeCloseTo(0.25);
  });

  it("falls back to item counts for a carousel with no byte total", () => {
    const task = makeTask({
      progress: { ...makeTask().progress, itemsDone: 3, itemsTotal: 12 },
    });
    expect(progressRatio(task)).toBeCloseTo(0.25);
  });

  it("returns null when nothing is known, so the bar renders indeterminate", () => {
    expect(progressRatio(makeTask())).toBeNull();
  });

  it("does not divide by a zero total", () => {
    const task = makeTask({ progress: { ...makeTask().progress, bytesDone: 5, bytesTotal: 0 } });
    expect(progressRatio(task)).toBeNull();
  });
});
