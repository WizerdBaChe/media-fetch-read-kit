import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Task, TaskState } from "@/shared/api/types";
import { useConfigStore } from "@/entities/config/model/store";
import { useSessionStore } from "@/entities/session/model/store";
import { useTaskStore } from "@/entities/task/model/store";
import { QUEUE_COLUMNS } from "@/entities/task/model/columns";
import { QueueTable } from "./QueueTable";

vi.mock("@/shared/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/shared/api/client")>();
  return {
    ...actual,
    api: {
      patchTask: vi.fn(),
      selectMany: vi.fn(),
      transition: vi.fn(),
      remove: vi.fn(),
      listTasks: vi.fn(),
    },
  };
});

const { api } = await import("@/shared/api/client");

let sequence = 0;

function makeTask(overrides: Partial<Task> = {}): Task {
  sequence += 1;
  return {
    id: `t${sequence}`,
    state: "PARSED",
    platform: "instagram",
    postId: `P${sequence}`,
    canonicalUrl: `https://www.instagram.com/p/P${sequence}/`,
    sourceUrl: `https://www.instagram.com/p/P${sequence}/`,
    hintIndex: null,
    author: `author${sequence}`,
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
    createdAt: `2026-08-12T00:00:${String(sequence).padStart(2, "0")}Z`,
    updatedAt: `2026-08-12T00:00:${String(sequence).padStart(2, "0")}Z`,
    completedAt: null,
    ...overrides,
  };
}

function seed(tasks: Task[]) {
  useTaskStore.setState({
    tasks: Object.fromEntries(tasks.map((task) => [task.id, task])),
    loaded: true,
    lastError: null,
  });
}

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

beforeEach(() => {
  vi.clearAllMocks();
  seed([]);
  useConfigStore.setState({
    config: {
      schemaVersion: 1,
      outputRoot: "D:/output/MediaGrabbed",
      policy: "best",
      writeSubs: false,
      autoClearDays: 3,
    logRetentionDays: 3,
      chrome: { visible: false, executablePath: null, profileDir: null },
      serve: { host: "127.0.0.1", port: 47821 },
    },
    lastError: null,
  });
  useSessionStore.setState({
    capabilities: { probe: false, download: false },
    reachable: true,
    budgetWaits: {},
  });
});

