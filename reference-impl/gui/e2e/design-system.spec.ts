import { expect, test, type Page } from "@playwright/test";
import { EXTENSIONS } from "../src/features/pick-extension/ui/ExtensionMenu";
import { SETTINGS_CATEGORIES, openSettings, showCategory, stubServer } from "./fixtures";

/**
 * Nothing on screen may be a bare browser button.
 *
 * This exists because the first thing a user reported on 2026-08-30 was that
 * 「設定」 has never lined up with 「延伸工具」 beside it -- and the reason is
 * not a layout rule at all. `.mfp-header__settings` sets `margin-left` and
 * `align-self` and not one visual property, so that control renders as
 * Chromium's default button: 23px tall against its neighbour's 35px, its own
 * 13.33px font, its own `1px 6px` padding, its own grey. It cannot line up
 * with anything, because it is not drawn by this design system at all.
 *
 * The measure is the two things a browser default gives itself and this
 * project never does: an `outset` border, and a font it did not inherit.
 *
 * Deliberately buttons only, for now. `<input>` and `<select>` in the settings
 * panel are raw browser widgets too, and they are part of the settings-page
 * rework rather than of this pass -- widening the rule here would make it fail
 * for work that has not been scheduled yet, which is how a gate gets disabled.
 */

async function bareControls(page: Page) {
  return page.evaluate(() => {
    const bodyFont = getComputedStyle(document.body).fontFamily;
    return [...document.querySelectorAll("button")]
      .filter((el) => {
        const style = getComputedStyle(el);
        return style.display !== "none" && style.visibility !== "hidden";
      })
      .map((el) => {
        const style = getComputedStyle(el);
        return {
          label: (el.textContent ?? "").trim().slice(0, 24) || `[${el.ariaLabel ?? "no label"}]`,
          within:
            el.closest("[data-testid]")?.getAttribute("data-testid") ??
            el.parentElement?.className ??
            "?",
          border: style.borderTopStyle,
          font: style.fontFamily,
          height: +el.getBoundingClientRect().height.toFixed(1),
        };
      })
      .filter((seen) => seen.border === "outset" || seen.font !== bodyFont);
  });
}

test.beforeEach(async ({ page }) => {
  await stubServer(page);
  await page.goto("/");
  await page.locator(".mfp-row").first().waitFor();
});

test("no control in the queue view is an unstyled browser button", async ({ page }) => {
  const bare = await bareControls(page);
  expect(
    bare,
    "these render as the browser's own button, not as this product's:",
  ).toEqual([]);
});

test("no control in 設定 is an unstyled browser button", async ({ page }) => {
  await openSettings(page);

  // EVERY category. One is mounted at a time, so a survey that stopped at the
  // first would have seen a fifth of the panel -- and 紀錄's four buttons, the
  // largest cluster this test ever caught, live in the fourth one.
  const bare: Awaited<ReturnType<typeof bareControls>> = [];
  for (const id of SETTINGS_CATEGORIES) {
    await showCategory(page, id);
    bare.push(...(await bareControls(page)).map((seen) => ({ ...seen, within: `${id}/${seen.within}` })));
  }

  expect(
    bare,
    "these render as the browser's own button, not as this product's:",
  ).toEqual([]);
});

/**
 * The header's four FULL-HEIGHT controls are the same height.
 *
 * The design-system tests above would pass with 設定 drawn correctly and still
 * two sizes too small: "carries our styles" and "lines up" are different
 * claims, and the report was about the second one. This measures the boxes,
 * because for a control with a painted background and border the box IS what
 * the reader sees as the button.
 *
 * Four, named, and deliberately not a survey: the header also draws things
 * that are NOT meant to fill the row -- a 13px tick and a 22px round 「?」 --
 * and equal tops and bottoms is the wrong sentence about those. The class-wide
 * claim is the next test; this one keeps the original catch. Retire the list
 * when a fifth control is added that is meant to match the paste box's height.
 */
