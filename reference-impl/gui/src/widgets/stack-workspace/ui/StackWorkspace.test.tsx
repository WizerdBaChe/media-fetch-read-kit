/**
 * The workspace, tested for the three claims it makes:
 *
 *   1. it shows the command it is about to run, and that line comes from
 *      the server rather than from a copy of the mapping in here;
 *   2. it says what is still missing instead of only greying the button;
 *   3. a failure arrives with somewhere to look, not just a red line.
 */

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useStackStore } from "@/entities/stack-job/model/store";
import type { StackJob } from "@/shared/api/types";
import { StackWorkspace } from "./StackWorkspace";

const SOURCE = {
  path: "D:/out/clip.mp4",
  width: 1080,
  height: 1920,
  duration: 68.4,
  captions: [] as string[],
};

const stackCommand = vi.fn(async () => ({ command: ["mfp", "stack", SOURCE.path] }));
const startStack = vi.fn();
const stackSources = vi.fn(async () => ({ sources: [SOURCE] }));

vi.mock("@/shared/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/shared/api/client")>();
  return {
    ...actual,
    api: {
      stackCommand: (...args: unknown[]) => stackCommand(...(args as [])),
      startStack: (...args: unknown[]) => startStack(...(args as [])),
      stackSources: (...args: unknown[]) => stackSources(...(args as [])),
      stackFrame: vi.fn(async () => ({
        frameWidth: 1080,
        frameHeight: 1920,
        imageWidth: 960,
        imageHeight: 1707,
        duration: 68.4,
        at: 5,
        image: "data:image/jpeg;base64,AAAA",
      })),
      stackImageUrl: (id: string) => `/v1/stack/${id}/image?kind=result`,
    },
  };
});

function job(overrides: Partial<StackJob> = {}): StackJob {
  return {
    id: "job1",
    state: "COMPLETED",
    request: { video: SOURCE.path },
    command: ["mfp", "stack", SOURCE.path],
    message: null,
    output: "D:/out/clip-stack.jpg",
    preview: null,
    source: "hard",
    strips: 24,
    cuesFound: 30,
    truncated: 0,
    width: 1080,
    height: 5096,
    errorCode: null,
    errorDetail: null,
    errorBundle: null,
    createdAt: "2026-08-23T10:00:00Z",
    finishedAt: "2026-08-23T10:00:30Z",
    ...overrides,
  };
}

beforeEach(() => {
  vi.clearAllMocks();
  useStackStore.setState({ jobs: {}, order: [], currentId: null, lastError: null });
});

