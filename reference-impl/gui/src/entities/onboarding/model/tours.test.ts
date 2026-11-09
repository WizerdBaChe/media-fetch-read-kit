/**
 * Every 「」 in a guide is one of three things, and nothing else.
 *
 * UX walkthrough F8: the 逐字稿 guide said 「按「選擇檔案」」 while the button
 * said 選檔案…, 文件翻譯 agreed with the button and 引用長圖 said a third
 * thing -- so the reader who was told exactly what to press could not find
 * it. The same check found two more: the guide called the refine stages
 * 「校正」 and 「整理」, and on screen they are 校正術語 and 去掉語助詞.
 *
 * Nothing about a quoted name makes it fail to compile, so this is the only
 * layer that can hold it. Two halves:
 *
 *   here     every quote is a settings pointer, a declared control, or an
 *            exempted phrase -- and every declared control is really quoted,
 *            so the declaration cannot drift from the prose;
 *   there    the workspace's own test renders it and asserts the declared
 *            controls exist on screen. A name spelled consistently in two
 *            files that are both wrong is still wrong.
 *
 * The settings pointers are checked by `tests/unit/test_settings_pointers.py`
 * against the categories the panel actually renders, which is why they are
 * passed over rather than ignored here.
 */

import { describe, expect, it } from "vitest";

import { TOURS } from "./tours";

/** Every quoted run in a tour's prose, steps and caveat alike. */
function quotesIn(tour: (typeof TOURS)[string]): string[] {
  const text = [
    tour.lede,
    ...tour.steps.flatMap((step) => [step.title, step.body]),
    tour.caveat ?? "",
  ].join("\n");
  return [...text.matchAll(/「([^」]+)」/g)].map((match) => match[1]!);
}

describe("a guide names things the reader can find", () => {
  it("has tours to check, and quotes inside them", () => {
    // The instrument. A regex that matched nothing would pass every
    // assertion below, and this file's title would be a promise it does not
    // keep -- which is exactly how the defect it is written about survived.
    const all = Object.values(TOURS).flatMap(quotesIn);
    expect(Object.keys(TOURS).length).toBeGreaterThanOrEqual(2);
    expect(all.length).toBeGreaterThanOrEqual(2);
  });

  it("quotes nothing that is neither a control nor declared prose", () => {
    const stray: string[] = [];
    for (const [id, tour] of Object.entries(TOURS)) {
      for (const quote of quotesIn(tour)) {
        if (quote.startsWith("設定 → ")) continue; // checked from Python
        if (tour.controls?.includes(quote)) continue;
        if (tour.prose?.includes(quote)) continue;
        stray.push(`${id}: 「${quote}」`);
      }
    }
    expect(
      stray,
      "declare each of these in the tour's `controls` (and make sure the " +
        "workspace spells it that way) or in `prose`:",
    ).toEqual([]);
  });

  it("declares no control it does not actually quote", () => {
    // The other direction. A `controls` list that names a button the steps
    // never mention would make the workspace's test assert something the
    // reader was never told to look for.
    const unmentioned: string[] = [];
    for (const [id, tour] of Object.entries(TOURS)) {
      const quoted = new Set(quotesIn(tour));
      for (const control of tour.controls ?? []) {
        if (!quoted.has(control)) unmentioned.push(`${id}: 「${control}」`);
      }
    }
    expect(unmentioned).toEqual([]);
  });
});