test("the header's four full-height controls are the same height", async ({ page }) => {
  const boxes = await page.evaluate(() =>
    [".mfp-header__title", ".mfp-add__input", ".mfp-header .mfp-ext__button", ".mfp-header__settings"]
      .map((sel) => {
        const el = document.querySelector(sel);
        if (!el) return null;
        const box = el.getBoundingClientRect();
        return { sel, top: +box.top.toFixed(1), bottom: +box.bottom.toFixed(1) };
      })
      .filter((seen): seen is { sel: string; top: number; bottom: number } => seen !== null),
  );

  expect(boxes.length).toBe(4);
  const shape = boxes.map((b) => `${b.sel} ${b.top}–${b.bottom}`).join(", ");
  const spread = (pick: (b: (typeof boxes)[number]) => number) =>
    Math.max(...boxes.map(pick)) - Math.min(...boxes.map(pick));

  expect(spread((b) => b.top), `header controls start at different heights — ${shape}`).toBeLessThanOrEqual(1);
  expect(spread((b) => b.bottom), `header controls end at different heights — ${shape}`).toBeLessThanOrEqual(1);
});

/**
 * And the claim that DOES hold for everything the header draws: one centre
 * line.
 *
 * The test above is a hand-written list of four, so the header's fifth thing
 * is surveyed the day someone remembers rather than the day it is added --
 * exactly the shape `strayControls` was written to stop. 一併存字幕 arrived as
 * the fifth and this test is what covers it; 支援哪些網站 has been the sixth
 * for months and nothing measured it either.
 *
 * The centre line is the right predicate because it is the one property all
 * seven share: a 34px button, a 22px round 「?」 and a 13px tick are three
 * intended heights, and only their middles are supposed to agree.
 */
test("everything the header draws sits on one centre line", async ({ page }) => {
  const drawn = await page.evaluate(() => {
    const header = document.querySelector(".mfp-header");
    if (!header) return [];
    return Array.from(
      header.querySelectorAll<HTMLElement>("h1, button, input, textarea, select, [role=button]"),
    )
      .map((node) => {
        const box = node.getBoundingClientRect();
        const style = getComputedStyle(node);
        return {
          what: `${node.tagName.toLowerCase()} ${
            (node.getAttribute("aria-label") || node.textContent || "?").trim().slice(0, 12)
          }`,
          middle: +((box.top + box.bottom) / 2).toFixed(1),
          height: +box.height.toFixed(1),
          hidden: style.display === "none" || style.visibility === "hidden" || box.height === 0,
        };
      })
      .filter((seen) => !seen.hidden);
  });

  // Seven at the time of writing. Asserted so that a control which stops
  // being drawn at all is a failure rather than a quietly shorter list -- the
  // subtraction blindness P-73 names.
  expect(drawn.length, "the header drew a different number of things").toBeGreaterThanOrEqual(7);

  const shape = drawn.map((d) => `${d.what} mid=${d.middle} h=${d.height}`).join(", ");
  const spread =
    Math.max(...drawn.map((d) => d.middle)) - Math.min(...drawn.map((d) => d.middle));
  expect(spread, `header controls do not share a centre line — ${shape}`).toBeLessThanOrEqual(1);
});

test("no control in 引用長圖 is an unstyled browser button", async ({ page }) => {
  await openExtension(page, "引用長圖");
  await page.locator(".mfp-stack").waitFor();

  const bare = await bareControls(page);
  expect(
    bare,
    "these render as the browser's own button, not as this product's:",
  ).toEqual([]);
});

