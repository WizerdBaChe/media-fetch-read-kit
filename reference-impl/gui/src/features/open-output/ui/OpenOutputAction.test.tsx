/**
 * G6 §6.2. The same build runs in a browser and inside the Electron shell,
 * so the one thing worth testing here is that it picks its behaviour by
 * FEATURE DETECTION and degrades honestly when the bridge is absent.
 *
 * The refusal case matters as much as the happy path: the containment check
 * lives in the main process (§6.1) and is allowed to say no, and a button
 * that silently does nothing on a refusal is indistinguishable from a
 * broken one.
 */

import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Task } from "@/shared/api/types";
import { OpenOutputAction } from "./OpenOutputAction";

const OUTPUT_DIR = "D:\\output\\MediaGrabbed\\instagram\\someone\\2026-08-17_ABC";

function makeTask(overrides: Partial<Task> = {}): Task {
  return {
    id: "t1",
    state: "COMPLETED",
    platform: "instagram",
    postId: "ABC",
    canonicalUrl: "https://www.instagram.com/p/ABC/",
    sourceUrl: "https://www.instagram.com/p/ABC/",
    hintIndex: null,
    author: "someone",
    title: null,
    policy: null,
    policyPinned: false,
    writeSubs: null,
    writeSubsPinned: false,
    variants: [],
    chosen: null,
    selected: false,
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
    outputDir: OUTPUT_DIR,
    partPath: null,
    pathDegradation: "L0",
    errorCode: null,
    createdAt: "2026-08-17T00:00:00Z",
    updatedAt: "2026-08-17T00:00:00Z",
    completedAt: "2026-08-17T00:00:00Z",
    ...overrides,
  };
}

function installBridge(showInFolder: ReturnType<typeof vi.fn>) {
  Object.defineProperty(window, "mfpDesktop", {
    value: { isDesktop: true, openPath: vi.fn(), showInFolder },
    configurable: true,
    writable: true,
  });
}

afterEach(() => {
  Reflect.deleteProperty(window as unknown as Record<string, unknown>, "mfpDesktop");
  vi.restoreAllMocks();
});

describe("browser mode (no bridge)", () => {
  it("offers 複製路徑, the capability a web page actually has", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });

    render(<OpenOutputAction task={makeTask()} />);
    const button = screen.getByRole("button", { name: "複製路徑" });
    expect(screen.queryByRole("button", { name: "開啟檔案位置" })).toBeNull();

    await userEvent.click(button);
    expect(writeText).toHaveBeenCalledWith(OUTPUT_DIR);
  });

  it("does not sniff the user agent -- an Electron UA alone changes nothing", () => {
    const original = navigator.userAgent;
    Object.defineProperty(navigator, "userAgent", {
      value: `${original} Electron/43.4.0`,
      configurable: true,
    });
    render(<OpenOutputAction task={makeTask()} />);
    expect(screen.getByRole("button", { name: "複製路徑" })).toBeTruthy();
    Object.defineProperty(navigator, "userAgent", { value: original, configurable: true });
  });

  it.each([
    ["nothing but the flag", { isDesktop: true }],
    // The gate has to cover every method the UI calls. A bridge with
    // `openPath` alone used to pass it, and this button no longer uses
    // `openPath` -- so it would have rendered 開啟檔案位置 over a missing
    // method and thrown on the first click.
    ["openPath but no showInFolder", { isDesktop: true, openPath: () => undefined }],
  ])("ignores a half-built bridge (%s) rather than rendering a button that throws", (_l, bridge) => {
    Object.defineProperty(window, "mfpDesktop", {
      value: bridge,
      configurable: true,
      writable: true,
    });
    render(<OpenOutputAction task={makeTask()} />);
    expect(screen.getByRole("button", { name: "複製路徑" })).toBeTruthy();
  });
});

