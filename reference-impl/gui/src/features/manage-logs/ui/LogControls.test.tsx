/**
 * The two delete buttons, and the rule that keeps them two.
 *
 * Ordinary lines age out on a timer; error bundles are kept until somebody
 * says otherwise. A single button that cleared both would make the second
 * half of that unenforceable, so "one does not touch the other" is the
 * assertion that matters here.
 */

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useConfigStore } from "@/entities/config/model/store";
import type { AppConfig } from "@/shared/api/types";
import { LogControls, formatBytes } from "./LogControls";

const readLogs = vi.fn(async () => ({
  logDir: "C:/logs",
  errorDir: "C:/logs/errors",
  files: 2,
  fileBytes: 4096,
  bundles: 1,
  bundleBytes: 2_097_152,
  retentionDays: 3,
  lines: [],
}));
const clearLogs = vi.fn(async () => ({
  files: 2,
  bundles: 0,
  bytesFreed: 4096,
  keptToday: false,
}));
const clearErrorBundles = vi.fn(async () => ({
  files: 0,
  bundles: 1,
  bytesFreed: 2_097_152,
  keptToday: false,
}));

vi.mock("@/shared/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/shared/api/client")>();
  return {
    ...actual,
    api: {
      readLogs: (...args: unknown[]) => readLogs(...(args as [])),
      clearLogs: () => clearLogs(),
      clearErrorBundles: () => clearErrorBundles(),
    },
  };
});

const CONFIG = {
  schemaVersion: 1,
  outputRoot: "D:/out",
  policy: "best",
  autoClearDays: 3,
  logRetentionDays: 3,
  chrome: { visible: false, executablePath: null, profileDir: null },
  serve: { host: "127.0.0.1", port: 47821 },
} as unknown as AppConfig;

beforeEach(() => {
  vi.clearAllMocks();
  useConfigStore.setState({ config: CONFIG, lastError: null });
  vi.spyOn(window, "confirm").mockReturnValue(true);
});

describe("LogControls", () => {
  it("reports each half separately, with its size", async () => {
    render(<LogControls />);
    expect(await screen.findByTestId("log-usage")).toHaveTextContent("2 份");
    expect(screen.getByTestId("error-usage")).toHaveTextContent("2.0 MB");
  });

  it("deleting the ordinary log leaves the error bundles alone", async () => {
    render(<LogControls />);
    await screen.findByTestId("log-usage");
    await userEvent.click(screen.getByRole("button", { name: "刪除一般紀錄" }));
    await waitFor(() => expect(clearLogs).toHaveBeenCalled());
    expect(clearErrorBundles).not.toHaveBeenCalled();
  });

  it("deleting the error data leaves the ordinary log alone", async () => {
    render(<LogControls />);
    await screen.findByTestId("log-usage");
    await userEvent.click(screen.getByRole("button", { name: "刪除錯誤資料" }));
    await waitFor(() => expect(clearErrorBundles).toHaveBeenCalled());
    expect(clearLogs).not.toHaveBeenCalled();
  });

  it("asks first, and says how much is about to go", async () => {
    render(<LogControls />);
    await screen.findByTestId("log-usage");
    await userEvent.click(screen.getByRole("button", { name: "刪除錯誤資料" }));
    expect(window.confirm).toHaveBeenCalledWith(
      expect.stringContaining("共 1 份"),
    );
  });

  it("does nothing when the question is answered no", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(false);
    render(<LogControls />);
    await screen.findByTestId("log-usage");
    await userEvent.click(screen.getByRole("button", { name: "刪除一般紀錄" }));
    expect(clearLogs).not.toHaveBeenCalled();
  });

  it("reports what was deleted rather than going quiet", async () => {
    render(<LogControls />);
    await screen.findByTestId("log-usage");
    await userEvent.click(screen.getByRole("button", { name: "刪除一般紀錄" }));
    expect(await screen.findByRole("status")).toHaveTextContent("已刪除 2 份");
  });
});

describe("formatBytes", () => {
  it.each([
    [512, "512 B"],
    [4096, "4.0 KB"],
    [2_097_152, "2.0 MB"],
  ])("%s -> %s", (bytes, expected) => {
    expect(formatBytes(bytes)).toBe(expected);
  });
});
