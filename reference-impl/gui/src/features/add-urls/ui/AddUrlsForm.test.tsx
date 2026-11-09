import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { AppConfig, ParseReport, ParseResult } from "@/shared/api/types";
import { useTaskStore } from "@/entities/task/model/store";
import { useConfigStore } from "@/entities/config/model/store";
import { AddUrlsForm } from "./AddUrlsForm";

vi.mock("@/shared/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/shared/api/client")>();
  return {
    ...actual,
    api: { parseInput: vi.fn(), addTasks: vi.fn(), listTasks: vi.fn() },
  };
});

const { api, ApiError } = await import("@/shared/api/client");

const EMPTY: ParseReport = {
  glued: 0,
  extracted: 0,
  trackingStripped: [],
  duplicatesInBatch: 0,
  alreadyInQueue: 0,
  unrecognized: [],
};

const item = (postId: string) => ({
  platform: "instagram" as const,
  postId,
  canonicalUrl: `https://www.instagram.com/p/${postId}/`,
  sourceUrl: `https://www.instagram.com/p/${postId}/`,
  hintIndex: null,
});

const parsed = (ids: string[], report: Partial<ParseReport> = {}): ParseResult => ({
  items: ids.map(item),
  report: { ...EMPTY, ...report },
});

function mockParse(result: ParseResult) {
  vi.mocked(api.parseInput).mockResolvedValue(result);
  vi.mocked(api.addTasks).mockResolvedValue({ tasks: [], report: result.report });
}

const box = () => screen.getByLabelText("貼上網址");

const config = (writeSubs: boolean): AppConfig => ({
  schemaVersion: 1,
  outputRoot: "D:/output/MediaGrabbed",
  policy: "best",
  writeSubs,
  autoClearDays: 3,
  logRetentionDays: 3,
  chrome: { visible: false, executablePath: null, profileDir: null },
  serve: { host: "127.0.0.1", port: 47821 },
});

beforeEach(() => {
  vi.clearAllMocks();
  useTaskStore.setState({ tasks: {}, loaded: true, lastError: null });
  useConfigStore.setState({ config: config(false), lastError: null });
});

