/**
 * The one-time explanations, tested for the two ways a help system turns
 * into an annoyance.
 *
 * **Showing something that has been seen.** Somebody told how 逐字稿 works
 * on every launch learns to dismiss the dialog without reading it, and then
 * the one time it matters they dismiss that too.
 *
 * **Showing everything to somebody who has used the app for a month**, which
 * is what a failed `GET /guides` would do if "unknown" were treated as
 * "seen nothing". The null state is the whole reason `seen` is not just an
 * array.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";

const guides = vi.fn();
const markGuideSeen = vi.fn();
const resetGuides = vi.fn();

vi.mock("@/shared/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/shared/api/client")>();
  return {
    ...actual,
    api: {
      guides: () => guides(),
      markGuideSeen: (id: string) => markGuideSeen(id),
      resetGuides: () => resetGuides(),
    },
  };
});

const { useOnboarding } = await import("./store");

beforeEach(() => {
  vi.clearAllMocks();
  useOnboarding.setState({ seen: null, openNow: null });
  markGuideSeen.mockResolvedValue({ seen: [] });
});

describe("before the server has answered", () => {
  it("shows nothing at all", () => {
    // Not "shows everything". A first-run dialog that flashes for the
    // fraction of a second before the answer arrives is a UI people learn
    // to ignore, and one shown to a month-old user is simply wrong.
    expect(useOnboarding.getState().shouldShow("first-run")).toBe(false);
  });
});

describe("after it has", () => {
  it("shows a guide that has not been seen", async () => {
    guides.mockResolvedValue({ seen: [] });
    await useOnboarding.getState().load();
    expect(useOnboarding.getState().shouldShow("first-run")).toBe(true);
  });

  it("does not show one that has", async () => {
    guides.mockResolvedValue({ seen: ["first-run"] });
    await useOnboarding.getState().load();
    expect(useOnboarding.getState().shouldShow("first-run")).toBe(false);
    expect(useOnboarding.getState().shouldShow("demo-guide")).toBe(true);
  });

  it("shows nothing when the request failed", async () => {
    // A guide is help, never a gate. One failed request must not hand an
    // experienced user the first-run dialog.
    guides.mockRejectedValue(new Error("unreachable"));
    await useOnboarding.getState().load();
    expect(useOnboarding.getState().shouldShow("first-run")).toBe(false);
  });
});

describe("dismissing", () => {
  it("closes on the click, not on the round trip", () => {
    // A modal that lingers for a network hop reads as a control that did
    // not take, and the second click lands on whatever is underneath.
    useOnboarding.setState({ seen: [] });
    useOnboarding.getState().dismiss("demo-guide");
    expect(useOnboarding.getState().shouldShow("demo-guide")).toBe(false);
    expect(markGuideSeen).toHaveBeenCalledWith("demo-guide");
  });

  it("survives a failed write without breaking anything", async () => {
    markGuideSeen.mockRejectedValue(new Error("unreachable"));
    useOnboarding.setState({ seen: [] });
    useOnboarding.getState().dismiss("demo-guide");
    await new Promise((resolve) => setTimeout(resolve, 0));
    // The worst case is being shown one explanation a second time next
    // launch, which is not worth blocking a click on.
    expect(useOnboarding.getState().shouldShow("demo-guide")).toBe(false);
  });

  it("does not record the same id twice", () => {
    useOnboarding.setState({ seen: ["demo-guide"] });
    useOnboarding.getState().dismiss("demo-guide");
    expect(useOnboarding.getState().seen).toEqual(["demo-guide"]);
  });
});

describe("opening one on purpose", () => {
  it("overrides having seen it", () => {
    useOnboarding.setState({ seen: ["demo-guide"] });
    useOnboarding.getState().open("demo-guide");
    expect(useOnboarding.getState().shouldShow("demo-guide")).toBe(true);
  });

  it("closes again without un-seeing it", () => {
    useOnboarding.setState({ seen: ["demo-guide"], openNow: "demo-guide" });
    useOnboarding.getState().dismiss("demo-guide");
    expect(useOnboarding.getState().openNow).toBeNull();
    expect(useOnboarding.getState().shouldShow("demo-guide")).toBe(false);
  });

  it("only opens the one asked for", () => {
    useOnboarding.setState({ seen: ["demo-guide", "brief"] });
    useOnboarding.getState().open("demo-guide");
    expect(useOnboarding.getState().shouldShow("brief")).toBe(false);
  });
});

describe("resetting", () => {
  it("brings them all back", async () => {
    resetGuides.mockResolvedValue({ seen: [] });
    useOnboarding.setState({ seen: ["first-run", "demo-guide"] });
    await useOnboarding.getState().resetAll();
    expect(useOnboarding.getState().shouldShow("demo-guide")).toBe(true);
  });
});