describe("QueueTable", () => {
  it("renders a row for every task state without crashing", () => {
    seed(ALL_STATES.map((state) => makeTask({ state })));
    render(<QueueTable tab="all" />);
    expect(screen.getAllByRole("row")).toHaveLength(ALL_STATES.length + 1); // + header
  });

  it("tells the user the queue is empty rather than showing a bare table", () => {
    render(<QueueTable tab="all" />);
    expect(screen.getByText(/佇列是空的/)).toBeInTheDocument();
  });

  it("distinguishes an empty tab from an empty queue", () => {
    seed([makeTask({ state: "PARSED" })]);
    render(<QueueTable tab="completed" />);
    expect(screen.getByText("這個分頁沒有項目。")).toBeInTheDocument();
  });

  it("shows a loading state before the first fetch resolves", () => {
    useTaskStore.setState({ tasks: {}, loaded: false });
    render(<QueueTable tab="all" />);
    expect(screen.getByText("載入中…")).toBeInTheDocument();
  });

  it("marks an overridden row as 已自訂 so a global change cannot look lost (§7.4)", () => {
    const task = makeTask({ policy: "max-height:720", policyPinned: true });
    seed([task]);
    render(<QueueTable tab="all" />);
    expect(within(screen.getByTestId(`task-row-${task.id}`)).getByText("已自訂")).toBeInTheDocument();
  });

  it("shows the inherited policy on a row that was never overridden", () => {
    const task = makeTask();
    seed([task]);
    render(<QueueTable tab="all" />);
    expect(within(screen.getByTestId(`task-row-${task.id}`)).getByText("best")).toBeInTheDocument();
  });

  it("clears the override through the API when the row returns to 跟隨全域", async () => {
    const task = makeTask({ policy: "max-height:720", policyPinned: true });
    seed([task]);
    vi.mocked(api.patchTask).mockResolvedValue({ ...task, policy: null, policyPinned: false });

    render(<QueueTable tab="all" />);
    await userEvent.selectOptions(
      screen.getByLabelText(`${task.postId} 畫質`),
      "__inherit__",
    );

    expect(api.patchTask).toHaveBeenCalledWith(task.id, { clearPolicy: true });
  });

  it("pins a row when a specific quality is chosen", async () => {
    const task = makeTask();
    seed([task]);
    vi.mocked(api.patchTask).mockResolvedValue({
      ...task,
      policy: "smallest",
      policyPinned: true,
    });

    render(<QueueTable tab="all" />);
    await userEvent.selectOptions(screen.getByLabelText(`${task.postId} 畫質`), "smallest");

    expect(api.patchTask).toHaveBeenCalledWith(task.id, { policy: "smallest" });
  });

  it("shows a throttled row as waiting with a countdown, not as stuck", () => {
    const task = makeTask({ state: "READY" });
    seed([task]);
    useSessionStore.setState({ budgetWaits: { [task.id]: 192_000 } });

    render(<QueueTable tab="all" />);
    expect(screen.getByTestId("budget-wait").textContent).toContain("3:12");
  });

  it("explains a failed row instead of leaving it blank", () => {
    seed([makeTask({ state: "FAILED", errorCode: "media_transfer_failed" })]);
    render(<QueueTable tab="all" />);
    expect(screen.getByText(/下載失敗/)).toBeInTheDocument();
  });

  it("names an unmapped error code rather than rendering an empty cell", () => {
    seed([makeTask({ state: "FAILED", errorCode: "brand_new_code" })]);
    render(<QueueTable tab="all" />);
    expect(screen.getByText(/brand_new_code/)).toBeInTheDocument();
  });

  it("flags a row whose folder name had to be hashed (L1)", () => {
    seed([makeTask({ pathDegradation: "L1" })]);
    render(<QueueTable tab="all" />);
    expect(screen.getByText("資料夾名稱已縮短")).toBeInTheDocument();
  });

  it("says whose video a row holds when it is not the post's own (P-102)", () => {
    const url = "https://x.com/maker/status/1234567890000000002";
    seed([makeTask({ origins: [{ relation: "quoted", url, author: "The Maker" }] })]);
    render(<QueueTable tab="all" />);
    const note = screen.getByTestId("task-origin");
    expect(note).toHaveTextContent("出自 @maker（引用）");
    expect(note).toHaveAttribute("title", expect.stringContaining(url));
  });

  it("keeps one note for a row with files from several places", () => {
    const at = (name: string) => `https://x.com/${name}/status/21`;
    const origins = ["first", "second"].map((name) => ({
      relation: "reused" as const,
      url: at(name),
      author: null,
    }));
    seed([makeTask({ origins })]);
    render(<QueueTable tab="all" />);
    const note = screen.getByTestId("task-origin");
    expect(note).toHaveTextContent("出自 @first 等 2 處");
    expect(note).toHaveAttribute("title", expect.stringContaining(at("second")));
  });

  it("says nothing about origins for an ordinary row or an older service", () => {
    seed([makeTask({ origins: [] }), makeTask({ id: "older" })]);
    render(<QueueTable tab="all" />);
    expect(screen.queryByTestId("task-origin")).not.toBeInTheDocument();
  });

  describe("Q2 captions-unconfirmed notice", () => {
    it("shows the sentence when the flag is true and this row asked for captions", () => {
      useConfigStore.setState((state) => ({
        config: { ...state.config!, writeSubs: true },
      }));
      seed([makeTask({ captionsUnconfirmed: true, writeSubs: null })]);
      render(<QueueTable tab="all" />);
      expect(screen.getByTestId("captions-unconfirmed")).toHaveTextContent(
        "字幕清單問了兩次都是空的",
      );
      // P-95: the row states the measured fact (the platform empties the
      // list for videos that do have captions) and may not blame a refusal
      // -- no refusal has ever been observed producing this shape (D-155).
      const note = screen.getByTestId("captions-unconfirmed").textContent ?? "";
      expect(note).toContain("確實有字幕");
      expect(note).not.toContain("拒絕");
    });

    it("says nothing when the flag is absent (an older sidecar)", () => {
      useConfigStore.setState((state) => ({
        config: { ...state.config!, writeSubs: true },
      }));
      seed([makeTask({ writeSubs: null })]);
      render(<QueueTable tab="all" />);
      expect(screen.queryByTestId("captions-unconfirmed")).not.toBeInTheDocument();
    });

    it("says nothing when the flag is false", () => {
      useConfigStore.setState((state) => ({
        config: { ...state.config!, writeSubs: true },
      }));
      seed([makeTask({ captionsUnconfirmed: false, writeSubs: null })]);
      render(<QueueTable tab="all" />);
      expect(screen.queryByTestId("captions-unconfirmed")).not.toBeInTheDocument();
    });

    it("says nothing when this row never asked for captions (writeSubs off)", () => {
      // Global stays false (the beforeEach default), and the row does not
      // override it -- the flag would be true only by coincidence here, and
      // the notice would be reporting an outcome for a question nobody asked.
      seed([makeTask({ captionsUnconfirmed: true, writeSubs: null })]);
      render(<QueueTable tab="all" />);
      expect(screen.queryByTestId("captions-unconfirmed")).not.toBeInTheDocument();
    });
  });

  it("disables 分析 while acquisition is frozen, and says why", () => {
    seed([makeTask({ state: "PARSED" })]);
    render(<QueueTable tab="all" />);
    const button = screen.getByRole("button", { name: "分析" });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("title", expect.stringContaining("M2/M3"));
  });

  it("keeps 移除 available even when acquisition is frozen", () => {
    seed([makeTask({ state: "PARSED" })]);
    render(<QueueTable tab="all" />);
    expect(screen.getByRole("button", { name: "移除" })).toBeEnabled();
  });

  it("persists a checkbox change through the API", async () => {
    const task = makeTask({ selected: true });
    seed([task]);
    vi.mocked(api.patchTask).mockResolvedValue({ ...task, selected: false });

    render(<QueueTable tab="all" />);
    await userEvent.click(screen.getByLabelText(`選取 ${task.author}`));

    expect(api.patchTask).toHaveBeenCalledWith(task.id, { selected: false });
  });
});