describe("AddUrlsForm", () => {
  it("adds a single clean link with no dialog — the fast path stays one click", async () => {
    mockParse(parsed(["ABC"]));
    render(<AddUrlsForm />);

    await userEvent.type(box(), "https://www.instagram.com/p/ABC/");
    await userEvent.click(screen.getByRole("button", { name: "加入佇列" }));

    await waitFor(() => expect(api.addTasks).toHaveBeenCalledOnce());
    expect(screen.queryByTestId("parse-preview")).not.toBeInTheDocument();
  });

  it("still reports cosmetic cleanup on the fast path (INV-7)", async () => {
    mockParse(parsed(["ABC"], { trackingStripped: ["igsh"] }));
    render(<AddUrlsForm />);

    await userEvent.type(box(), "https://www.instagram.com/p/ABC/?igsh=x");
    await userEvent.click(screen.getByRole("button", { name: "加入佇列" }));

    await waitFor(() => expect(screen.getByTestId("add-note").textContent).toContain("igsh"));
  });

  it("opens the dialog for a multi-result paste instead of growing the field", async () => {
    mockParse(parsed(["ABC", "DEF"], { glued: 1 }));
    render(<AddUrlsForm />);

    await userEvent.type(box(), "two urls");
    await userEvent.click(screen.getByRole("button", { name: "加入佇列" }));

    const dialog = await screen.findByTestId("parse-preview");
    expect(dialog.textContent).toContain("找到 2 個項目");
    expect(dialog.textContent).toContain("切開 1 個黏在一起的網址");
    // Nothing is committed until the user says so.
    expect(api.addTasks).not.toHaveBeenCalled();
  });

  it("commits only after the dialog is confirmed", async () => {
    mockParse(parsed(["ABC", "DEF"]));
    render(<AddUrlsForm />);

    await userEvent.type(box(), "two urls");
    await userEvent.click(screen.getByRole("button", { name: "加入佇列" }));
    await userEvent.click(await screen.findByRole("button", { name: /加入佇列（2）/ }));

    await waitFor(() => expect(api.addTasks).toHaveBeenCalledOnce());
  });

  it("cancelling the dialog adds nothing and keeps the text", async () => {
    mockParse(parsed(["ABC", "DEF"]));
    render(<AddUrlsForm />);

    await userEvent.type(box(), "two urls");
    await userEvent.click(screen.getByRole("button", { name: "加入佇列" }));
    await userEvent.click(await screen.findByRole("button", { name: "取消" }));

    expect(api.addTasks).not.toHaveBeenCalled();
    expect(box()).toHaveValue("two urls");
  });

  describe("the keyboard's way through the dialog (F10)", () => {
    /**
     * The reader arrives here having just pressed Enter in the textarea, and
     * the dialog used to open with focus still in it: pressing Enter again
     * re-submitted the box, and Escape did nothing. Two extra steps for a
     * keyboard, and one of them looked like the app ignoring the key.
     */
    async function openIt() {
      mockParse(parsed(["ABC", "DEF"]));
      render(<AddUrlsForm />);
      await userEvent.type(box(), "two urls");
      const trigger = screen.getByRole("button", { name: "加入佇列" });
      await userEvent.click(trigger);
      await screen.findByTestId("parse-preview");
      return trigger;
    }

    it("puts focus inside the dialog rather than leaving it in the box", async () => {
      await openIt();
      const dialog = screen.getByTestId("parse-preview");
      expect(dialog.contains(document.activeElement)).toBe(true);
      expect(document.activeElement).toBe(screen.getByRole("button", { name: "取消" }));
    });

    it("treats Escape as 取消, adding nothing and keeping the text", async () => {
      await openIt();
      await userEvent.keyboard("{Escape}");
      expect(screen.queryByTestId("parse-preview")).not.toBeInTheDocument();
      expect(api.addTasks).not.toHaveBeenCalled();
      // 保留 (工程可判定清單 #3): cancelling keeps what a person pasted.
      expect(box()).toHaveValue("two urls");
    });

    it("gives focus back to the control that opened it", async () => {
      const trigger = await openIt();
      await userEvent.keyboard("{Escape}");
      expect(document.activeElement).toBe(trigger);
    });

    it("still cancels on a backdrop click", async () => {
      await openIt();
      await userEvent.click(document.querySelector(".mfp-modal__backdrop")!);
      expect(screen.queryByTestId("parse-preview")).not.toBeInTheDocument();
      expect(api.addTasks).not.toHaveBeenCalled();
    });
  });

  it("says so when nothing usable was found, and KEEPS the text", async () => {
    mockParse(parsed([], { unrecognized: ["這段完全沒有網址"] }));
    render(<AddUrlsForm />);

    await userEvent.type(box(), "這段完全沒有網址");
    await userEvent.click(screen.getByRole("button", { name: "加入佇列" }));

    const dialog = await screen.findByTestId("parse-preview");
    expect(dialog.textContent).toContain("沒有找到可用的網址");
    expect(dialog.textContent).toContain("這段完全沒有網址");
    // The user's text is the only copy of it.
    expect(box()).toHaveValue("這段完全沒有網址");
    expect(screen.queryByRole("button", { name: /加入佇列（/ })).not.toBeInTheDocument();
  });

  it("clears the box only after something actually entered the queue", async () => {
    mockParse(parsed(["ABC"]));
    render(<AddUrlsForm />);

    await userEvent.type(box(), "https://www.instagram.com/p/ABC/");
    await userEvent.click(screen.getByRole("button", { name: "加入佇列" }));

    await waitFor(() => expect(box()).toHaveValue(""));
  });

  it("keeps the text when the add fails", async () => {
    vi.mocked(api.parseInput).mockResolvedValue(parsed(["ABC"]));
    vi.mocked(api.addTasks).mockRejectedValue(new ApiError("server_unreachable", "down", 0));
    render(<AddUrlsForm />);

    await userEvent.type(box(), "https://www.instagram.com/p/ABC/");
    await userEvent.click(screen.getByRole("button", { name: "加入佇列" }));

    await waitFor(() => expect(useTaskStore.getState().lastError).not.toBeNull());
    expect(box()).toHaveValue("https://www.instagram.com/p/ABC/");
  });

  it("does not submit an empty box", async () => {
    render(<AddUrlsForm />);
    expect(screen.getByRole("button", { name: "加入佇列" })).toBeDisabled();
    await userEvent.type(box(), "   ");
    expect(screen.getByRole("button", { name: "加入佇列" })).toBeDisabled();
    expect(api.parseInput).not.toHaveBeenCalled();
  });

  it("Enter submits and Shift+Enter does not", async () => {
    mockParse(parsed(["ABC"]));
    render(<AddUrlsForm />);

    await userEvent.type(box(), "https://www.instagram.com/p/ABC/{Shift>}{Enter}{/Shift}");
    expect(api.parseInput).not.toHaveBeenCalled();

    await userEvent.type(box(), "{Enter}");
    await waitFor(() => expect(api.parseInput).toHaveBeenCalled());
  });

  it("the input cannot be resized by dragging", () => {
    render(<AddUrlsForm />);
    // A drag handle invites fixing a layout problem by hand; the dialog is
    // the answer for long input instead.
    expect(box()).toHaveClass("mfp-add__input");
    expect(box().tagName).toBe("TEXTAREA");
    expect(box()).not.toHaveAttribute("style");
  });
});

