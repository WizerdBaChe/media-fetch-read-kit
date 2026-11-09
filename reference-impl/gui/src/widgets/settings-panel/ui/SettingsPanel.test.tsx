/**
 * §9's settings panel, tested for the two rules that decide what is in it.
 *
 * The failure this milestone exists to remove is a control wired to
 * nothing, so most of these assertions are about what the panel does NOT
 * offer, each paired with proof that the panel rendered at all.
 */

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "@/shared/api/client";
import type { AppConfig, DoctorReport } from "@/shared/api/types";
import { useConfigStore } from "@/entities/config/model/store";
import { SettingsPanel } from "./SettingsPanel";

vi.mock("@/shared/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/shared/api/client")>();
  return {
    ...actual,
    api: {
      getDoctor: vi.fn(),
      putConfig: vi.fn(),
      getConfig: vi.fn(),
      // The 紀錄 section reads its usage as soon as the panel opens.
      readLogs: vi.fn(async () => ({
        logDir: "C:/logs",
        errorDir: "C:/logs/errors",
        files: 2,
        fileBytes: 4096,
        bundles: 1,
        bundleBytes: 2048,
        retentionDays: 3,
        lines: [],
      })),
      clearLogs: vi.fn(async () => ({
        files: 2, bundles: 0, bytesFreed: 4096, keptToday: false,
      })),
      clearErrorBundles: vi.fn(async () => ({
        files: 0, bundles: 1, bytesFreed: 2048, keptToday: false,
      })),
      // 需要的程式 sits at the top of 診斷 and asks on open. Everything
      // present, because these cases are about the panels BELOW it -- a
      // stub that answered "missing" would put a second red block on every
      // screenshot of a test that is not about tools.
      tools: vi.fn(async () => ({
        tools: [
          {
            name: "yt-dlp", installed: true, source: "path", path: "C:/yt-dlp.exe",
            version: "2026.08.19", manageable: true, approxBytes: 18874368,
            homepage: "https://example.invalid", installedFrom: null, installedAt: null,
          },
        ],
      })),
    },
  };
});

const CONFIG: AppConfig = {
  schemaVersion: 1,
  outputRoot: "D:/output/MediaGrabbed",
  policy: "best",
  writeSubs: false,
  autoClearDays: 3,
  logRetentionDays: 3,
  chrome: { visible: false, executablePath: null, profileDir: null },
  serve: { host: "127.0.0.1", port: 47821 },
};

const REPORT: DoctorReport = {
  ok: true,
  exitCode: 0,
  checks: [
    {
      name: "yt-dlp",
      found: true,
      path: "C:/x/yt-dlp.exe",
      version: "2026.07.04",
      ok: true,
      errorCode: null,
      detail: null,
      required: true,
      versionStatus: "unpinned",
    },
    {
      name: "javascript-runtime",
      found: false,
      path: null,
      version: null,
      ok: false,
      errorCode: "dependency_missing",
      detail: "no JavaScript engine found (deno, node, bun). Note that Java is a different thing",
      required: false,
      versionStatus: null,
    },
  ],
};

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(api.getDoctor).mockResolvedValue(REPORT);
  vi.mocked(api.putConfig).mockImplementation(async (config) => config);
  useConfigStore.setState({ config: CONFIG, lastError: null });
});

/**
 * 設定 shows one category at a time (the 2026-08-30 rework), so a test that
 * renders the panel and looks for 相依工具檢查 is looking at 一般. Every
 * accepted behaviour below still holds; each is now one click away, and the
 * click is part of what these tests assert.
 */
async function open(category: string) {
  render(<SettingsPanel onClose={() => {}} />);
  await userEvent.click(screen.getByRole("button", { name: new RegExp(category) }));
}

describe("what the panel offers", () => {
  it("writes a changed setting straight to the server", async () => {
    render(<SettingsPanel onClose={() => {}} />);
    await userEvent.selectOptions(screen.getByLabelText(/自動清除已完成/), "7");

    await waitFor(() => expect(api.putConfig).toHaveBeenCalled());
    const [firstCall] = vi.mocked(api.putConfig).mock.calls;
    expect(firstCall?.[0].autoClearDays).toBe(7);
  });

  it("writes the caption default straight to the server too", async () => {
    render(<SettingsPanel onClose={() => {}} />);
    await userEvent.click(screen.getByLabelText(/一併存字幕/));

    await waitFor(() => expect(api.putConfig).toHaveBeenCalled());
    const [firstCall] = vi.mocked(api.putConfig).mock.calls;
    expect(firstCall?.[0].writeSubs).toBe(true);
  });

  it("promises the caption is the language that was SPOKEN, and names no other", async () => {
    // D-156/P-49: a stored language default would be asking the platform to
    // TRANSLATE, silently, forever. The wording is the contract here — there
    // is nothing else on this row for a reader to check it against.
    render(<SettingsPanel onClose={() => {}} />);
    expect(screen.getByText(/語言是影片裡實際說的那一種/)).toBeInTheDocument();
    expect(screen.getByText(/沒有字幕軌的影片照常下載，不會失敗/)).toBeInTheDocument();
  });

  it("says the sweep never deletes files", async () => {
    // 一般, which is where 自動清除 lives and is the category 設定 opens on.
    render(<SettingsPanel onClose={() => {}} />);
    // INV-6 in the one place a user decides how aggressive to be about it.
    expect(screen.getByText(/只清除紀錄，不會刪除已下載的檔案/)).toBeInTheDocument();
  });
});

