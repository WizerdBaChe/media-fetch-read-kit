import { describe, expect, it } from "vitest";
import { formatBytes, formatCountdown, formatEta, formatPercent, formatSpeed } from "./format";

describe("formatBytes", () => {
  it.each([
    [0, "0 B"],
    [512, "512 B"],
    [1024, "1.0 KB"],
    [1536, "1.5 KB"],
    [1024 * 1024, "1.0 MB"],
    [4.2 * 1024 * 1024, "4.2 MB"],
    [1024 ** 4, "1.0 TB"],
  ])("renders %i as %s", (input, expected) => {
    expect(formatBytes(input)).toBe(expected);
  });

  it("drops the decimal past 100 so the column width stays stable", () => {
    expect(formatBytes(150 * 1024)).toBe("150 KB");
  });

  it("saturates at the largest unit rather than inventing one", () => {
    expect(formatBytes(1024 ** 6)).toContain("TB");
  });

  it.each([null, undefined, NaN, -1, Infinity])("renders %s as an em dash", (input) => {
    expect(formatBytes(input as number)).toBe("—");
  });
});

describe("formatSpeed", () => {
  it("appends a per-second suffix", () => {
    expect(formatSpeed(1024 * 1024)).toBe("1.0 MB/s");
  });

  it.each([0, null, undefined, -5])("renders %s as an em dash", (input) => {
    expect(formatSpeed(input as number)).toBe("—");
  });
});

describe("formatEta", () => {
  it.each([
    [0, "0:00"],
    [9, "0:09"],
    [59, "0:59"],
    [60, "1:00"],
    [125, "2:05"],
    [3600, "1:00:00"],
    [3725, "1:02:05"],
  ])("renders %i seconds as %s", (input, expected) => {
    expect(formatEta(input)).toBe(expected);
  });

  it("refuses an absurd ETA rather than printing a fake certainty", () => {
    expect(formatEta(999_999)).toBe("—");
  });

  it.each([null, undefined, -1, NaN, Infinity])("renders %s as an em dash", (input) => {
    expect(formatEta(input as number)).toBe("—");
  });
});

describe("formatPercent", () => {
  it("floors so a row never claims 100% before it is done", () => {
    expect(formatPercent(999, 1000)).toBe("99%");
  });

  it("clamps above the total instead of showing 103%", () => {
    expect(formatPercent(103, 100)).toBe("100%");
  });

  it.each([null, undefined, 0])("renders an unknown total (%s) as an em dash", (total) => {
    expect(formatPercent(50, total as number)).toBe("—");
  });
});

describe("formatCountdown", () => {
  it("never shows a negative countdown", () => {
    expect(formatCountdown(-5000)).toBe("0:00");
  });

  it("converts milliseconds", () => {
    expect(formatCountdown(65_000)).toBe("1:05");
  });
});