describe("StackWorkspace", () => {
  it("resolves what it was opened with, through the server", async () => {
    render(<StackWorkspace initialPath="D:/out" onClose={vi.fn()} />);
    await waitFor(() => expect(stackSources).toHaveBeenCalledWith("D:/out"));
    expect(await screen.findByLabelText("影片檔路徑")).toHaveValue(SOURCE.path);
  });

  it("comes back to the form as it was, without resolving again", async () => {
    /** The other end of 上一步. A return that re-resolved would ask ffprobe
     *  the question the restored form already answers -- and answer it
     *  differently, wiping whatever the reader had typed. */
    const { emptyForm } = await import("@/features/run-stack/model/form");
    render(
      <StackWorkspace
        initialPath="D:/out"
        restore={{
          form: { ...emptyForm("D:/out/clip.mp4"), start: "1:05", end: "1:30" },
          choices: [],
        }}
        onClose={vi.fn()}
      />,
    );

    expect(await screen.findByLabelText("影片檔路徑")).toHaveValue("D:/out/clip.mp4");
    expect(screen.getByLabelText("從")).toHaveValue("1:05");
    expect(stackSources).not.toHaveBeenCalled();
  });

  it("reports what a return would need, as the form changes", async () => {
    const onSnapshot = vi.fn();
    render(<StackWorkspace onSnapshot={onSnapshot} onClose={vi.fn()} />);
    await waitFor(() => expect(onSnapshot).toHaveBeenCalled());

    await userEvent.type(screen.getByLabelText("從"), "9");
    await waitFor(() =>
      expect(onSnapshot).toHaveBeenLastCalledWith(
        expect.objectContaining({ form: expect.objectContaining({ start: "9" }) }),
      ),
    );
  });

  it("opens on the caption file when one sits beside the video", async () => {
    stackSources.mockResolvedValueOnce({
      sources: [{ ...SOURCE, captions: ["D:/out/clip.en.srt"] }],
    });
    render(<StackWorkspace initialPath="D:/out" onClose={vi.fn()} />);
    expect(await screen.findByDisplayValue("D:/out/clip.en.srt")).toBeInTheDocument();
  });

  it("offers a choice when the folder holds more than one video", async () => {
    stackSources.mockResolvedValueOnce({
      sources: [SOURCE, { ...SOURCE, path: "D:/out/clip2.mp4" }],
    });
    render(<StackWorkspace initialPath="D:/out" onClose={vi.fn()} />);
    const list = await screen.findByTestId("source-choices");
    expect(list).toHaveTextContent("clip.mp4");
    expect(list).toHaveTextContent("clip2.mp4");
  });

  it("shows the equivalent command, as the server renders it", async () => {
    render(<StackWorkspace initialPath="D:/out" onClose={vi.fn()} />);
    await waitFor(() => expect(stackCommand).toHaveBeenCalled());
    expect(await screen.findByTestId("stack-command")).toHaveTextContent(
      "mfp stack D:/out/clip.mp4",
    );
  });

  it("says what is missing rather than only grey out the button", async () => {
    render(<StackWorkspace onClose={vi.fn()} />);
    expect(screen.getByTestId("stack-issues")).toHaveTextContent("還沒有選影片");
    expect(screen.getByRole("button", { name: "產生長圖" })).toBeDisabled();
  });

  it("shows a failure with the evidence button, not just a message", () => {
    useStackStore.setState({
      jobs: {
        job1: job({
          state: "FAILED",
          errorCode: "no_subtitle_pixels_in_band",
          errorDetail: "nothing bright in rows 1300-1545",
          errorBundle: "2026-08-23T18-56-51_stack_no_subtitle_pixels_in_band",
          output: null,
        }),
      },
      order: ["job1"],
      currentId: "job1",
    });
    render(<StackWorkspace onClose={vi.fn()} />);
    expect(screen.getByRole("alert")).toHaveTextContent("框選的位置沒有字幕");
    expect(screen.getByRole("button", { name: "開啟這次的錯誤資料" })).toBeEnabled();
  });

  it("shows the produced image and its shape when a job finishes", () => {
    useStackStore.setState({
      jobs: { job1: job() },
      order: ["job1"],
      currentId: "job1",
    });
    render(<StackWorkspace onClose={vi.fn()} />);
    expect(screen.getByText(/24 條/)).toBeInTheDocument();
    expect(screen.getByAltText("產生的引用長圖")).toHaveAttribute(
      "src",
      "/v1/stack/job1/image?kind=result",
    );
  });

  it("offers stop only while something is running", () => {
    useStackStore.setState({
      jobs: { job1: job({ state: "RUNNING", message: "掃描中", output: null }) },
      order: ["job1"],
      currentId: "job1",
    });
    render(<StackWorkspace onClose={vi.fn()} />);
    expect(screen.getByRole("button", { name: "停止" })).toBeInTheDocument();
    expect(screen.getByText("掃描中")).toBeInTheDocument();
  });

  it("goes back to the queue without touching the job", async () => {
    const onClose = vi.fn();
    render(<StackWorkspace onClose={onClose} />);
    await userEvent.click(screen.getByRole("button", { name: "← 回到佇列" }));
    expect(onClose).toHaveBeenCalled();
  });
});
