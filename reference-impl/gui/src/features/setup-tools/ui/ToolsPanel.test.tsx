/**
 * 需要的程式, tested for what a person who knows nothing can see and do.
 *
 * Every case here is phrased as a question that person would ask out loud:
 * what is this thing for, is it here, which one is running, and what happens
 * if the automatic route does not work. The panel exists because the old
 * answer to all four was a red row reading 「yt-dlp 缺少」.
 */

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { ToolStatus } from "@/shared/api/types";

const tools = vi.fn();
const installTool = vi.fn();
const removeTool = vi.fn();

vi.mock("@/shared/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/shared/api/client")>();
  return {
    ...actual,
    api: {
      tools: () => tools(),
      installTool: (name: string) => installTool(name),
      removeTool: (name: string) => removeTool(name),
    },
  };
});

const { useTools } = await import("../model/store");
const { ToolsPanel } = await import("./ToolsPanel");

function row(patch: Partial<ToolStatus> = {}): ToolStatus {
  return {
    name: "yt-dlp",
    installed: false,
    source: null,
    path: null,
    version: null,
    manageable: true,
    approxBytes: 18874368,
    homepage: "https://example.invalid/ytdlp",
    installedFrom: null,
    installedAt: null,
    ...patch,
  };
}

beforeEach(() => {
  vi.clearAllMocks();
  useTools.setState({ tools: null, installing: null, progress: null, error: null });
});

async function renderWith(list: ToolStatus[]) {
  tools.mockResolvedValue({ tools: list });
  render(<ToolsPanel />);
  await screen.findByTestId("tools-panel");
  await waitFor(() => expect(useTools.getState().tools).not.toBeNull());
}

describe("what a row says", () => {
  it("leads with what the program is for, not with its name", async () => {
    // The name is a search term for later; it is not an explanation, and a
    // panel that lists 「yt-dlp」 and stops has told a new user nothing.
    await renderWith([row()]);
    expect(screen.getByText("影片下載引擎")).toBeInTheDocument();
    expect(screen.getByText("yt-dlp")).toBeInTheDocument();
  });

  it("names which copy is running, not just that one is", async () => {
    await renderWith([
      row({ installed: true, source: "path", version: "2026.08.18" }),
    ]);
    expect(screen.getByText(/使用系統上原本就有的/)).toBeInTheDocument();
    expect(screen.getByText(/2026\.08\.18/)).toBeInTheDocument();
  });

  it("says how big the transfer is before it is started", async () => {
    // 106 MB is a fact somebody on a phone tether needs BEFORE pressing.
    await renderWith([row({ name: "ffmpeg", approxBytes: 111149056 })]);
    expect(screen.getByRole("button", { name: /自動安裝（約 106 MB）/ })).toBeInTheDocument();
  });
});

describe("what a row offers", () => {
  it("offers a manual route beside the automatic one", async () => {
    // A proxy or an antivirus will beat the automatic route on some
    // machines, and a dead end is worse than a longer road.
    await renderWith([row()]);
    const link = screen.getByRole("link", { name: /手動下載/ });
    expect(link).toHaveAttribute("href", "https://example.invalid/ytdlp");
  });

  it("never offers to install Chrome, and points at its download page", async () => {
    await renderWith([
      row({ name: "chrome", manageable: false, installed: false,
            homepage: "https://example.invalid/chrome" }),
    ]);
    const entry = screen.getByRole("listitem");
    expect(within(entry).queryByRole("button", { name: /自動安裝/ })).toBeNull();
    expect(within(entry).getByRole("link", { name: /官方下載頁/ })).toBeInTheDocument();
  });

  it("stops pointing at that page once Chrome is there", async () => {
    // A download link beside a browser somebody is already running is a
    // control that does nothing, which is what this panel exists to end.
    await renderWith([
      row({ name: "chrome", manageable: false, installed: true, source: "system",
            version: "152.0", homepage: "https://example.invalid/chrome" }),
    ]);
    expect(screen.queryByRole("link")).toBeNull();
  });

  it("offers removal only for the copy this program installed", async () => {
    await renderWith([
      row({ name: "yt-dlp", installed: true, source: "managed" }),
      row({ name: "ffmpeg", installed: true, source: "path" }),
    ]);
    const [ours, theirs] = screen.getAllByRole("listitem") as [HTMLElement, HTMLElement];
    expect(within(ours).getByRole("button", { name: /移除/ })).toBeInTheDocument();
    // Deleting somebody's own ffmpeg because they opened a settings panel
    // is not this program's business.
    expect(within(theirs).queryByRole("button", { name: /移除/ })).toBeNull();
  });

  describe("and asks before it deletes anything (F11, ruling R4)", () => {
    /**
     * The removal called the API on the click. It is recoverable -- by
     * downloading the file again -- which is exactly why the number of
     * megabytes belongs in the question rather than in the reader's
     * hindsight.
     */
    async function askToRemove() {
      await renderWith([
        row({ name: "yt-dlp", installed: true, source: "managed",
              approxBytes: 18874368 }),
      ]);
      await userEvent.click(screen.getByRole("button", { name: /移除/ }));
    }

    it("removes nothing on the click alone", async () => {
      await askToRemove();
      expect(removeTool).not.toHaveBeenCalled();
      expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    });

    it("says what getting it back will cost, in megabytes", async () => {
      await askToRemove();
      // The record's own check: the dialog names the size.
      expect(screen.getByRole("alertdialog")).toHaveTextContent("約 18 MB");
      // And what is NOT lost, since 「移除」 beside a media tool reads as if
      // it might take the downloads with it.
      expect(screen.getByRole("alertdialog")).toHaveTextContent("不會刪掉任何已經下載好的影片");
    });

    it("removes it once the question is answered", async () => {
      await askToRemove();
      await userEvent.click(screen.getByRole("button", { name: "移除" }));
      expect(removeTool).toHaveBeenCalledWith("yt-dlp");
    });

    it("removes nothing when the question is declined", async () => {
      await askToRemove();
      await userEvent.click(screen.getByRole("button", { name: "取消" }));
      expect(removeTool).not.toHaveBeenCalled();
      expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    });
  });
});

describe("while it is working", () => {
  it("disables every install button, not just the one pressed", async () => {
    // Two concurrent installs write into one directory. The panel makes
    // that unreachable rather than making the toolchain survive it.
    let release: (value: ToolStatus) => void = () => {};
    installTool.mockReturnValue(new Promise<ToolStatus>((resolve) => (release = resolve)));
    await renderWith([row({ name: "yt-dlp" }), row({ name: "ffmpeg" })]);

    const [first] = screen.getAllByRole("button", { name: /自動安裝/ }) as [HTMLElement];
    await userEvent.click(first);

    await waitFor(() =>
      expect(screen.getAllByRole("button", { name: /安裝/ }).every((b) => b.hasAttribute("disabled")))
        .toBe(true),
    );
    release(row({ installed: true }));
    // Let the install and the refresh that follows it land inside the test,
    // rather than after it: a state update arriving once React has torn the
    // tree down is the act() warning, and a warning nobody can act on is
    // noise that trains people to ignore the console.
    await waitFor(() => expect(useTools.getState().installing).toBeNull());
    await waitFor(() => expect(installTool).toHaveBeenCalled());
  });

  it("shows the failure instead of silently going back to normal", async () => {
    installTool.mockRejectedValue(new Error("來源掛了"));
    await renderWith([row()]);
    await userEvent.click(screen.getByRole("button", { name: /自動安裝/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/來源掛了/);
    await waitFor(() => expect(useTools.getState().installing).toBeNull());
  });
});
