import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { firstFileIn, planReveal } from "./reveal.js";

let root: string;

beforeEach(() => {
  root = mkdtempSync(path.join(tmpdir(), "mfp-reveal-"));
});
afterEach(() => {
  rmSync(root, { recursive: true, force: true });
});

describe("firstFileIn", () => {
  it("points at a file inside the folder, not at the folder", () => {
    writeFileSync(path.join(root, "b.mp4"), "x");
    expect(firstFileIn(root)).toBe(path.join(root, "b.mp4"));
  });

  it("is deterministic when the folder holds several files", () => {
    for (const name of ["c.jpg", "a.jpg", "b.jpg"]) {
      writeFileSync(path.join(root, name), "x");
    }
    // Sorted, not filesystem order: the same post must reveal the same file
    // every time, or the selection jumps around between clicks.
    expect(firstFileIn(root)).toBe(path.join(root, "a.jpg"));
  });

  it("skips a half-finished transfer", () => {
    writeFileSync(path.join(root, "a.mp4.part"), "x");
    writeFileSync(path.join(root, "b.mp4"), "x");
    expect(firstFileIn(root)).toBe(path.join(root, "b.mp4"));
  });

  it("returns null when the only thing there is a .part", () => {
    writeFileSync(path.join(root, "a.mp4.part"), "x");
    expect(firstFileIn(root)).toBeNull();
  });

  it("ignores subdirectories", () => {
    mkdirSync(path.join(root, "aaa-subdir"));
    writeFileSync(path.join(root, "z.mp4"), "x");
    expect(firstFileIn(root)).toBe(path.join(root, "z.mp4"));
  });

  it("returns null for an empty folder", () => {
    expect(firstFileIn(root)).toBeNull();
  });

  it("returns null for a path that is a file, not a folder", () => {
    const file = path.join(root, "a.mp4");
    writeFileSync(file, "x");
    // The caller reveals the target itself in this case; saying "no file
    // inside" is not the same as failing.
    expect(firstFileIn(file)).toBeNull();
  });

  it("returns null rather than throwing for a folder that is not there", () => {
    expect(firstFileIn(path.join(root, "does-not-exist"))).toBeNull();
  });
});

describe("planReveal", () => {
  it("SELECTS a file rather than opening it", () => {
    // UAT 2026-08-28: 「開啟字幕檔位置」 launched the .srt in a text editor.
    // The button names a LOCATION, and opening the file is a different verb
    // -- one the reader has a separate way to ask for.
    const file = path.join(root, "talk.zh.srt");
    writeFileSync(file, "1\n");
    expect(planReveal(file)).toEqual({ action: "select", target: file });
  });

  it("selects a file INSIDE a folder rather than the folder itself", () => {
    // showItemInFolder on a directory opens that directory's parent, which
    // is one level further out than the reader asked for.
    writeFileSync(path.join(root, "a.mp4"), "x");
    expect(planReveal(root)).toEqual({
      action: "select",
      target: path.join(root, "a.mp4"),
    });
  });

  it("opens an empty folder, because there is nothing to select in it", () => {
    expect(planReveal(root)).toEqual({ action: "open", target: root });
  });

  it("opens a folder holding nothing but a half-finished transfer", () => {
    writeFileSync(path.join(root, "a.mp4.part"), "x");
    expect(planReveal(root)).toEqual({ action: "open", target: root });
  });

  it("falls back to open rather than throwing for a path that is gone", () => {
    const missing = path.join(root, "does-not-exist");
    expect(planReveal(missing)).toEqual({ action: "open", target: missing });
  });
});