describe("desktop mode (bridge present)", () => {
  it("offers 開啟檔案位置 and asks the main process to reveal the task's output", async () => {
    const showInFolder = vi.fn().mockResolvedValue({ ok: true });
    installBridge(showInFolder);

    render(<OpenOutputAction task={makeTask()} />);
    await userEvent.click(screen.getByRole("button", { name: "開啟檔案位置" }));

    expect(showInFolder).toHaveBeenCalledWith(OUTPUT_DIR);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows the refusal when the main process says no", async () => {
    const showInFolder = vi.fn().mockResolvedValue({
      ok: false,
      error: "這個位置不在輸出資料夾底下，基於安全考量不予開啟。",
    });
    installBridge(showInFolder);

    render(<OpenOutputAction task={makeTask()} />);
    await userEvent.click(screen.getByRole("button", { name: "開啟檔案位置" }));

    expect((await screen.findByRole("alert")).textContent).toContain("不予開啟");
  });

  it("still says something when the refusal carries no message", async () => {
    installBridge(vi.fn().mockResolvedValue({ ok: false }));

    render(<OpenOutputAction task={makeTask()} />);
    await userEvent.click(screen.getByRole("button", { name: "開啟檔案位置" }));

    expect((await screen.findByRole("alert")).textContent).toContain("無法開啟檔案位置");
  });
});

describe("rows with nothing to open", () => {
  it.each([
    ["a task that has not completed", makeTask({ state: "DOWNLOADING" })],
    ["a completed task with no outputDir", makeTask({ outputDir: null })],
  ])("renders nothing for %s", (_label, task) => {
    const { container } = render(<OpenOutputAction task={task} />);
    expect(container.innerHTML).toBe("");
  });
});

/**
 * UAT supplement 2. 複製路徑 used to be fire-and-forget: no confirmation on
 * success, and a clipboard that refused looked exactly like one that worked.
 *
 * `fireEvent` rather than `userEvent` throughout: `userEvent.setup()`
 * installs its own clipboard stub and drives its inter-event delays through
 * timers, which are the two things under test here. The instrument would
 * have been standing in for the thing being measured.
 */
describe("複製路徑 says what happened", () => {
  function installClipboard(writeText: ReturnType<typeof vi.fn> | undefined) {
    Object.defineProperty(navigator, "clipboard", {
      value: writeText ? { writeText } : undefined,
      configurable: true,
    });
  }

  async function clickCopy() {
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "複製路徑" }));
    });
  }

  it("confirms the copy", async () => {
    installClipboard(vi.fn().mockResolvedValue(undefined));
    render(<OpenOutputAction task={makeTask()} />);
    await clickCopy();
    expect(screen.getByRole("status").textContent).toContain("已複製");
  });

  it("takes the confirmation back down again", async () => {
    vi.useFakeTimers();
    try {
      installClipboard(vi.fn().mockResolvedValue(undefined));
      render(<OpenOutputAction task={makeTask()} />);
      await clickCopy();
      expect(screen.queryByRole("status")).not.toBeNull();

      await act(async () => {
        vi.advanceTimersByTime(2000);
      });
      // A confirmation that never leaves stops being a confirmation and
      // starts being row state.
      expect(screen.queryByRole("status")).toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });

  it("reports a clipboard that refuses instead of claiming success", async () => {
    installClipboard(vi.fn().mockRejectedValue(new Error("NotAllowedError")));
    render(<OpenOutputAction task={makeTask()} />);
    await clickCopy();
    expect(screen.getByRole("alert").textContent).toContain("無法複製路徑");
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("reports an absent clipboard -- an insecure context is a real way to serve this", async () => {
    // `navigator.clipboard` is undefined outside a secure context. The old
    // `clipboard?.writeText` swallowed that into the success path.
    installClipboard(undefined);
    render(<OpenOutputAction task={makeTask()} />);
    await clickCopy();
    expect(screen.getByRole("alert").textContent).toContain("無法複製路徑");
  });

  it("does not leave a failure to time itself out of the way", async () => {
    vi.useFakeTimers();
    try {
      installClipboard(vi.fn().mockRejectedValue(new Error("NotAllowedError")));
      render(<OpenOutputAction task={makeTask()} />);
      await clickCopy();
      await act(async () => {
        vi.advanceTimersByTime(10_000);
      });
      expect(screen.queryByRole("alert")).not.toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });
});