/**
 * The per-paste 一併存字幕 override (rung 1 for the collapse rule).
 *
 * Three ticks and two global defaults would be six cases; the state that
 * actually decides what goes on the wire is (global default × what the box
 * shows), which is finite and enumerated here in full — off/unticked,
 * off/ticked, on/unticked, on/ticked, plus the untouched case that must send
 * `null` rather than the value it happens to be displaying. That last one is
 * the whole point: an untouched box means 「沒有意見」, and a row that inherits
 * still follows the global setting after the user changes it.
 */
describe("一併存字幕, for this paste only", () => {
  const tick = () => screen.getByLabelText("一併存字幕") as HTMLInputElement;

  async function addOne() {
    await userEvent.type(box(), "https://www.instagram.com/p/ABC/");
    await userEvent.click(screen.getByRole("button", { name: "加入佇列" }));
  }

  it("sends null when nobody touched it, so the rows keep following the setting", async () => {
    mockParse(parsed(["ABC"]));
    render(<AddUrlsForm />);

    await addOne();

    await waitFor(() => expect(api.addTasks).toHaveBeenCalledOnce());
    expect(api.addTasks).toHaveBeenCalledWith("https://www.instagram.com/p/ABC/", null);
  });

  it("shows the global setting rather than starting from off", async () => {
    useConfigStore.setState({ config: config(true) });
    render(<AddUrlsForm />);

    expect(tick().checked).toBe(true);
  });

  it("pins it on for this paste when the setting is off", async () => {
    mockParse(parsed(["ABC"]));
    render(<AddUrlsForm />);

    await userEvent.click(tick());
    await addOne();

    await waitFor(() => expect(api.addTasks).toHaveBeenCalledOnce());
    expect(api.addTasks).toHaveBeenCalledWith("https://www.instagram.com/p/ABC/", true);
  });

  it("pins it OFF for this paste when the setting is on", async () => {
    // `false` is a real answer, not an absent one — the whole reason the wire
    // field is tri-state rather than a boolean.
    useConfigStore.setState({ config: config(true) });
    mockParse(parsed(["ABC"]));
    render(<AddUrlsForm />);

    await userEvent.click(tick());
    await addOne();

    await waitFor(() => expect(api.addTasks).toHaveBeenCalledOnce());
    expect(api.addTasks).toHaveBeenCalledWith("https://www.instagram.com/p/ABC/", false);
  });

  it("collapses to null again when the tick lands back on the global value", async () => {
    // Two identical-looking ticks must not mean two different things: a box
    // that agrees with the setting means the rows follow the setting.
    mockParse(parsed(["ABC"]));
    render(<AddUrlsForm />);

    await userEvent.click(tick());
    await userEvent.click(tick());
    await addOne();

    await waitFor(() => expect(api.addTasks).toHaveBeenCalledOnce());
    expect(api.addTasks).toHaveBeenCalledWith("https://www.instagram.com/p/ABC/", null);
  });

  it("drops the override once the paste it belonged to went in", async () => {
    mockParse(parsed(["ABC"]));
    render(<AddUrlsForm />);

    await userEvent.click(tick());
    await addOne();

    await waitFor(() => expect(box()).toHaveValue(""));
    // A tick left standing from three pastes ago is a pin nobody remembers
    // setting; 「always」 lives in the settings panel.
    expect(tick().checked).toBe(false);
  });

  it("keeps the override when the add failed, exactly like the text", async () => {
    vi.mocked(api.parseInput).mockResolvedValue(parsed(["ABC"]));
    vi.mocked(api.addTasks).mockRejectedValue(new ApiError("server_unreachable", "down", 0));
    render(<AddUrlsForm />);

    await userEvent.click(tick());
    await addOne();

    await waitFor(() => expect(useTaskStore.getState().lastError).not.toBeNull());
    expect(tick().checked).toBe(true);
    expect(box()).toHaveValue("https://www.instagram.com/p/ABC/");
  });

  it("survives the confirmation dialog rather than being reset by it", async () => {
    mockParse(parsed(["ABC", "DEF"]));
    render(<AddUrlsForm />);

    await userEvent.click(tick());
    await userEvent.type(box(), "two urls");
    await userEvent.click(screen.getByRole("button", { name: "加入佇列" }));
    await userEvent.click(await screen.findByRole("button", { name: /加入佇列（2）/ }));

    await waitFor(() => expect(api.addTasks).toHaveBeenCalledOnce());
    expect(api.addTasks).toHaveBeenCalledWith("two urls", true);
  });
});

