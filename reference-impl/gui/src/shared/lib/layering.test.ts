/**
 * The layering rule (PSM §3.1) checked by running ESLint, not by trusting it.
 *
 * Why this file exists: the rule was configured correctly and still passed
 * vacuously, because without a path resolver the plugin could not follow
 * `@/...` imports and silently skipped every one of them. A config that is
 * present but inert is worse than no config -- it produces a green build that
 * means nothing. These tests plant known-bad and known-good imports and assert
 * the linter's actual verdict.
 *
 * Two halves, and both are needed. The planted cases prove the INSTRUMENT
 * works: known-bad imports are rejected, known-good ones are not. The last
 * case points that instrument at the REAL tree. Without it this file's title
 * is a promise it does not keep -- every planted case can be green while an
 * actual violation sits in `src/`, which is precisely what was true until
 * 2026-08-23, when `QueueTable` was importing the `extension-menu` widget
 * sideways and this suite passed anyway. A rate is worth nothing without
 * the ruler beside it.
 */

import { ESLint } from "eslint";
import { describe, expect, it } from "vitest";

const eslint = new ESLint({ cwd: process.cwd() });

async function lint(filePath: string, code: string): Promise<string[]> {
  const [result] = await eslint.lintText(code, { filePath });
  return (result?.messages ?? [])
    .filter((message) => message.ruleId === "boundaries/element-types")
    .map((message) => message.message);
}

const IMPORT = (from: string) => `import { x } from "${from}";\nexport const y = x;\n`;

describe("FSD layering is mechanically enforced", () => {
  it("rejects a feature importing a sibling feature", async () => {
    const errors = await lint(
      "src/features/add-urls/model/illegal.ts",
      IMPORT("@/features/control-transfer/model/actions"),
    );
    expect(errors).not.toHaveLength(0);
  });

  it("rejects a widget importing a sibling widget", async () => {
    const errors = await lint(
      "src/widgets/toolbar/ui/illegal.ts",
      IMPORT("@/widgets/status-bar/ui/StatusBar"),
    );
    expect(errors).not.toHaveLength(0);
  });

  it("rejects an entity importing a sibling entity", async () => {
    const errors = await lint(
      "src/entities/task/model/illegal.ts",
      IMPORT("@/entities/config/model/store"),
    );
    expect(errors).not.toHaveLength(0);
  });

  it("rejects reaching UP a layer", async () => {
    const errors = await lint(
      "src/entities/task/model/illegal.ts",
      IMPORT("@/widgets/toolbar/ui/Toolbar"),
    );
    expect(errors).not.toHaveLength(0);
  });

  it("allows a widget importing a feature", async () => {
    const errors = await lint(
      "src/widgets/toolbar/ui/legal.ts",
      IMPORT("@/features/control-transfer/model/actions"),
    );
    expect(errors).toEqual([]);
  });

  it("allows any layer importing shared", async () => {
    const errors = await lint("src/entities/task/model/legal.ts", IMPORT("@/shared/lib/format"));
    expect(errors).toEqual([]);
  });

  it("allows a slice importing itself", async () => {
    const errors = await lint(
      "src/features/control-transfer/ui/legal.ts",
      IMPORT("@/features/control-transfer/model/actions"),
    );
    expect(errors).toEqual([]);
  });

  it("still resolves aliases -- a skipped import would make every case above vacuous", async () => {
    // If the resolver breaks, the "rejects" cases go green for the wrong
    // reason. This asserts the plugin actually saw a resolvable dependency.
    const [result] = await eslint.lintText(IMPORT("@/features/control-transfer/model/actions"), {
      filePath: "src/features/add-urls/model/probe.ts",
    });
    const message = result?.messages.find((m) => m.ruleId === "boundaries/element-types");
    expect(message?.message).toContain("control-transfer");
  });

  it("holds for the real tree, not only for planted fixtures", async () => {
    // The cases above prove the rule CAN reject. This one is the only thing
    // that says `src/` currently has nothing for it to reject, and it is the
    // difference between "the check is armed" and "the code passes it".
    const results = await eslint.lintFiles(["src/**/*.{ts,tsx}"]);
    const violations = results.flatMap((result) =>
      result.messages
        .filter((message) => message.ruleId === "boundaries/element-types")
        .map((message) => `${result.filePath.replace(/\\/g, "/").split("/src/")[1]}: ${message.message}`),
    );
    // Asserted as a LIST rather than a count, so a failure names the import
    // to delete instead of a number to chase.
    expect(violations).toEqual([]);
  });
});