describe("a removal made elsewhere (R5-15)", () => {
  it("drops the row when the stream says it is gone", () => {
    // Another tab removed it. This tab hears about it only through the
    // event stream — it used to arrive as a prose `notice`, so the row
    // stayed on screen after the server no longer had it.
    const stays = makeTask();
    const goes = makeTask();
    seed([stays, goes]);
    render(<QueueTable tab="all" />);
    expect(screen.getAllByTestId(/task-row-/)).toHaveLength(2);

    act(() => useTaskStore.getState().dropLocal([goes.id]));

    expect(screen.getAllByTestId(/task-row-/)).toHaveLength(1);
    expect(screen.queryByTestId(`task-row-${goes.id}`)).toBeNull();
  });

  it("ignores ids it never had, without repainting", () => {
    const task = makeTask();
    seed([task]);
    const before = useTaskStore.getState().tasks;

    useTaskStore.getState().dropLocal(["never-existed"]);

    expect(useTaskStore.getState().tasks).toBe(before);
  });

  it("removes only what the server says it removed", async () => {
    // Not the ids we asked for: the server ignores ids it does not have, and
    // dropping a row locally that the server kept is a lie the next reload
    // silently reverses.
    const kept = makeTask();
    const gone = makeTask();
    seed([kept, gone]);
    vi.mocked(api.remove).mockResolvedValue({
      removed: 1,
      cancelledInFlight: 0,
      partFilesDeleted: 0,
      outputFilesDeleted: 0,
      removedIds: [gone.id],
    });

    await useTaskStore.getState().remove([kept.id, gone.id]);

    expect(Object.keys(useTaskStore.getState().tasks)).toEqual([kept.id]);
  });
});

