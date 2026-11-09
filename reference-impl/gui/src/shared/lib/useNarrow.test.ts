/**
 * UAT item 9: the hint was cut off in a narrow window.
 *
 * The box is one row tall by CSS while the textarea declares two rows, so a
 * placeholder that wraps loses its second line rather than growing the field.
 * This pins the width-dependent half; that the short form actually fits is a
 * pixel claim and stays on the manual sheet.
 */

import { renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { NARROW_QUERY, useNarrow } from "./useNarrow";

type Listener = (event: MediaQueryListEvent) => void;

function installMatchMedia(initial: boolean) {
  const listeners: Listener[] = [];
  const list = {
    matches: initial,
    media: NARROW_QUERY,
    addEventListener: (_type: string, fn: Listener) => listeners.push(fn),
    removeEventListener: (_type: string, fn: Listener) => {
      const at = listeners.indexOf(fn);
      if (at >= 0) listeners.splice(at, 1);
    },
  };
  Object.defineProperty(window, "matchMedia", {
    value: vi.fn(() => list),
    configurable: true,
    writable: true,
  });
  return { list, listeners };
}

afterEach(() => {
  Reflect.deleteProperty(window as unknown as Record<string, unknown>, "matchMedia");
});

describe("useNarrow", () => {
  it("reports a narrow window", () => {
    installMatchMedia(true);
    expect(renderHook(() => useNarrow()).result.current).toBe(true);
  });

  it("reports a wide one", () => {
    installMatchMedia(false);
    expect(renderHook(() => useNarrow()).result.current).toBe(false);
  });

  it("says 'not narrow' where the browser cannot answer", () => {
    // jsdom has no matchMedia. The useful default when we cannot tell is the
    // layout with MORE information in it -- a test that never opted into the
    // narrow case should see what a desktop window sees.
    expect(typeof window.matchMedia).toBe("undefined");
    expect(renderHook(() => useNarrow()).result.current).toBe(false);
  });

  it("unsubscribes on unmount", () => {
    // A component that keeps listening after it is gone is how a resize
    // starts setting state on nothing.
    const { listeners } = installMatchMedia(false);
    const { unmount } = renderHook(() => useNarrow());
    expect(listeners).toHaveLength(1);
    unmount();
    expect(listeners).toHaveLength(0);
  });
});