describe("a link this machine cannot fetch", () => {
  const BLOCKED = {
    platform: "youtube" as const,
    reason: "ytdlp_below_minimum",
    url: "https://www.youtube.com/watch?v=demoVideo01",
  };

  it("never takes the fast path, even as the only thing pasted", async () => {
    // The fast path exists to save one click on a clean single link. Here
    // it would silently drop the user's only link instead.
    mockParse(parsed([], { blocked: [BLOCKED] }));
    render(<AddUrlsForm />);

    await userEvent.type(box(), BLOCKED.url);
    await userEvent.click(screen.getByRole("button", { name: "加入佇列" }));

    const dialog = await screen.findByTestId("parse-preview");
    expect(dialog).toBeInTheDocument();
    expect(api.addTasks).not.toHaveBeenCalled();
  });

  it("says why, and what would lift it", async () => {
    mockParse(parsed([], { blocked: [BLOCKED] }));
    render(<AddUrlsForm />);

    await userEvent.type(box(), BLOCKED.url);
    await userEvent.click(screen.getByRole("button", { name: "加入佇列" }));

    const blocked = await screen.findByTestId("preview-blocked");
    expect(blocked).toHaveTextContent("yt-dlp 版本過舊");
    expect(blocked).toHaveTextContent("更新 yt-dlp");
    // The user's own URL back, so they can tell which link it was.
    expect(blocked).toHaveTextContent(BLOCKED.url);
  });

  it("does not call it 沒有找到可用的網址", async () => {
    // We found the URL and understood it perfectly. Blaming the clipboard
    // would send the user looking for a fault that is on this machine.
    mockParse(parsed([], { blocked: [BLOCKED] }));
    render(<AddUrlsForm />);

    await userEvent.type(box(), BLOCKED.url);
    await userEvent.click(screen.getByRole("button", { name: "加入佇列" }));

    const dialog = await screen.findByTestId("parse-preview");
    expect(dialog.textContent).toContain("沒有可以加入的項目");
    expect(dialog.textContent).not.toContain("沒有找到可用的網址");
  });

  it("keeps the rest of the paste addable", async () => {
    mockParse(parsed(["ABC", "DEF"], { blocked: [BLOCKED] }));
    render(<AddUrlsForm />);

    await userEvent.type(box(), "two good links and a blocked one");
    await userEvent.click(screen.getByRole("button", { name: "加入佇列" }));

    const dialog = await screen.findByTestId("parse-preview");
    expect(dialog.textContent).toContain("找到 2 個項目");
    expect(screen.getByRole("button", { name: /加入佇列（2）/ })).toBeEnabled();
  });

  it("explains a reason code it has never seen instead of dropping it silently", async () => {
    mockParse(parsed([], { blocked: [{ ...BLOCKED, reason: "something_new" }] }));
    render(<AddUrlsForm />);

    await userEvent.type(box(), BLOCKED.url);
    await userEvent.click(screen.getByRole("button", { name: "加入佇列" }));

    expect(await screen.findByTestId("preview-blocked")).toHaveTextContent("something_new");
  });
});
