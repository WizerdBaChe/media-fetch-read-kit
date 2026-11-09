import { describe, expect, it } from "vitest";
import { bringToFront, type FocusableWindow } from "./focus.js";

/** Records the order of calls; state is settable so each case can pose a
 *  different way of not being in front. */
function fakeWindow(state: { minimized?: boolean; visible?: boolean } = {}) {
  const calls: string[] = [];
  let minimized = state.minimized ?? false;
  let visible = state.visible ?? true;
  const window: FocusableWindow = {
    isMinimized: () => minimized,
    isVisible: () => visible,
    restore: () => {
      minimized = false;
      calls.push("restore");
    },
    show: () => {
      visible = true;
      calls.push("show");
    },
    moveTop: () => calls.push("moveTop"),
    focus: () => calls.push("focus"),
    setAlwaysOnTop: (flag: boolean) => calls.push(flag ? "onTop:on" : "onTop:off"),
  };
  return { window, calls };
}

describe("bringToFront", () => {
  it("passes through the topmost band, and does not stay there", () => {
    // Measured, not assumed: with `moveTop` alone a second launch failed to
    // reach the foreground within 25 s on BOTH shells. Windows restricts a
    // background process from placing a window above the foreground one in
    // the normal band; the topmost band is not restricted the same way. A
    // window left pinned over every other application is a worse bug than
    // the one being fixed, so the flag must come back off.
    const { window, calls } = fakeWindow();
    bringToFront(window);
    expect(calls).toContain("onTop:on");
    expect(calls.at(-1)).toBe("onTop:off");
    expect(calls.indexOf("onTop:on")).toBeLessThan(calls.indexOf("focus"));
  });

  it("raises the z-order, not only the focus", () => {
    // The regression this file exists for. `focus()` on its own is what the
    // second launch used to do, and Windows answered it with a taskbar
    // flash. If `moveTop` ever drops out of the sequence the window stops
    // coming to the front again, and nothing else in the suite would notice.
    const { window, calls } = fakeWindow();
    bringToFront(window);
    expect(calls).toContain("moveTop");
    expect(calls.indexOf("moveTop")).toBeLessThan(calls.indexOf("focus"));
  });

  it("restores a minimized window before moving it", () => {
    const { window, calls } = fakeWindow({ minimized: true });
    bringToFront(window);
    expect(calls).toEqual(["restore", "onTop:on", "moveTop", "focus", "onTop:off"]);
  });

  it("shows a hidden window before moving it", () => {
    const { window, calls } = fakeWindow({ visible: false });
    bringToFront(window);
    expect(calls).toEqual(["show", "onTop:on", "moveTop", "focus", "onTop:off"]);
  });

  it("leaves an already-visible window alone apart from raising it", () => {
    const { window, calls } = fakeWindow();
    bringToFront(window);
    expect(calls).toEqual(["onTop:on", "moveTop", "focus", "onTop:off"]);
  });

  it("handles a window that is both minimized and hidden", () => {
    const { window, calls } = fakeWindow({ minimized: true, visible: false });
    bringToFront(window);
    expect(calls).toEqual(["restore", "show", "onTop:on", "moveTop", "focus", "onTop:off"]);
  });
});
