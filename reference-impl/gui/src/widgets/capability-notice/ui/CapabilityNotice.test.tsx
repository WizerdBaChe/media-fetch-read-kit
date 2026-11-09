/**
 * The banner above the queue, tested for the moment it exists to cover.
 *
 * A person pastes a link into an app that looks ready and presses 開始. If
 * yt-dlp is not on the machine, everything before this banner told them
 * nothing was wrong. So: it must be there before the click, it must not be
 * dismissible, and it must carry the fix rather than an instruction.
 */

import { render, screen, waitFor } from "@testing-library/react";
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

const { useTools } = await import("@/features/setup-tools/model/store");
const { useSessionStore } = await import("@/entities/session/model/store");
const { CapabilityNotice } = await import("./CapabilityNotice");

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
  useSessionStore.setState({
    reachable: true,
    capabilities: { probe: true, download: true },
    notices: [],
  });
  tools.mockResolvedValue({ tools: [row()] });
});

describe("when a required program is missing", () => {
  it("says so before anything has been tried", async () => {
    render(<CapabilityNotice />);
    expect(await screen.findByTestId("tools-missing")).toHaveTextContent(/還不能下載/);
  });

  it("names the program in words a person can act on", async () => {
    render(<CapabilityNotice />);
    const banner = await screen.findByTestId("tools-missing");
    // Both: the plain-language label is what makes the sentence readable,
    // the real name is what makes it searchable.
    expect(banner).toHaveTextContent(/影片下載引擎/);
    expect(banner).toHaveTextContent(/yt-dlp/);
  });

  it("carries the fix rather than an instruction", async () => {
    render(<CapabilityNotice />);
    const banner = await screen.findByTestId("tools-missing");
    expect(banner.querySelector("button")).toHaveTextContent(/自動安裝/);
  });

  it("cannot be dismissed", async () => {
    // Deliberate: the condition is not an opinion, and it un-renders itself
    // the moment the program is there. A banner that can be closed while
    // the app still cannot download anything is a banner that gets closed.
    render(<CapabilityNotice />);
    const banner = await screen.findByTestId("tools-missing");
    expect(banner.querySelector('[aria-label="關閉提示"]')).toBeNull();
  });

  it("installs everything missing from one press", async () => {
    tools.mockResolvedValue({ tools: [row({ name: "yt-dlp" }), row({ name: "ffmpeg" })] });
    installTool.mockResolvedValue(row({ installed: true, source: "managed" }));
    render(<CapabilityNotice />);
    await screen.findByTestId("tools-missing");

    await userEvent.click(screen.getByRole("button", { name: /自動安裝/ }));

    await waitFor(() => expect(installTool).toHaveBeenCalledTimes(2));
    expect(installTool.mock.calls.map((call) => call[0])).toEqual(["yt-dlp", "ffmpeg"]);
  });

  it("stops after the first failure instead of grinding through the rest", async () => {
    // Two 502s in a row is two error messages for one broken network, and
    // the second one overwrites the first.
    tools.mockResolvedValue({ tools: [row({ name: "yt-dlp" }), row({ name: "ffmpeg" })] });
    installTool.mockRejectedValue(new Error("來源掛了"));
    render(<CapabilityNotice />);
    await screen.findByTestId("tools-missing");

    await userEvent.click(screen.getByRole("button", { name: /自動安裝/ }));

    await waitFor(() => expect(installTool).toHaveBeenCalledTimes(1));
    expect(await screen.findByText(/來源掛了/)).toBeInTheDocument();
  });
});

describe("when nothing is missing", () => {
  it("shows no banner at all", async () => {
    tools.mockResolvedValue({ tools: [row({ installed: true, source: "path" })] });
    render(<CapabilityNotice />);
    await waitFor(() => expect(useTools.getState().tools).not.toBeNull());
    expect(screen.queryByTestId("tools-missing")).toBeNull();
  });

  it("shows no banner while the answer is still unknown", async () => {
    // A red bar that appears for one frame on every launch is a red bar
    // people stop reading.
    tools.mockReturnValue(new Promise(() => {}));
    render(<CapabilityNotice />);
    expect(screen.queryByTestId("tools-missing")).toBeNull();
  });

  it("does not ask the server while it is known to be unreachable", () => {
    // Otherwise the failure produces a second banner about the same fact.
    useSessionStore.setState({ reachable: false });
    render(<CapabilityNotice />);
    expect(tools).not.toHaveBeenCalled();
  });
});
