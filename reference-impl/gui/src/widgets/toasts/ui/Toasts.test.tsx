/**
 * Where a notice lands, and whether it leaves on its own.
 *
 * `fireEvent` and explicit fake timers rather than `userEvent`: the thing
 * under test IS a timer, and `userEvent.setup()` drives its own delays
 * through the same clock. The instrument would be standing in for the
 * subject (P-26, one measurement over).
 */

import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Notice } from "@/shared/api/types";
import { useSessionStore } from "@/entities/session/model/store";
import { CapabilityNotice } from "@/widgets/capability-notice/ui/CapabilityNotice";
import { TOAST_MS, Toasts } from "./Toasts";

vi.mock("@/shared/lib/tabSync", () => ({
  publish: vi.fn(),
  subscribe: vi.fn(() => () => undefined),
}));

const RECEIPT: Notice = {
  level: "info",
  code: "records_removed",
  removed: 3,
  cancelledInFlight: 0,
};
const FAULT: Notice = {
  level: "error",
  code: "server_unreachable",
  message: "無法連線到本機服務",
};

function seed(notices: Notice[]) {
  useSessionStore.setState({
    notices,
    capabilities: { probe: true, download: true },
    reachable: true,
  });
}

beforeEach(() => seed([]));
afterEach(() => vi.useRealTimers());

describe("Toasts", () => {
  it("shows a receipt, in the language the user reads", () => {
    seed([RECEIPT]);
    render(<Toasts />);
    expect(screen.getByText("已移除 3 筆紀錄")).toBeTruthy();
  });

  it("renders nothing at all when there is no receipt", () => {
    seed([FAULT]);
    const { container } = render(<Toasts />);
    // Not an empty box in the corner: an overlay with no content still takes
    // clicks if it is there at all.
    expect(container.innerHTML).toBe("");
  });

  it("takes itself away", () => {
    vi.useFakeTimers();
    seed([RECEIPT]);
    render(<Toasts />);
    expect(screen.queryByText("已移除 3 筆紀錄")).not.toBeNull();

    act(() => {
      vi.advanceTimersByTime(TOAST_MS + 100);
    });
    expect(useSessionStore.getState().notices).toHaveLength(0);
  });

  it("can be dismissed before it expires", () => {
    seed([RECEIPT]);
    render(<Toasts />);
    fireEvent.click(screen.getByRole("button", { name: "關閉提示" }));
    expect(useSessionStore.getState().notices).toHaveLength(0);
  });

  it("announces politely rather than interrupting", () => {
    // A receipt waits for a gap; a fault interrupts. That judgement has to
    // hold for a screen reader too, or it only exists for people who can see
    // the corner.
    seed([RECEIPT]);
    const { container } = render(<Toasts />);
    expect(container.querySelector('[aria-live="polite"]')).not.toBeNull();
    expect(container.querySelector('[role="alert"]')).toBeNull();
  });
});

describe("the banner bar", () => {
  it("keeps a fault, where it cannot fade before it is read", () => {
    seed([FAULT]);
    render(<CapabilityNotice />);
    expect(screen.getByText("無法連線到本機服務")).toBeTruthy();
  });

  it("no longer carries a receipt", () => {
    // The regression this pins: 「已移除 3 筆紀錄」 used to appear in the same
    // full-width bar as "the local service is unreachable", which made news
    // about a deliberate action look like a fault.
    seed([RECEIPT]);
    render(<CapabilityNotice />);
    expect(screen.queryByText("已移除 3 筆紀錄")).toBeNull();
  });

  it("shows a receipt and a fault in their own places, not both in one", () => {
    seed([RECEIPT, FAULT]);
    render(
      <>
        <CapabilityNotice />
        <Toasts />
      </>,
    );
    const banners = document.querySelectorAll(".mfp-banner");
    const toasts = document.querySelectorAll(".mfp-toast");
    expect(banners).toHaveLength(1);
    expect(toasts).toHaveLength(1);
  });
});
