/**
 * Notices: identity, deduplication, and dismissal.
 *
 * Both behaviours here came out of UAT, and both are about the same missing
 * idea — a notice had no identity, only a position in an array:
 *
 *   item 5-19  the same notice appeared TWICE. Nothing deduplicated, and
 *              `useLiveUpdates` runs its effect inside `<StrictMode>`, which
 *              deliberately mounts twice in a development build.
 *   item 5-5   closing a banner in one tab left it open in the other.
 *              Dismissal was by array index, and a second tab numbers its
 *              own list its own way, so an index names nothing over there.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Notice } from "@/shared/api/types";
import { publish } from "@/shared/lib/tabSync";
import { noticeKey, useSessionStore } from "./store";

// Hoisted above the imports by vitest, so `publish` below is the mock.
vi.mock("@/shared/lib/tabSync", () => ({
  publish: vi.fn(),
  subscribe: vi.fn(() => () => undefined),
}));

const REBUILT: Notice = {
  level: "warn",
  code: "queue_rebuilt",
  message: "佇列檔無法讀取，已以空佇列啟動。",
};

function reset() {
  useSessionStore.setState({ notices: [] });
  vi.mocked(publish).mockClear();
}

beforeEach(reset);

describe("noticeKey", () => {
  it("is derived from content, so two tabs agree without coordinating", () => {
    expect(noticeKey({ ...REBUILT })).toBe(noticeKey({ ...REBUILT }));
  });

  it("separates two notices that share a code", () => {
    expect(noticeKey(REBUILT)).not.toBe(noticeKey({ ...REBUILT, message: "別的" }));
  });

  it("contains no control characters", () => {
    // The first version joined with a NUL, which made the source file that
    // held it binary to grep and to diff -- the change became invisible
    // in the one place a human would review it.
    // Character codes rather than a regex: a control-character class in
    // a regex literal is itself an eslint error (no-control-regex),
    // which is the same rule saying the same thing one layer up.
    const codes = [...noticeKey(REBUILT)].map((ch) => ch.charCodeAt(0));
    expect(codes.some((code) => code < 0x20)).toBe(false);
  });
});

describe("pushNotice", () => {
  it("shows the same notice once, however many times it arrives", () => {
    const { pushNotice } = useSessionStore.getState();
    pushNotice({ ...REBUILT });
    pushNotice({ ...REBUILT });
    expect(useSessionStore.getState().notices).toHaveLength(1);
  });

  it("still shows two notices that say different things", () => {
    const { pushNotice } = useSessionStore.getState();
    pushNotice(REBUILT);
    pushNotice({ ...REBUILT, message: "另一件事" });
    expect(useSessionStore.getState().notices).toHaveLength(2);
  });

  it("keeps a live countdown moving rather than collapsing it", () => {
    // Budget waits are pushed repeatedly with a changing number in the
    // sentence. Deduplication is by content, so they must not collapse into
    // one stale line.
    const { pushNotice } = useSessionStore.getState();
    pushNotice({ level: "info", code: "budget_wait", message: "約 9 秒後繼續" });
    pushNotice({ level: "info", code: "budget_wait", message: "約 4 秒後繼續" });
    expect(useSessionStore.getState().notices).toHaveLength(2);
  });

  it("keeps the list bounded", () => {
    const { pushNotice } = useSessionStore.getState();
    for (let n = 0; n < 12; n += 1) {
      pushNotice({ level: "info", code: "n", message: `第 ${n} 件` });
    }
    expect(useSessionStore.getState().notices).toHaveLength(5);
  });
});

describe("dismissNotice", () => {
  it("removes the one named, not the one at that position", () => {
    const { pushNotice, dismissNotice } = useSessionStore.getState();
    pushNotice({ ...REBUILT, message: "第一件" });
    pushNotice({ ...REBUILT, message: "第二件" });
    dismissNotice(noticeKey({ ...REBUILT, message: "第一件" }));

    const left = useSessionStore.getState().notices;
    expect(left).toHaveLength(1);
    expect(left[0]?.message).toBe("第二件");
  });

  it("tells the other tabs", () => {
    const { pushNotice, dismissNotice } = useSessionStore.getState();
    pushNotice(REBUILT);
    dismissNotice(noticeKey(REBUILT));
    expect(publish).toHaveBeenCalledWith({
      type: "notice-dismissed",
      key: noticeKey(REBUILT),
    });
  });

  it("does not echo a dismissal that arrived from another tab", () => {
    // Otherwise two tabs bounce the same message back and forth.
    const { pushNotice, applyRemoteDismiss } = useSessionStore.getState();
    pushNotice(REBUILT);
    applyRemoteDismiss(noticeKey(REBUILT));

    expect(useSessionStore.getState().notices).toHaveLength(0);
    expect(publish).not.toHaveBeenCalled();
  });

  it("ignores a key that names nothing", () => {
    const { pushNotice, applyRemoteDismiss } = useSessionStore.getState();
    pushNotice(REBUILT);
    applyRemoteDismiss("nothing::here");
    expect(useSessionStore.getState().notices).toHaveLength(1);
  });
});
