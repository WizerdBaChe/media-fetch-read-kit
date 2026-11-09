/**
 * The rule this file exists to keep: **no sentence the user reads is written
 * by the server.**
 *
 * A bulk removal used to answer with an English banner in the middle of a
 * Chinese UI, because the sentence was composed in `routes_queue.py` — a
 * module that is English by contract. Translating those strings in place
 * would have fixed those strings; the table below is what stops the next
 * notice being added the same way.
 */

import { describe, expect, it } from "vitest";
import type { Notice } from "@/shared/api/types";
import { presentNotice } from "./notices";

describe("records_removed", () => {
  it("is written here, in the language the user reads", () => {
    const notice: Notice = {
      level: "info",
      code: "records_removed",
      removed: 3,
      cancelledInFlight: 0,
    };
    const { text } = presentNotice(notice);
    expect(text).toBe("已移除 3 筆紀錄");
    // The failure being guarded is prose arriving from the server at all.
    expect(text).not.toMatch(/[A-Za-z]/);
  });

  it("mentions cancelled transfers only when there were some", () => {
    expect(
      presentNotice({
        level: "info",
        code: "records_removed",
        removed: 2,
        cancelledInFlight: 1,
      }).text,
    ).toBe("已移除 2 筆紀錄，並取消 1 筆進行中的傳輸");
  });

  it("survives a server that sends no counts", () => {
    expect(
      presentNotice({ level: "info", code: "records_removed" }).text,
    ).toBe("已移除 0 筆紀錄");
  });
});

describe("formats_excluded", () => {
  it("names each kind and how many, in the language the user reads", () => {
    const { text, tone } = presentNotice({
      level: "info",
      code: "formats_excluded",
      excluded: { storyboard: 4, audio_only: 6 },
    });
    // Fixed order regardless of the JSON's key order: the same fetch must
    // not describe itself two different ways on two runs.
    expect(text).toBe("已排除 分鏡縮圖 4 項、純音訊 6 項：這些不是可下載的影片畫質");
    // A receipt for something the tool did, not a fault the user must act on.
    expect(tone).toBe("toast");
    expect(text).not.toMatch(/[A-Za-z]/);
  });

  it("leaves out a reason that did not happen", () => {
    expect(
      presentNotice({
        level: "info",
        code: "formats_excluded",
        excluded: { storyboard: 2, segmented: 0 },
      }).text,
    ).toBe("已排除 分鏡縮圖 2 項：這些不是可下載的影片畫質");
  });

  it("names an unfamiliar reason rather than dropping it", () => {
    // The server can add a reason before this table learns it. Silently
    // rendering "已排除 ：..." would be worse than an untranslated word.
    expect(
      presentNotice({
        level: "info",
        code: "formats_excluded",
        excluded: { drm_protected: 1 },
      }).text,
    ).toContain("drm_protected 1 項");
  });
});

describe("tone", () => {
  it("makes a receipt a toast", () => {
    expect(presentNotice({ level: "info", code: "records_removed", removed: 1 }).tone).toBe(
      "toast",
    );
  });

  it.each([["warn"], ["error"]] as const)(
    "keeps a %s in the banner, where it cannot fade before it is read",
    (level) => {
      expect(presentNotice({ level, code: "queue_rebuilt", message: "佇列重建" }).tone).toBe(
        "banner",
      );
    },
  );
});

describe("a failure travelling by its error code", () => {
  it("is named by the same table the row uses", () => {
    // Otherwise the banner and the row describe one failure two ways.
    const { text } = presentNotice({ level: "error", code: "link_expired" });
    expect(text).toContain("連結過期");
  });

  it("appends the server's detail rather than replacing the name", () => {
    const { text } = presentNotice({
      level: "error",
      code: "media_transfer_failed",
      detail: "HTTP 403",
    });
    expect(text).toContain("下載失敗");
    expect(text).toContain("HTTP 403");
  });

  it("still says something for a code nobody has mapped", () => {
    const { text } = presentNotice({ level: "error", code: "totally_new_code" });
    expect(text.length).toBeGreaterThan(0);
  });
});

describe("client-generated prose", () => {
  it("is passed through — it is already in the right language", () => {
    const message = "佇列檔無法讀取，已以空佇列啟動。";
    expect(presentNotice({ level: "warn", code: "queue_rebuilt", message }).text).toBe(message);
  });

  it("prefers the table over prose when both arrive", () => {
    // A server that regresses and starts sending a sentence again must not
    // be able to put it on screen.
    const { text } = presentNotice({
      level: "info",
      code: "records_removed",
      removed: 5,
      message: "removed 5 record(s); cancelled 0 in flight",
    });
    expect(text).toBe("已移除 5 筆紀錄");
  });
});
