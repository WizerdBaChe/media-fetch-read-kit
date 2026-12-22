/**
 * The tools store, tested for the states a first-time user cannot get out of.
 *
 * The first is not getting STUCK: `installing` must clear on a failed call,
 * or every install button on the page stays disabled until the app is
 * restarted -- and the person this feature exists for has just met their
 * first error message and does not know that restarting is an option.
 *
 * The second is arithmetic on a denominator that may not be there. This
 * project's recurring defect is a path that produces a confident number
 * instead of admitting it has none (P-41), and a progress line reading
 * 「下載中 NaN%」 is that defect wearing its most visible face.
 *
 * The third is `missingTools` being a plain function. That is not a style
 * choice -- see the note on it -- and this file pins the behaviour so a
 * later refactor back into a selector fails here rather than in a render
 * loop nobody can read a stack trace out of.
 */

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

const { TOOL_COPY, describeProgress, describeSource, missingTools, useTools } =
  await import("./store");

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
  tools.mockResolvedValue({ tools: [] });
});

describe("loading", () => {
  it("keeps the list null when the server cannot be reached", async () => {
    tools.mockRejectedValue(new Error("server unreachable"));
    await useTools.getState().load();
    // Not an empty list: `missingTools(null)` is empty too, and an empty
    // list would render the banner's absence as "nothing is missing" on a
    // machine where nothing is known.
    expect(useTools.getState().tools).toBeNull();
    expect(useTools.getState().error).toMatch(/unreachable/);
  });
});

describe("installing", () => {
  it("clears the busy flag when the install fails", async () => {
    installTool.mockRejectedValue(new Error("來源掛了"));
    const ok = await useTools.getState().install("yt-dlp");
    expect(ok).toBe(false);
    expect(useTools.getState().installing).toBeNull();
  });

  it("keeps the failure on screen when the refresh that follows it succeeds", async () => {
    /**
     * A defect this file caught on its first run. `install` ends by
     * re-reading the tool list, that read succeeds, and a successful read
     * used to clear `error` -- so the sentence explaining why the install
     * stopped was wiped one microtask after being written. The user pressed
     * a button, watched nothing happen, and was told nothing.
     */
    installTool.mockRejectedValue(new Error("來源掛了"));
    await useTools.getState().install("yt-dlp");
    // Let the trailing refresh land before asking.
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(useTools.getState().error).toMatch(/來源掛了/);
  });

  it("replaces only the row it installed", async () => {
    useTools.setState({
      tools: [row({ name: "yt-dlp" }), row({ name: "ffmpeg", installed: true })],
    });
    installTool.mockResolvedValue(row({ name: "yt-dlp", installed: true, source: "managed" }));
    tools.mockResolvedValue({
      tools: [
        row({ name: "yt-dlp", installed: true, source: "managed" }),
        row({ name: "ffmpeg", installed: true }),
      ],
    });

    await useTools.getState().install("yt-dlp");

    const after = useTools.getState().tools ?? [];
    expect(after.find((tool) => tool.name === "yt-dlp")?.source).toBe("managed");
    expect(after.find((tool) => tool.name === "ffmpeg")?.installed).toBe(true);
  });

  it("re-reads the list afterwards", async () => {
    // Installing ffmpeg also places ffprobe, and a failed install can still
    // have changed the disk. The panel has to show what IS.
    installTool.mockResolvedValue(row({ installed: true }));
    await useTools.getState().install("yt-dlp");
    expect(tools).toHaveBeenCalled();
  });
});

describe("removing the copy this program installed", () => {
  it("replaces the row with what came back", async () => {
    useTools.setState({ tools: [row({ name: "yt-dlp", installed: true, source: "managed" })] });
    removeTool.mockResolvedValue(row({ name: "yt-dlp", installed: false, source: "none" }));

    await useTools.getState().remove("yt-dlp");

    expect(useTools.getState().tools?.[0]?.installed).toBe(false);
  });

  it("re-reads the list rather than splicing in a shape it cannot use", async () => {
    // P-72, in the place that had no test at all until F11's confirmation
    // dialog needed one: an older sidecar answers `{}`, and putting that in
    // the list gives the row renderer an `undefined` to read `.name` off --
    // which unmounts the panel that is showing it.
    useTools.setState({ tools: [row({ name: "yt-dlp", installed: true, source: "managed" })] });
    removeTool.mockResolvedValue(undefined);
    tools.mockResolvedValue({ tools: [row({ name: "yt-dlp", installed: false })] });

    await useTools.getState().remove("yt-dlp");

    expect(useTools.getState().tools).toEqual([
      expect.objectContaining({ name: "yt-dlp", installed: false }),
    ]);
    expect(tools).toHaveBeenCalled();
  });

  it("keeps the list and reports the failure when the call throws", async () => {
    const before = [row({ name: "yt-dlp", installed: true, source: "managed" })];
    useTools.setState({ tools: before });
    removeTool.mockRejectedValue(new Error("in use by another process"));

    await useTools.getState().remove("yt-dlp");

    expect(useTools.getState().tools).toEqual(before);
    expect(useTools.getState().error).toContain("in use");
  });
});

describe("describeProgress", () => {
  it("says what is happening before the first byte", () => {
    expect(describeProgress({ tool: "ffmpeg", phase: "resolving", detail: "gyan.dev" })).toMatch(
      /gyan\.dev/,
    );
  });

  it("renders a percentage when there is a denominator", () => {
    const line = describeProgress({
      tool: "ffmpeg", phase: "downloading", bytes: 52428800, total: 104857600,
    });
    expect(line).toMatch(/50%/);
  });

  it("never invents a percentage without one", () => {
    const line = describeProgress({ tool: "ffmpeg", phase: "downloading", bytes: 1048576 });
    expect(line).not.toMatch(/%/);
    expect(line).toMatch(/1 MB/);
  });

  it("is null when nothing is happening", () => {
    expect(describeProgress(null)).toBeNull();
  });
});

describe("describeSource", () => {
  it("distinguishes the copy we installed from the one on PATH", () => {
    // The whole reason the field exists: these two are both 「已安裝」 and
    // only one of them is what runs.
    expect(describeSource(row({ installed: true, source: "managed" }))).not.toEqual(
      describeSource(row({ installed: true, source: "path" })),
    );
  });

  it("says 尚未安裝 for a program that is not there", () => {
    expect(describeSource(row())).toBe("尚未安裝");
  });
});

describe("TOOL_COPY", () => {
  it("says X's picture and text posts need Chrome", () => {
    // They are read from the page. Both sentences said X never needs it, for
    // two releases after the text posts did.
    for (const line of [TOOL_COPY.chrome?.purpose, TOOL_COPY.chrome?.missing]) {
      expect(line).toContain("X 的圖片和純文字貼文");
    }
  });
});

describe("missingTools", () => {
  it("is empty while nothing is known", () => {
    expect(missingTools(null)).toEqual([]);
  });

  it("never offers Chrome, which no button here can install", () => {
    const list = missingTools([
      row({ name: "yt-dlp" }),
      row({ name: "chrome", manageable: false }),
    ]);
    expect(list.map((tool) => tool.name)).toEqual(["yt-dlp"]);
  });

  it("returns a fresh array, which is why it is not a selector", () => {
    const list = [row({ name: "yt-dlp" })];
    expect(missingTools(list)).not.toBe(missingTools(list));
  });
});