/**
 * Where a fixed-size control's INK lands, in every view this product has.
 *
 * A radio and a checkbox paint a glyph of a size the CSS did not choose. Make
 * one a flex item and the element stretches; the glyph does not, and it
 * centres itself in a box the reader cannot see. Every assertion this project
 * owns measures boxes, so the box IS the defect: 貼文解說 shipped its two lane
 * radios 64px and 88px wide for a 13px glyph -- circles floating on their own
 * line, a quarter of the way across words that started 25px to the left --
 * through a green `explain-post.spec.ts`, a green vitest suite and a green
 * `queue-geometry.spec.ts`. 引用長圖's three were 36px tall for the same
 * glyph and nobody had ever reported it.
 *
 * The two tests above are the same idea one layer up and they could not see
 * this: they survey `<button>` only, and said so deliberately -- `<input>` was
 * left "to the settings-page rework", which shipped, while the deferral
 * stayed. So the intent is corrected here rather than widened there: this is
 * about the ONE property a box cannot express, and it holds for a control
 * wherever it is drawn.
 *
 * EVERY view, not the view where the report came from. That is the whole
 * point of the sweep. `queue-geometry.spec.ts` owns a correct instrument
 * (`inkOf`) that has only ever been pointed at the queue table, so a panel
 * written afterwards starts life with no geometric coverage at all -- which
 * is why 「跑版」 keeps being found by a person rather than by this suite.
 *
 * Two assertions, cause and effect:
 *
 *   A. the element's box may not exceed the widget it paints. Measured
 *      against a probe of the same type created live, never against 13 --
 *      an absolute pixel expectation teaches people to update the number.
 *   B. the control stands on the same line as the first words of its label.
 *      This is the thing the reader actually sees, and it is what fails when
 *      a radio is dropped into a column.
 */
async function strayControls(page: Page, view: string) {
  return page.evaluate((where) => {
    // What this browser draws for an unstretched control, right now, at this
    // zoom. Placed on <body> so no panel's rules reach it.
    const intrinsic: Record<string, { width: number; height: number }> = {};
    for (const type of ["radio", "checkbox"]) {
      const probe = document.createElement("input");
      probe.type = type;
      probe.style.position = "absolute";
      probe.style.left = "-9999px";
      document.body.append(probe);
      const box = probe.getBoundingClientRect();
      intrinsic[type] = { width: box.width, height: box.height };
      probe.remove();
    }

    const found: {
      view: string; control: string; problem: string; detail: string;
    }[] = [];

    for (const node of document.querySelectorAll<HTMLInputElement>(
      "input[type=radio], input[type=checkbox]",
    )) {
      const style = getComputedStyle(node);
      if (style.display === "none" || style.visibility === "hidden") continue;

      const box = node.getBoundingClientRect();
      if (box.width === 0 && box.height === 0) continue;
      const name = node.name || node.getAttribute("aria-label") || node.value || "?";
      const control = `${node.type} ${name}`;
      const glyph = intrinsic[node.type];

      // A. The box is bigger than the thing it paints.
      const slackX = box.width - glyph.width;
      const slackY = box.height - glyph.height;
      if (slackX > 2 || slackY > 2) {
        found.push({
          view: where,
          control,
          problem: "the box is larger than the glyph it paints, so the ink is not where the box is",
          detail:
            `box ${box.width.toFixed(1)}x${box.height.toFixed(1)}, ` +
            `glyph ${glyph.width}x${glyph.height}, ` +
            `parent ${getComputedStyle(node.parentElement!).display}/` +
            `${getComputedStyle(node.parentElement!).flexDirection}`,
        });
        continue; // B would report the same defect a second time.
      }

      // B. It does not stand on its own label's first line.
      const label = node.closest("label");
      if (!label) continue;
      const walker = document.createTreeWalker(label, NodeFilter.SHOW_TEXT);
      let text: DOMRect | null = null;
      for (let n = walker.nextNode(); n && text === null; n = walker.nextNode()) {
        if (!n.textContent?.trim()) continue;
        const range = document.createRange();
        range.selectNodeContents(n);
        const rect = range.getBoundingClientRect();
        if (rect.width > 0 && rect.height > 0) text = rect;
      }
      if (text === null) continue;

      // The control's own centre must fall INSIDE the band its label's first
      // line occupies. Position-free on purpose: the previous form allowed
      // "half a line of body text", spelt 10px, and a 13px tick sitting a
      // whole line above its word in a 34px row measured apart=10.0 and
      // passed on the boundary -- an absolute budget written against a 21px
      // line says nothing about a row of another height. Overlap is the
      // property a reader actually checks, and it needs no number.
      const middle = (box.top + box.bottom) / 2;
      if (middle < text.top || middle > text.bottom) {
        found.push({
          view: where,
          control,
          problem: "the control does not stand on the first line of its own label",
          detail:
            `control centre y=${middle.toFixed(1)}, ` +
            `label's first line y=${text.top.toFixed(1)}–${text.bottom.toFixed(1)}`,
        });
      }
    }
    return found;
  }, view);
}