describe("select-all in the table header (R7-5)", () => {
  const headerBox = () => screen.getByLabelText("選取這個分頁的所有項目");

  it("is one request, not one per row", async () => {
    // The whole point. N PATCHes starved the origin's connection budget and
    // took the second tab's event stream down with them (R5-14 / R5-15).
    const tasks = [makeTask({ selected: false }), makeTask({ selected: false })];
    seed(tasks);
    vi.mocked(api.selectMany).mockResolvedValue({
      action: "select",
      changed: 2,
      skipped: 0,
      tasks: tasks.map((task) => ({ ...task, selected: true })),
    });

    render(<QueueTable tab="all" />);
    await userEvent.click(headerBox());

    expect(api.selectMany).toHaveBeenCalledTimes(1);
    expect(api.patchTask).not.toHaveBeenCalled();
  });

  it("only ticks the rows of the tab it is in", async () => {
    // A select-all in a filtered view that reached rows the user cannot see
    // would be lying about what it did.
    const shown = makeTask({ state: "FAILED", selected: false });
    const hidden = makeTask({ state: "COMPLETED", selected: false });
    seed([shown, hidden]);
    vi.mocked(api.selectMany).mockResolvedValue({
      action: "select",
      changed: 1,
      skipped: 0,
      tasks: [{ ...shown, selected: true }],
    });

    render(<QueueTable tab="failed" />);
    await userEvent.click(headerBox());

    expect(api.selectMany).toHaveBeenCalledWith(true, [shown.id]);
  });

  it("collapses a burst of clicks and lets the last one win", async () => {
    // Ten rapid clicks used to be ten concurrent POSTs, and concurrent
    // requests land in any order — so the state the user ended up with was
    // whichever reply arrived last, not the one they last asked for (R5-14).
    const task = makeTask({ selected: false });
    seed([task]);

    const seen: boolean[] = [];
    vi.mocked(api.selectMany).mockImplementation(async (selected: boolean) => {
      seen.push(selected);
      await new Promise((resolve) => setTimeout(resolve, 5));
      return { action: "select", changed: 1, skipped: 0, tasks: [{ ...task, selected }] };
    });

    const { setSelectedAll } = useTaskStore.getState();
    void setSelectedAll(true, [task.id]);
    void setSelectedAll(false, [task.id]);
    void setSelectedAll(true, [task.id]);
    await setSelectedAll(false, [task.id]);

    expect(seen.length).toBeLessThan(4); // coalesced
    expect(seen[seen.length - 1]).toBe(false); // the last click won
    expect(useTaskStore.getState().tasks[task.id]!.selected).toBe(false);
  });

  it("reads as indeterminate when only some rows are ticked", () => {
    seed([makeTask({ selected: true }), makeTask({ selected: false })]);
    render(<QueueTable tab="all" />);

    const box = headerBox() as HTMLInputElement;
    expect(box.checked).toBe(false);
    expect(box.indeterminate).toBe(true);
  });

  it("is ticked when every row in the tab is ticked", () => {
    seed([makeTask({ selected: true }), makeTask({ selected: true })]);
    render(<QueueTable tab="all" />);

    const box = headerBox() as HTMLInputElement;
    expect(box.checked).toBe(true);
    expect(box.indeterminate).toBe(false);
  });

  it("unticks everything when clicked while fully ticked", async () => {
    const task = makeTask({ selected: true });
    seed([task]);
    vi.mocked(api.selectMany).mockResolvedValue({
      action: "deselect",
      changed: 1,
      skipped: 0,
      tasks: [{ ...task, selected: false }],
    });

    render(<QueueTable tab="all" />);
    await userEvent.click(headerBox());

    expect(api.selectMany).toHaveBeenCalledWith(false, [task.id]);
  });
  it("says 合併中 instead of a frozen percentage while ffmpeg runs", () => {
    // D-35: a muxed item is two transfers plus an ffmpeg pass. The bytes are
    // all in before the mux starts, so a percentage alone reads 100% while
    // the file does not exist yet.
    seed([
      makeTask({
        state: "DOWNLOADING",
        progress: {
          bytesDone: 4096,
          bytesTotal: 4096,
          bytesPerSec: 0,
          etaSeconds: null,
          itemsDone: 0,
          itemsTotal: 1,
          phase: "muxing",
        },
      }),
    ]);

    render(<QueueTable tab="all" />);

    expect(screen.getByText("合併中")).toBeInTheDocument();
    expect(screen.queryByText("100%")).not.toBeInTheDocument();
  });
});

/**
 * Row layout, UAT item 5-6.
 *
 * These pin the STRUCTURE the layout rests on -- two columns instead of one,
 * two action zones with a stable member at each edge. They do not and cannot
 * pin the appearance: jsdom has no layout engine, so "the buttons line up"
 * is a claim only a real window can settle, and it goes back on the sheet.
 */
/**
 * UX walkthrough F6. Twelve disabled 延伸 buttons carried
 * 「下載完成後才能使用」 in a `title` and nowhere else, so a keyboard, a
 * touch screen and a screen reader all got a grey control with no reason --
 * and 「還不能用」 reads as 「壞了」. The cost of a recovery button was in the
 * same place, which is worse: that one has to be read BEFORE pressing.
 *
 * A sweep over every state rather than an assertion about one row, because
 * the defect was never in one row: it was in every row that had a reason to
 * give (`rules/visual-gate-scope.md` -- a gate surveys a class).
 */
