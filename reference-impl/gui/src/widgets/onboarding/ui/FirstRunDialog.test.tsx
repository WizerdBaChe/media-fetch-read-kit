/**
 * The first screen, tested as the person it is for would meet it.
 *
 * The failure it closes is not a crash. It is an app that looked completely
 * ready on a machine that could not download a single byte, and said so only
 * after the user had pasted a link and pressed 開始 -- with an error naming
 * PATH. So the cases here are about being told BEFORE, being able to act
 * without knowing anything, and being able to leave.
 */

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { ToolStatus } from "@/shared/api/types";

const tools = vi.fn();
const installTool = vi.fn();
const removeTool = vi.fn();
const guides = vi.fn();
const markGuideSeen = vi.fn();
const resetGuides = vi.fn();

vi.mock("@/shared/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/shared/api/client")>();
  return {
    ...actual,
    api: {
      tools: () => tools(),
      installTool: (name: string) => installTool(name),
      removeTool: (name: string) => removeTool(name),
      guides: () => guides(),
      markGuideSeen: (id: string) => markGuideSeen(id),
      resetGuides: () => resetGuides(),
    },
  };
});

const { useTools } = await import("@/features/setup-tools/model/store");
const { useOnboarding } = await import("@/entities/onboarding/model/store");
const { useConfigStore } = await import("@/entities/config/model/store");
const { FirstRunDialog } = await import("./FirstRunDialog");

function row(patch: Partial<ToolStatus> = {}): ToolStatus {
  return {
    name: "yt-dlp",
    installed: false,
    source: null,
    path: null,
    version: null,
    manageable: true,
    approxBytes: 18874368,
    homepage: "https://example.invalid",
    installedFrom: null,
    installedAt: null,
    ...patch,
  };
}

beforeEach(() => {
  vi.clearAllMocks();
  useTools.setState({ tools: null, installing: null, progress: null, error: null });
  useOnboarding.setState({ seen: [], openNow: null });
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
  });
  tools.mockResolvedValue({ tools: [row()] });
  markGuideSeen.mockResolvedValue({ seen: ["first-run"] });
});

describe("when it appears", () => {
  it("does not appear before the server has said what has been seen", () => {
    useOnboarding.setState({ seen: null });
    render(<FirstRunDialog />);
    expect(screen.queryByTestId("first-run")).toBeNull();
  });

  it("does not appear again once it has been dismissed", () => {
    useOnboarding.setState({ seen: ["first-run"] });
    render(<FirstRunDialog />);
    expect(screen.queryByTestId("first-run")).toBeNull();
  });

  it("appears for somebody who has never seen it", async () => {
    render(<FirstRunDialog />);
    expect(await screen.findByTestId("first-run")).toBeInTheDocument();
  });
});

describe("what it says", () => {
  it("says where files will land, without being asked", async () => {
    // 「東西存到哪裡去了」 is the second question every new user has, and
    // the app's answer used to be a settings field they had to go find.
    render(<FirstRunDialog />);
    await screen.findByTestId("first-run");
    expect(screen.getByText(/D:\/output\/MediaGrabbed/)).toBeInTheDocument();
  });

  it("shows the missing programs with a button each", async () => {
    render(<FirstRunDialog />);
    await screen.findByTestId("first-run");
    expect(
      await screen.findByRole("button", { name: /自動安裝/ }),
    ).toBeInTheDocument();
  });

  it("offers to skip, and says skipping costs nothing", async () => {
    render(<FirstRunDialog />);
    await screen.findByTestId("first-run");
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /先跳過/ })).toBeInTheDocument(),
    );
    expect(screen.getByText(/隨時可以回到/)).toBeInTheDocument();
  });

  it("says 開始使用 rather than 先跳過 when nothing is missing", async () => {
    tools.mockResolvedValue({ tools: [row({ installed: true, source: "path" })] });
    render(<FirstRunDialog />);
    await screen.findByTestId("first-run");
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /開始使用/ })).toBeInTheDocument(),
    );
  });

  describe("on a machine that is already ready (F11, ruling R4)", () => {
    /**
     * The welcome screen embeds the live tools panel, so a machine with
     * everything installed was offered 更新到最新版 and 移除本程式下載的這份
     * on the FIRST screen this program ever draws. One mis-click there took
     * yt-dlp away, and the next thing the reader saw was 還不能下載 over an
     * empty queue. This screen reports; 設定 → 診斷 manages.
     */
    it("lists status and offers nothing that changes it", async () => {
      tools.mockResolvedValue({
        tools: [row({ installed: true, source: "managed", version: "2026.08.01" })],
      });
      render(<FirstRunDialog />);
      await screen.findByTestId("first-run");
      await waitFor(() =>
        expect(screen.getByRole("button", { name: /開始使用/ })).toBeInTheDocument(),
      );

      expect(screen.queryByRole("button", { name: /移除/ })).toBeNull();
      expect(screen.queryByRole("button", { name: /更新到最新版/ })).toBeNull();
      // The status itself is still there -- this is 「只列狀態」, not
      // 「不提這件事」.
      expect(screen.getByText("已就緒")).toBeInTheDocument();
    });

    it("still offers 自動安裝 for what is missing", async () => {
      // 保留 in the record. The screen exists to close the gap it is
      // reporting; withholding the install button would leave a new user
      // exactly where they were before this dialog was written.
      tools.mockResolvedValue({
        tools: [
          row({ name: "yt-dlp", installed: true, source: "managed" }),
          row({ name: "ffmpeg", installed: false }),
        ],
      });
      render(<FirstRunDialog />);
      await screen.findByTestId("first-run");

      expect(await screen.findByRole("button", { name: /自動安裝/ })).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: /移除/ })).toBeNull();
      expect(screen.getByRole("button", { name: /先跳過/ })).toBeInTheDocument();
    });
  });
});

describe("leaving it", () => {
  it("closes and remembers, so it never opens again", async () => {
    render(<FirstRunDialog />);
    await screen.findByTestId("first-run");
    await waitFor(() => expect(screen.getByRole("button", { name: /跳過|開始/ })).toBeEnabled());

    await userEvent.click(screen.getByRole("button", { name: /跳過|開始/ }));

    expect(screen.queryByTestId("first-run")).toBeNull();
    expect(markGuideSeen).toHaveBeenCalledWith("first-run");
  });

  it("cannot be left while a transfer it started is running", async () => {
    // 106 MB is minutes. Closing the only surface explaining what is
    // happening, mid-transfer, is how a progress bar becomes a hang.
    useTools.setState({ tools: [row()], installing: "ffmpeg" });
    render(<FirstRunDialog />);
    await screen.findByTestId("first-run");
    expect(screen.getByRole("button", { name: /跳過|開始/ })).toBeDisabled();
  });
});
