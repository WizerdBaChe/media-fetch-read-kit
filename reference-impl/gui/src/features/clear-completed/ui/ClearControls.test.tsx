import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Task, TaskState } from "@/shared/api/types";
import { useTaskStore } from "@/entities/task/model/store";
import { ClearControls } from "./ClearControls";

vi.mock("@/shared/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/shared/api/client")>();
  return {
    ...actual,
    api: {
      remove: vi.fn().mockResolvedValue({
        removed: 1,
        cancelledInFlight: 0,
        partFilesDeleted: 0,
        outputFilesDeleted: 0,
        removedIds: ["t1"],
      }),
      clearCompleted: vi.fn().mockResolvedValue({
        removed: 1,
        cancelledInFlight: 0,
        partFilesDeleted: 0,
        outputFilesDeleted: 0,
        removedIds: ["t1"],
      }),
      clearAll: vi.fn().mockResolvedValue({
        removed: 2,
        cancelledInFlight: 1,
        partFilesDeleted: 1,
        outputFilesDeleted: 0,
        removedIds: ["t1", "t2"],
      }),
      listTasks: vi.fn().mockResolvedValue([]),
    },
  };
});

const { api } = await import("@/shared/api/client");

let sequence = 0;

function makeTask(state: TaskState, selected = true): Task {
  sequence += 1;
  return {
    id: `t${sequence}`,
    state,
    platform: "instagram",
    postId: `P${sequence}`,
    canonicalUrl: "https://www.instagram.com/p/X/",
    sourceUrl: "https://www.instagram.com/p/X/",
    hintIndex: null,
    author: null,
    title: null,
    policy: null,
    policyPinned: false,
    writeSubs: null,
    writeSubsPinned: false,
    variants: [],
    chosen: null,
    selected,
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
  };
}

function seed(tasks: Task[]) {
  useTaskStore.setState({
    tasks: Object.fromEntries(tasks.map((task) => [task.id, task])),
    loaded: true,
    lastError: null,
  });
}

beforeEach(() => {
  vi.clearAllMocks();
  seed([]);
});

describe("ClearControls (O-6)", () => {
  it("removes purely terminal selections without asking", async () => {
    seed([makeTask("COMPLETED"), makeTask("FAILED")]);
    render(<ClearControls />);

    await userEvent.click(screen.getByRole("button", { name: /刪除勾選/ }));

    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(api.remove).toHaveBeenCalledOnce();
  });

  it("asks first when the selection includes live work, and says how many die", async () => {
    seed([makeTask("COMPLETED"), makeTask("DOWNLOADING"), makeTask("PROBING")]);
    render(<ClearControls />);

    await userEvent.click(screen.getByRole("button", { name: /刪除勾選/ }));

    const dialog = screen.getByRole("alertdialog");
    expect(dialog.textContent).toContain("2");
    expect(dialog.textContent).toContain("仍在進行中");
    expect(api.remove).not.toHaveBeenCalled();
  });

  it("states that finished files survive, every time it asks (INV-6)", async () => {
    seed([makeTask("DOWNLOADING")]);
    render(<ClearControls />);

    await userEvent.click(screen.getByRole("button", { name: /刪除勾選/ }));

    expect(screen.getByRole("alertdialog").textContent).toContain("已完成的媒體檔案不會被刪除");
  });

  it("never passes deleteFiles, so a removal cannot delete finished output", async () => {
    seed([makeTask("COMPLETED")]);
    render(<ClearControls />);

    await userEvent.click(screen.getByRole("button", { name: /刪除勾選/ }));

    expect(api.remove).toHaveBeenCalledWith(expect.any(Array), false);
  });

  it("cancelling the dialog performs no removal", async () => {
    seed([makeTask("DOWNLOADING")]);
    render(<ClearControls />);

    await userEvent.click(screen.getByRole("button", { name: /刪除勾選/ }));
    await userEvent.click(screen.getByRole("button", { name: "取消" }));

    expect(api.remove).not.toHaveBeenCalled();
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  });

  describe("the keyboard's way through the confirmation (F10)", () => {
    /**
     * UX walkthrough F10. This box asks about a DESTRUCTIVE action and used
     * to open with focus still on the button behind it, ignore Escape, and
     * leave focus wherever it landed afterwards. `SettingsOverlay` and
     * `FeatureGuide` had all of this already; the two dialogs did not.
     */
    async function openIt() {
      seed([makeTask("DOWNLOADING")]);
      render(<ClearControls />);
      const trigger = screen.getByRole("button", { name: /刪除勾選/ });
      await userEvent.click(trigger);
      return trigger;
    }

    it("puts focus inside the dialog, on the safe button", async () => {
      await openIt();
      const dialog = screen.getByRole("alertdialog");
      expect(dialog.contains(document.activeElement)).toBe(true);
      // Not on 刪除紀錄: Enter must not be what a hurried reader presses.
      expect(document.activeElement).toBe(screen.getByRole("button", { name: "取消" }));
    });

    it("treats Escape as 取消, and removes nothing", async () => {
      await openIt();
      await userEvent.keyboard("{Escape}");
      expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
      expect(api.remove).not.toHaveBeenCalled();
    });

    it("gives focus back to the control that opened it", async () => {
      const trigger = await openIt();
      await userEvent.keyboard("{Escape}");
      expect(document.activeElement).toBe(trigger);
    });

    it("still cancels on a backdrop click", async () => {
      // 保留 in the record: the mouse path is unchanged.
      await openIt();
      await userEvent.click(document.querySelector(".mfp-modal__backdrop")!);
      expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
      expect(api.remove).not.toHaveBeenCalled();
    });
  });

  it("always confirms 一鍵刪除紀錄, even with nothing in flight", async () => {
    seed([makeTask("COMPLETED")]);
    render(<ClearControls />);

    await userEvent.click(screen.getByRole("button", { name: "一鍵刪除紀錄" }));

    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    expect(api.clearAll).not.toHaveBeenCalled();
  });

  it("clears everything only after the confirmation is accepted", async () => {
    seed([makeTask("COMPLETED"), makeTask("DOWNLOADING")]);
    render(<ClearControls />);

    await userEvent.click(screen.getByRole("button", { name: "一鍵刪除紀錄" }));
    await userEvent.click(screen.getByRole("button", { name: "刪除紀錄" }));

    expect(api.clearAll).toHaveBeenCalledOnce();
  });

  it("clears completed records without a confirmation, since nothing live is hit", async () => {
    seed([makeTask("COMPLETED")]);
    render(<ClearControls />);

    await userEvent.click(screen.getByRole("button", { name: /清除已完成/ }));

    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(api.clearCompleted).toHaveBeenCalledOnce();
  });

  it("disables every control when the queue is empty", () => {
    render(<ClearControls />);
    expect(screen.getByRole("button", { name: /清除已完成/ })).toBeDisabled();
    expect(screen.getByRole("button", { name: /刪除勾選/ })).toBeDisabled();
    expect(screen.getByRole("button", { name: "一鍵刪除紀錄" })).toBeDisabled();
  });

  it("ignores unselected rows in 刪除勾選", async () => {
    const selected = makeTask("COMPLETED", true);
    seed([selected, makeTask("COMPLETED", false)]);
    render(<ClearControls />);

    await userEvent.click(screen.getByRole("button", { name: /刪除勾選/ }));

    expect(api.remove).toHaveBeenCalledWith([selected.id], false);
  });
});