describe("a disabled control says why, to more than a mouse", () => {
  function describedBy(button: HTMLElement): string {
    return (button.getAttribute("aria-describedby") ?? "")
      .split(/\s+/)
      .filter(Boolean)
      .map((id) => document.getElementById(id)?.textContent?.trim() ?? "")
      .join(" ");
  }

  it("describes every disabled button that has a reason", () => {
    seed(ALL_STATES.map((state) => makeTask({ state })));
    render(<QueueTable tab="all" />);

    const disabled = [
      ...document.querySelectorAll<HTMLButtonElement>("button[disabled][title]"),
    ];
    // The instrument first: a selector that matched none would pass the
    // assertion below whatever the DOM said. Seven is what nine states with
    // no capabilities produce, measured -- not a target.
    expect(disabled.length).toBeGreaterThanOrEqual(7);

    const silent = disabled
      .filter((button) => !describedBy(button))
      .map((button) => `${button.textContent?.trim()}｜${button.title}`);
    expect(
      silent,
      "these are disabled with a reason only a mouse can reach:",
    ).toEqual([]);
  });

  it("describes them with the reason itself, not with their own label", () => {
    seed(ALL_STATES.map((state) => makeTask({ state })));
    render(<QueueTable tab="all" />);

    for (const button of document.querySelectorAll<HTMLButtonElement>(
      "button[disabled][title]",
    )) {
      expect(describedBy(button), button.title).toBe(button.title);
    }
  });

  it("leaves an enabled control undescribed, so the attribute means something", () => {
    // The negative control. A component that pointed every button at some
    // text would pass both tests above and say nothing.
    seed([makeTask({ state: "COMPLETED", outputDir: "D:/out/x" })]);
    useSessionStore.setState({
      capabilities: { probe: true, download: true },
      reachable: true,
      budgetWaits: {},
    });
    render(<QueueTable tab="all" />);

    const enabled = [
      ...document.querySelectorAll<HTMLButtonElement>("button:not([disabled])"),
    ];
    expect(enabled.length).toBeGreaterThan(0);
    expect(enabled.filter((button) => button.getAttribute("aria-describedby"))).toEqual(
      [],
    );
  });

  it("puts the cost of a recovery on screen, not in a title", () => {
    // tours.ts's own rule 3, 「說出代價」. 「重新分析會消耗 1 個配額單位」 sat
    // in a `title` right beside the button it is about.
    seed([makeTask({ state: "FAILED", errorCode: "link_expired" })]);
    render(<QueueTable tab="all" />);
    expect(screen.getByText("重新分析會消耗 1 個配額單位")).toBeInTheDocument();
  });

  it("does not promote an ordinary hint into the row", () => {
    // The other side of the same rule: a hint explains a failure that has
    // already happened and stays in the title. Promoting every hint would
    // turn the 狀態 column into a paragraph.
    seed([makeTask({ state: "FAILED", errorCode: "no_media_in_post" })]);
    render(<QueueTable tab="all" />);
    expect(screen.queryByText(/純文字貼文/)).toBeNull();
  });
});