describe("what the panel deliberately does not offer", () => {
  it("shows 同時下載數 as a fixed 1 with the reason, not a spinner", async () => {
    await open("診斷");
    await screen.findByTestId("doctor-panel");
    const row = screen.getByTestId("setting-concurrency");
    // §9's table says 1-8, but that predates D-36. A control that cannot
    // keep its promise is worse than a stated constraint.
    expect(row).toHaveTextContent("1");
    expect(row.querySelector("input")).toBeNull();
    expect(row).toHaveTextContent(/序列/);
  });

  it("shows 速率上限 read-only with the bot-protection reason", async () => {
    await open("診斷");
    await screen.findByTestId("doctor-panel");
    const row = screen.getByTestId("setting-rate-limit");
    expect(row.querySelector("input")).toBeNull();
    expect(row).toHaveTextContent(/機器人防護/);
  });

  it("has no control for a setting nothing reads yet", async () => {
    await open("診斷");
    await screen.findByTestId("doctor-panel");
    // 下載完成後 and 重複貼上時 are in §9 and have no consumer. Rendering
    // them would put back exactly the defect this milestone removes.
    expect(screen.queryByText(/下載完成後/)).toBeNull();
    expect(screen.queryByText(/重複貼上時/)).toBeNull();
    // ...and the panel really did render, so the two nulls mean something.
    expect(screen.getByText("設定")).toBeInTheDocument();
  });
});

describe("the doctor sub-panel", () => {
  it("renders a row per dependency the server reports", async () => {
    await open("診斷");
    await waitFor(() => expect(screen.getByTestId("doctor-panel")).toBeInTheDocument());

    const jsRow = await screen.findByText("JavaScript 執行環境");
    expect(jsRow).toBeInTheDocument();
    expect(screen.getByText("2026.07.04")).toBeInTheDocument();
  });

  it("calls a missing optional dependency 選用 rather than red", async () => {
    await open("診斷");
    // R6-5 one layer up: a report that goes red for something the product
    // does not need teaches the reader to ignore the report.
    expect(await screen.findByText("未安裝（選用）")).toBeInTheDocument();
  });

  it("shows the detail so a missing dependency explains itself", async () => {
    await open("診斷");
    // O-11: this is where "no JavaScript engine" is said in words, instead
    // of arriving later as a bare 403 on a download.
    expect(await screen.findByText(/Java is a different thing/)).toBeInTheDocument();
  });

  it("says in Chinese what a missing dependency means, above the server's own words", async () => {
    await open("診斷");
    // The server's sentence is a developer's, and for a long time it was the
    // only explanation this Chinese panel offered. It is still shown -- it is
    // the line worth pasting into a bug report -- but it is no longer the
    // reader's only way in.
    expect(await screen.findByText(/這台機器上沒有 JavaScript 執行環境/)).toBeInTheDocument();
    expect(screen.getByText(/其他功能不受影響/)).toBeInTheDocument();
  });

  it("has no row for a tool nothing in the product invokes", async () => {
    await open("診斷");
    await screen.findByTestId("doctor-panel");
    // gallery-dl was removed from the server's checks on 2026-08-30: it was
    // designed in as the image-first engine, then abandoned, and a row saying
    // 「未安裝（選用）」 told every reader they lacked something inert.
    expect(screen.queryByText("gallery-dl")).toBeNull();
  });

  it("surfaces a failed check call instead of rendering an empty table", async () => {
    vi.mocked(api.getDoctor).mockRejectedValue(new Error("server unreachable"));
    await open("診斷");
    // Scoped to the doctor panel. 診斷 now holds two things that can fail
    // independently -- 需要的程式 above it asks the server too -- and a
    // page-wide `findByRole("alert")` cannot say which one it found.
    const panel = await screen.findByTestId("doctor-panel");
    expect(within(panel).getByRole("alert")).toHaveTextContent(/server unreachable/);
  });
});
