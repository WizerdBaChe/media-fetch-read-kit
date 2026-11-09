/**
 * The band picker: the coordinate maths, and the keyboard path.
 *
 * The maths is what makes the picker trustworthy -- a handle that reports
 * one row and sends another is worse than typing numbers -- so it is
 * asserted through the accessible value rather than through pixels.
 */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { RoiPicker, defaultBand, formatRoi, parseRoi } from "./RoiPicker";

const SHOT = {
  frameWidth: 1080,
  frameHeight: 1920,
  imageWidth: 960,
  imageHeight: 1707,
  duration: 68.4,
  at: 5,
  image: "data:image/jpeg;base64,AAAA",
};

vi.mock("@/shared/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/shared/api/client")>();
  return { ...actual, api: { stackFrame: vi.fn(async () => SHOT) } };
});

describe("parseRoi / formatRoi", () => {
  it("round-trips a band", () => {
    expect(formatRoi(parseRoi("1300:1545")!)).toBe("1300:1545");
  });

  it.each(["", "1300", "abc:def", "1545:1300", "100:100"])(
    "refuses %s rather than inventing a band",
    (value) => {
      expect(parseRoi(value)).toBeNull();
    },
  );

  it("puts an unaimed band low in the frame, where subtitles usually are", () => {
    const band = defaultBand(1920);
    expect(band.top).toBeGreaterThan(1920 * 0.6);
    expect(band.bottom).toBeLessThanOrEqual(1920);
    expect(band.bottom).toBeGreaterThan(band.top);
  });
});

describe("RoiPicker", () => {
  beforeEach(() => vi.clearAllMocks());

  function setup(value: string | null = "1300:1545") {
    const onChange = vi.fn();
    render(
      <RoiPicker
        video="C:/v.mp4"
        value={value}
        onChange={onChange}
        at="0:05"
        onAtChange={vi.fn()}
      />,
    );
    return { onChange };
  }

  it("reports the band in the video's own pixels, not the image's", async () => {
    setup();
    // 1920 is the frame height; 1707 is what the browser lays out. `--roi`
    // is in the former, and a handle that reported the latter would send a
    // band 11% too high.
    const top = await screen.findByTestId("roi-handle-top");
    expect(top).toHaveAttribute("aria-valuenow", "1300");
    expect(top).toHaveAttribute("aria-valuemax", "1920");
  });

  it("proposes a band when none was chosen, instead of leaving it empty", async () => {
    const { onChange } = setup(null);
    await waitFor(() => expect(onChange).toHaveBeenCalled());
    expect(parseRoi(onChange.mock.calls[0]![0])).not.toBeNull();
  });

  it("moves an edge with the arrow keys", async () => {
    const { onChange } = setup();
    const top = await screen.findByTestId("roi-handle-top");
    top.focus();
    await userEvent.keyboard("{ArrowDown}");
    expect(onChange).toHaveBeenCalledWith("1305:1545");
  });

  it("takes a bigger step with shift, for crossing a frame quickly", async () => {
    const { onChange } = setup();
    const bottom = await screen.findByTestId("roi-handle-bottom");
    bottom.focus();
    await userEvent.keyboard("{Shift>}{ArrowDown}{/Shift}");
    expect(onChange).toHaveBeenCalledWith("1300:1570");
  });

  it("never lets the edges cross", async () => {
    const { onChange } = setup("1300:1310");
    const top = await screen.findByTestId("roi-handle-top");
    top.focus();
    // Ten arrow presses would put the top edge past the bottom one.
    for (let i = 0; i < 10; i += 1) await userEvent.keyboard("{ArrowDown}");
    for (const call of onChange.mock.calls) {
      const band = parseRoi(call[0]);
      expect(band).not.toBeNull();
      expect(band!.bottom).toBeGreaterThan(band!.top);
    }
  });

  it("shows the numbers beside the picture, so a band can be written down", async () => {
    setup();
    expect(await screen.findByTestId("roi-readout")).toHaveTextContent("1300:1545");
    expect(screen.getByTestId("roi-readout")).toHaveTextContent("1920");
  });
});

describe("RoiPicker under a held key", () => {
  it("accumulates moves that arrive before React re-renders", async () => {
    // Measured in the live app: four shift-steps dispatched in one tick all
    // read the same rendered band and landed on the same row, so a held
    // arrow key moved the edge once. Each move now builds on the last one
    // this component emitted.
    const onChange = vi.fn();
    render(
      <RoiPicker
        video="C:/v.mp4"
        value="1300:1545"
        onChange={onChange}
        at="0:05"
        onAtChange={vi.fn()}
      />,
    );
    const top = await screen.findByTestId("roi-handle-top");
    for (let i = 0; i < 4; i += 1) {
      fireEvent.keyDown(top, { key: "ArrowUp", shiftKey: true });
    }
    expect(onChange).toHaveBeenLastCalledWith("1200:1545");
  });
});