describe("row layout", () => {
  it("gives 項目 and 畫質 a column each", () => {
    // One column holding a count, a control and a status label meant every
    // row's contents were a different width, so nothing lined up down the
    // page. The header used to read 「項目 / 畫質」.
    seed([makeTask()]);
    render(<QueueTable tab="all" />);

    const headers = screen.getAllByRole("columnheader").map((cell) => cell.textContent);
    expect(headers).toContain("項目");
    expect(headers).toContain("畫質");
    expect(headers).not.toContain("項目 / 畫質");
  });

  it("puts the count in its own cell, apart from the policy control", () => {
    seed([
      makeTask({
        progress: {
          bytesDone: 0,
          bytesTotal: null,
          bytesPerSec: 0,
          etaSeconds: null,
          itemsDone: 0,
          itemsTotal: 7,
        },
      }),
    ]);
    render(<QueueTable tab="all" />);

    const row = screen.getAllByRole("row")[1];
    const items = row?.querySelector(".mfp-row__items");
    const quality = row?.querySelector(".mfp-row__quality");

    expect(items?.textContent).toBe("7 項");
    // The count must not be sharing a cell with the control again.
    expect(quality?.textContent).not.toContain("7 項");
    expect(quality?.querySelector("select")).not.toBeNull();
  });

  it("separates state actions from output actions", () => {
    seed([makeTask({ state: "READY" })]);
    render(<QueueTable tab="all" />);

    const row = screen.getAllByRole("row")[1];
    const state = row?.querySelector(".mfp-row__buttons-state");
    const output = row?.querySelector(".mfp-row__buttons-output");

    expect(state).not.toBeNull();
    expect(output).not.toBeNull();
    // 下載 belongs to the state machine; 移除 belongs to the record. Sharing
    // one flat row is what let a wider state label push 移除 sideways.
    expect(within(state as HTMLElement).getByRole("button", { name: "下載" })).toBeTruthy();
    expect(within(output as HTMLElement).getByRole("button", { name: "移除" })).toBeTruthy();
    expect(within(state as HTMLElement).queryByRole("button", { name: "移除" })).toBeNull();
  });

  it("keeps 移除 last in the output zone, whatever else is in it", () => {
    // The right edge is the invariant the whole split exists to create: 移除
    // lands on the same x on every row, so the button beside it does too.
    seed([
      makeTask({ state: "READY" }),
      makeTask({ state: "COMPLETED", outputDir: "D:/out/post" }),
    ]);
    render(<QueueTable tab="all" />);

    for (const row of screen.getAllByRole("row").slice(1)) {
      const output = row.querySelector(".mfp-row__buttons-output");
      const buttons = within(output as HTMLElement).getAllByRole("button");
      expect(buttons.at(-1)?.textContent).toBe("移除");
    }
  });

  it("puts the widest state label in the state zone, not through the row", () => {
    // 「重新下載」 is the label that used to push everything after it.
    seed([makeTask({ state: "COMPLETED", outputDir: "D:/out/post" })]);
    render(<QueueTable tab="all" />);

    const row = screen.getAllByRole("row")[1];
    const state = row?.querySelector(".mfp-row__buttons-state");
    expect(
      within(state as HTMLElement).getByRole("button", { name: "重新下載" }),
    ).toBeTruthy();
  });
});

/**
 * These say nothing about pixels -- jsdom has no layout engine, so it cannot
 * see a misalignment and never could. What they CAN see is the structure that
 * makes one possible: a header and a body cell disagreeing about their column,
 * or a second block sneaking into a cell that must hold one row.
 *
 * The geometry itself is asserted in a real browser (`e2e/queue-geometry`);
 * these run on every `npm test` and catch the drift before it gets that far.
 */
describe("the header and the body cannot disagree about a column", () => {
  it("gives every column the same alignment on both halves", () => {
    seed([makeTask({ state: "COMPLETED", outputDir: "D:/out/post" })]);
    render(<QueueTable tab="all" onUseExtension={() => {}} />);

    const table = screen.getAllByRole("row")[0]?.closest("table");
    for (const column of QUEUE_COLUMNS) {
      const th = table?.querySelector(`thead th[data-col="${column.id}"]`);
      const td = table?.querySelector(`tbody td[data-col="${column.id}"]`);
      expect(th, `no header cell for ${column.id}`).toBeTruthy();
      expect(td, `no body cell for ${column.id}`).toBeTruthy();
      expect(th?.getAttribute("data-align")).toBe(column.align);
      expect(
        td?.getAttribute("data-align"),
        `${column.id}: body says ${td?.getAttribute("data-align")}, head says ${column.align}`,
      ).toBe(column.align);
    }
  });

  it("declares every column exactly once on each half", () => {
    seed([makeTask()]);
    render(<QueueTable tab="all" />);

    const table = screen.getAllByRole("row")[0]?.closest("table");
    const ids = (selector: string) =>
      [...(table?.querySelectorAll(selector) ?? [])].map((n) => n.getAttribute("data-col"));

    const expected = QUEUE_COLUMNS.map((column) => column.id);
    expect(ids("colgroup col")).toEqual(expected);
    expect(ids("thead th")).toEqual(expected);
    expect(ids("tbody tr:first-child td")).toEqual(expected);
  });

  it("keeps the whole action cell on one row", () => {
    // 延伸 went in as a sibling of the button row rather than into it, so it
    // became a second block in the cell, wrapped, and stood every row 60px
    // tall against a 34px --row-height. jsdom cannot see the height; it can
    // see the second block.
    seed([makeTask({ state: "COMPLETED", outputDir: "D:/out/post" })]);
    render(<QueueTable tab="all" onUseExtension={() => {}} />);

    const cell = screen.getAllByRole("row")[1]?.querySelector(".mfp-row__actions");
    expect(cell?.children).toHaveLength(1);
    expect(cell?.firstElementChild?.className).toBe("mfp-row__buttons");
    // …and the extension button is inside it, not merely absent.
    expect(within(cell as HTMLElement).getByRole("button", { name: /延伸/ })).toBeTruthy();
  });
});
