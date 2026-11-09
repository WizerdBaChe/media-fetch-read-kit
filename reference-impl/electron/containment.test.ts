/**
 * §11.1: "a path outside outputRoot is refused (mirror the naming.py escape
 * cases, including the bare drive root)".
 *
 * These are the same adversarial inputs `tests/unit/test_naming.py` throws
 * at `_ensure_within_root`, re-aimed at the TypeScript port. They matter
 * more here than they do there: on the Python side an escape writes a file
 * somewhere unexpected, while here it hands an arbitrary path to
 * `shell.openPath`, which runs it.
 */

import { mkdirSync, mkdtempSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { afterAll, describe, expect, it } from "vitest";

import { containedInRoot } from "./containment.js";

const base = mkdtempSync(path.join(tmpdir(), "mfp-containment-"));
const root = path.join(base, "output");
const inside = path.join(root, "instagram", "someone", "2026-08-17_ABC");
const insideFile = path.join(inside, "ABC_00.jpg");
const sibling = path.join(base, "output-of-scope");
const siblingFile = path.join(sibling, "secret.txt");

mkdirSync(inside, { recursive: true });
writeFileSync(insideFile, "x");
mkdirSync(sibling, { recursive: true });
writeFileSync(siblingFile, "x");

afterAll(() => {
  // Left on disk deliberately: these are a handful of bytes under the OS
  // temp dir, and a cleanup that fails on Windows file locks would turn a
  // green suite red for a reason that has nothing to do with the subject.
});

describe("paths inside the root are allowed", () => {
  it("allows the root itself", () => {
    expect(containedInRoot(root, root).ok).toBe(true);
  });

  it("allows a nested directory", () => {
    expect(containedInRoot(inside, root).ok).toBe(true);
  });

  it("allows a file several levels down", () => {
    expect(containedInRoot(insideFile, root).ok).toBe(true);
  });

  it("allows a differently-cased root, because Windows is case-insensitive", () => {
    expect(containedInRoot(insideFile, root.toUpperCase()).ok).toBe(true);
  });

  it("allows a root written with a trailing separator", () => {
    expect(containedInRoot(insideFile, `${root}${path.sep}`).ok).toBe(true);
  });

  it("allows a root written with forward slashes", () => {
    expect(containedInRoot(insideFile, root.replaceAll("\\", "/")).ok).toBe(true);
  });
});

describe("paths outside the root are refused", () => {
  it("refuses a sibling directory whose name merely STARTS with the root", () => {
    // The reason the prefix is separator-terminated. Without that,
    // `D:\output-of-scope` reads as being inside `D:\output`.
    const verdict = containedInRoot(siblingFile, root);
    expect(verdict).toEqual({ ok: false, reason: "outside_root" });
  });

  it("refuses a traversal that climbs back out", () => {
    const escape = path.join(root, "..", "output-of-scope", "secret.txt");
    expect(containedInRoot(escape, root)).toEqual({ ok: false, reason: "outside_root" });
  });

  it("refuses an unrelated absolute path", () => {
    expect(containedInRoot("C:\\Windows\\System32", root)).toEqual({
      ok: false,
      reason: "outside_root",
    });
  });

  it("refuses the one that actually executes something", () => {
    // The §11.3 item 7 case, and the reason this module exists at all.
    expect(containedInRoot("C:\\Windows\\System32\\cmd.exe", root)).toEqual({
      ok: false,
      reason: "outside_root",
    });
  });

  it("refuses a relative path", () => {
    expect(containedInRoot("instagram\\someone", root)).toEqual({
      ok: false,
      reason: "not_absolute",
    });
  });

  it("refuses an empty path", () => {
    expect(containedInRoot("", root)).toEqual({ ok: false, reason: "not_absolute" });
  });

  it("refuses a path that does not exist", () => {
    // Existence is required so `realpath` can do its job; a lexical-only
    // comparison is what a symlink walks around.
    expect(containedInRoot(path.join(root, "not-there"), root)).toEqual({
      ok: false,
      reason: "missing",
    });
  });
});

describe("the bare-drive-root case (batch 1 fix)", () => {
  it("does not reject every path under a root that is a bare drive", () => {
    // `os.path.join("D:\\", "")` is `"D:\\"`, not `"D:\\\\"`. Node's
    // `path.join` normalises the separator away instead, so the port has to
    // append it conditionally -- and if it appended unconditionally, THIS
    // assertion is the one that fails.
    const drive = path.parse(base).root; // e.g. "C:\\"
    expect(containedInRoot(insideFile, drive).ok).toBe(true);
  });

  it("still allows the bare drive root to contain itself", () => {
    const drive = path.parse(base).root;
    expect(containedInRoot(drive, drive).ok).toBe(true);
  });
});

describe("symlinks cannot smuggle a target out of the root", () => {
  it("refuses a link inside the root that points outside it", (context) => {
    const link = path.join(root, "escape-link");
    try {
      symlinkSync(sibling, link, "junction");
    } catch {
      // Creating a symlink needs Developer Mode or elevation on Windows.
      // Skipping is honest; silently passing would be a false green on the
      // one case `realpath` exists for.
      context.skip();
      return;
    }
    expect(containedInRoot(path.join(link, "secret.txt"), root)).toEqual({
      ok: false,
      reason: "outside_root",
    });
  });
});