async function openExtension(page: Page, label: string) {
  await page.locator(".mfp-header .mfp-ext__button").click();
  // The label lives in the item's <strong>; `exact: true` matches it and
  // never the surrounding hint text.
  await page.getByTestId("extension-menu").getByText(label, { exact: true }).click();
}

test("no radio or checkbox, in any view, paints outside the box it reports", async ({ page }) => {
  const stray: Awaited<ReturnType<typeof strayControls>> = [];

  stray.push(...(await strayControls(page, "佇列")));

  await openSettings(page);
  for (const id of SETTINGS_CATEGORIES) {
    await showCategory(page, id);
    stray.push(...(await strayControls(page, `設定/${id}`)));
  }
  await page.keyboard.press("Escape");
  await page.locator(".mfp-row").first().waitFor();

  // Driven off the registry, so a fifth tool is surveyed the day it is
  // registered rather than the day someone remembers to add it here.
  for (const tool of EXTENSIONS) {
    await openExtension(page, tool.label);
    // 「回到佇列」 or 「回到上一步（佇列）」: which of the two a workspace
    // shows is F7's business, and this survey only needs to leave.
    await page.getByRole("button", { name: /回到.*佇列/ }).waitFor();
    stray.push(...(await strayControls(page, tool.label)));
    await page.getByRole("button", { name: /回到.*佇列/ }).click();
    await page.locator(".mfp-row").first().waitFor();
  }

  expect(
    stray,
    "a reader sees the glyph, not the box — these two do not coincide:",
  ).toEqual([]);
});

/**
 * A disabled control's reason must reach more than a mouse (F6).
 *
 * `title` is a hover tooltip: a keyboard user, a touch screen and a screen
 * reader all get a grey control with no reason, and 「還不能用」 reads as
 * 「壞了」. UE2 counted twelve at once in the queue alone.
 *
 * A sweep of every view, not an assertion about the row the report named --
 * the same shape as the stray-control survey above, and driven off the same
 * two registries so a new settings category or a fifth tool is covered the
 * day it is registered.
 */
async function mouseOnlyReasons(page: Page, view: string) {
  return page.evaluate((where) => {
    return [...document.querySelectorAll<HTMLButtonElement>("button[disabled][title]")]
      .filter((el) => {
        const ids = (el.getAttribute("aria-describedby") ?? "").split(/\s+/).filter(Boolean);
        const said = ids
          .map((id) => document.getElementById(id)?.textContent?.trim() ?? "")
          .join(" ");
        return said.length === 0;
      })
      .map((el) => `${where}: ${(el.textContent ?? "").trim().slice(0, 12)}｜${el.title}`);
  }, view);
}

test("no disabled control explains itself only to a mouse", async ({ page }) => {
  const mouseOnly: string[] = [];
  // The instrument: this sweep is worth nothing if the app it is pointed at
  // has no disabled control with a reason in the first place.
  const found = await page.evaluate(
    () => document.querySelectorAll("button[disabled][title]").length,
  );
  expect(found, "no disabled control with a reason in the queue view").toBeGreaterThan(0);

  mouseOnly.push(...(await mouseOnlyReasons(page, "佇列")));

  await openSettings(page);
  for (const id of SETTINGS_CATEGORIES) {
    await showCategory(page, id);
    mouseOnly.push(...(await mouseOnlyReasons(page, `設定/${id}`)));
  }
  await page.keyboard.press("Escape");
  await page.locator(".mfp-row").first().waitFor();

  for (const tool of EXTENSIONS) {
    await openExtension(page, tool.label);
    // 「回到佇列」 or 「回到上一步（佇列）」: which of the two a workspace
    // shows is F7's business, and this survey only needs to leave.
    await page.getByRole("button", { name: /回到.*佇列/ }).waitFor();
    mouseOnly.push(...(await mouseOnlyReasons(page, tool.label)));
    await page.getByRole("button", { name: /回到.*佇列/ }).click();
    await page.locator(".mfp-row").first().waitFor();
  }

  expect(
    mouseOnly,
    "these are disabled with a reason a keyboard or a screen reader cannot reach:",
  ).toEqual([]);
});
