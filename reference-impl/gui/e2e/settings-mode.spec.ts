import { expect, test, type Page } from "@playwright/test";
import {
  SETTINGS_CATEGORIES,
  TOOLS,
  installDesktopBridge,
  openSettings,
  showCategory,
  stubServer,
} from "./fixtures";

/**
 * 設定 is a MODE, and background work outlives it.
 *
 * Two claims from the 2026-08-30 report, both of which the app failed and no
 * test could see:
 *
 *   - opening 設定 left the tabs and the toolbar exactly where they were, and
 *     working -- 「清除已完成」 and 「一鍵刪除紀錄」 were live while the user was
 *     editing the settings that govern them, and clicking a tab changed a
 *     filter on a table that had been squeezed to 0px.
 *   - a large tool install reported itself only inside the panel that started
 *     it, so closing 設定 made a running transfer invisible.
 */

/** A download that starts and never answers, which is what a large transfer
 *  looks like for the first several minutes. */
async function stubSlowInstall(page: Page) {
  await page.route("**/v1/tools:install", () => {
    /* deliberately never fulfilled */
  });
}

test.beforeEach(async ({ page }) => {
  // The shell the product ships in -- with no bridge, 開啟檔案位置 renders as
  // 複製路徑, so a settings survey run without it is surveying a page the
  // desktop build never draws.
  await installDesktopBridge(page);
  await stubServer(page);
  await page.goto("/");
  await page.locator(".mfp-row").first().waitFor();
});

test("opening 設定 puts the working surface out of reach", async ({ page }) => {
  await expect(page.locator(".mfp-app__surface")).not.toHaveAttribute("inert", /.*/);
  await openSettings(page);

  // `inert` rather than "hidden" or "unmounted". The surface stays mounted so
  // a quote-stack in progress is not thrown away, and inert is what makes
  // the controls genuinely unclickable and unfocusable rather than covered.
  await expect(page.locator(".mfp-app__surface")).toHaveAttribute("inert", "");

  const live = await page.evaluate(() =>
    [...document.querySelectorAll(".mfp-toolbar button, .mfp-tabs button")]
      .filter((el) => !el.closest("[inert]"))
      .map((el) => (el.textContent ?? "").trim().slice(0, 16)),
  );
  expect(live, "these queue controls were still reachable while 設定 was open").toEqual([]);
});

test("設定 covers the working surface and leaves the status bar alone", async ({ page }) => {
  await openSettings(page);

  const boxes = await page.evaluate(() => {
    const of = (sel: string) => {
      const el = document.querySelector(sel);
      return el ? el.getBoundingClientRect() : null;
    };
    const box = (r: DOMRect) => ({ top: r.top, bottom: r.bottom, left: r.left, right: r.right });
    const mode = of("[data-testid='settings-mode']")!;
    const status = of(".mfp-status")!;
    const header = of(".mfp-header")!;
    const surface = of(".mfp-app__surface")!;
    const toolbar = of(".mfp-toolbar");
    return {
      mode: box(mode),
      status: box(status),
      header: box(header),
      surface: box(surface),
      toolbar: toolbar ? box(toolbar) : null,
      innerWidth: window.innerWidth,
    };
  });

  // It covers the chrome the report objected to...
  expect(boxes.mode.top, "設定 does not reach the top of the working area").toBeLessThanOrEqual(
    boxes.header.top + 1,
  );
  if (boxes.toolbar) {
    expect(boxes.mode.bottom, "設定 does not cover the toolbar").toBeGreaterThanOrEqual(
      boxes.toolbar.bottom,
    );
  }

  // ...ACROSS, and not only down. This assertion was vertical-only and passed
  // while the settings mode was 81px wide in a 1280px window, because the two
  // grid items had a row in common and no column: auto-placement had put them
  // side by side. A coverage claim that only measures one axis is not a
  // coverage claim.
  const shape = JSON.stringify(boxes);
  expect(boxes.mode.left, `設定 starts right of the surface — ${shape}`).toBeLessThanOrEqual(
    boxes.surface.left + 1,
  );
  expect(boxes.mode.right, `設定 ends left of the surface — ${shape}`).toBeGreaterThanOrEqual(
    boxes.surface.right - 1,
  );
  expect(
    boxes.mode.right - boxes.mode.left,
    `設定 is ${boxes.mode.right - boxes.mode.left}px wide in a ${boxes.innerWidth}px window`,
  ).toBeGreaterThanOrEqual(boxes.innerWidth - 1);

  // ...and stops exactly where the status bar begins. Not decoration: the
  // status bar is where a background transfer reports itself, and covering it
  // would rebuild the defect this round removed, one layer up.
  expect(
    Math.abs(boxes.mode.bottom - boxes.status.top),
    `設定 ends at ${boxes.mode.bottom} and the status bar starts at ${boxes.status.top}`,
  ).toBeLessThanOrEqual(1);
  await expect(page.locator(".mfp-status")).toBeVisible();
});

test("Escape leaves 設定 and gives focus back", async ({ page }) => {
  await openSettings(page);
  await page.keyboard.press("Escape");

  await expect(page.locator("[data-testid='settings-mode']")).toHaveCount(0);
  await expect(page.locator(".mfp-app__surface")).not.toHaveAttribute("inert", /.*/);
  // Back to the control that opened it. Dropping focus on <body> sends the
  // next Tab to the top of the document, which reads as a navigation.
  await expect(page.locator(".mfp-header__settings")).toBeFocused();
});

test("設定 shows one category at a time", async ({ page }) => {
  await openSettings(page);

  // It opens on 一般, and the other two are not merely scrolled past.
  await expect(page.getByTestId("settings-general")).toBeVisible();
  await expect(page.getByTestId("doctor-panel")).toHaveCount(0);

  await showCategory(page, "diagnostics");
  await expect(page.getByTestId("doctor-panel")).toBeVisible();
  await expect(page.getByTestId("settings-general")).toHaveCount(0);

  // The list says where you are. Without this the panel changes under you and
  // nothing on screen accounts for it.
  await expect(page.locator('.mfp-settings__nav-item[data-category="diagnostics"]')).toHaveAttribute(
    "aria-current",
    "page",
  );
});

test("the settings surface has levels a reader can see", async ({ page }) => {
  await openSettings(page);

  const tones = await page.evaluate(() => {
    const bg = (sel: string) => {
      const el = document.querySelector(sel);
      return el ? getComputedStyle(el).backgroundColor : null;
    };
    return {
      ground: bg(".mfp-settings-mode"),
      nav: bg(".mfp-settings__nav"),
      page: bg(".mfp-settings__page"),
      group: bg(".mfp-settings__group"),
      selected: bg('.mfp-settings__nav-item[data-active="true"]'),
    };
  });

  // Everything here was `rgba(0, 0, 0, 0)` on one white sheet, measured
  // 2026-08-30 -- 2266px of settings with nothing above or below anything, so
  // the eye had no way in. A transparent surface is not a level.
  for (const [name, colour] of Object.entries(tones)) {
    expect(colour, `${name} has no background of its own`).not.toBeNull();
    expect(colour, `${name} is transparent — ${JSON.stringify(tones)}`).not.toMatch(/,\s*0\s*\)$/);
  }

  // Ground, raised, inset: three tones, not one repeated three times.
  expect(
    tones.ground,
    `the page does not stand out from the mode behind it — ${JSON.stringify(tones)}`,
  ).not.toBe(tones.page);
  expect(
    tones.group,
    `a group of rows does not sit inside its page — ${JSON.stringify(tones)}`,
  ).not.toBe(tones.page);
  // And the current category is not the same colour as the rest of the list.
  expect(
    tones.selected,
    `the selected category looks like every other one — ${JSON.stringify(tones)}`,
  ).not.toBe(tones.nav);
});

/**
 * Every category's rows start their labels on ONE edge.
 *
 * 語音辨識與翻譯 (the transcript family's settings category, removed
 * 2026-09-16) was the only category built as a status readout rather than a
 * form, so it grew its own blocks, and each picked a label width by eye: 7.5rem
 * twice against `.mfp-settings__row`'s 10rem. Selecting it moved every label
 * 40px, which is the half of 「切換項目時畫面跳動」 that lives in the layout
 * rather than in the scrollbar.
 *
 * Measured across all three categories, because a check that looks at 設定
 * without navigating is looking at a third of it -- one category is mounted
 * at a time.
 */
test("every category's settings rows share one label column", async ({ page }) => {
  await openSettings(page);

  const token = await page.evaluate(() =>
    getComputedStyle(document.documentElement).getPropertyValue("--settings-label").trim(),
  );
  expect(token, "the label column has no token to share").not.toBe("");

  const seen: { category: string; row: string; track: string }[] = [];
  for (const id of SETTINGS_CATEGORIES) {
    await showCategory(page, id);
    seen.push(
      ...(await page.evaluate((category) => {
        // The rows a reader reads as a NAME followed by a value.
        const rows = document.querySelectorAll<HTMLElement>(
          ".mfp-settings__page .mfp-settings__row",
        );
        return [...rows].map((row) => ({
          category,
          row: row.className.split(" ")[0],
          track: getComputedStyle(row).gridTemplateColumns.split(" ")[0],
        }));
      }, id)),
    );
  }

  expect(seen.length, "no settings rows were measured at all").toBeGreaterThan(5);
  const tracks = [...new Set(seen.map((r) => r.track))];
  expect(
    tracks,
    "these rows disagree about where the label column ends:\n" +
      seen.map((r) => `  ${r.category} / ${r.row}: ${r.track}`).join("\n"),
  ).toHaveLength(1);
});

/**
 * ...and the rule that keeps it that way, read off the STYLESHEET rather than
 * off one rendered page.
 *
 * The test above passes the moment every row that exists today agrees. This one
 * fails when a NEW block inside 設定 writes its own label width instead of
 * taking the token -- which is how the four numbers appeared in the first
 * place. Anything that genuinely is not a settings row is named here, with the
 * reason; being in this list is a decision someone made, not an oversight.
 */
const NOT_A_SETTINGS_ROW: Record<string, string> = {
  ".mfp-settings__layout": "the nav / page split, not a row inside a page",
};

test("no block in 設定 invents its own label column", async ({ page }) => {
  await openSettings(page);

  const rogue = await page.evaluate((exceptions: string[]) => {
    const out: { selector: string; value: string }[] = [];
    for (const sheet of [...document.styleSheets]) {
      let rules: CSSRuleList;
      try {
        rules = sheet.cssRules;
      } catch {
        continue; // a cross-origin sheet; this app has none
      }
      const walk = (list: CSSRuleList) => {
        for (const rule of [...list]) {
          if (rule instanceof CSSGroupingRule) walk(rule.cssRules);
          if (!(rule instanceof CSSStyleRule)) continue;
          const value = rule.style.getPropertyValue("grid-template-columns").trim();
          if (!value) continue;
          const selector = rule.selectorText;
          if (!/mfp-settings/.test(selector)) continue;
          // Every selector in a group has to be named, not just the first:
          // `.mfp-gloss__head, .mfp-gloss__row` is one rule and two decisions.
          const parts = selector.split(",").map((part) => part.trim());
          if (parts.every((part) => exceptions.includes(part))) continue;
          // A first track that is an absolute length -- bare, or as the floor
          // of a minmax(). `var(--settings-label)` and every flexible track
          // pass; a hand-picked 7.5rem does not.
          if (/^(minmax\(\s*)?\d/.test(value)) out.push({ selector, value });
        }
      };
      walk(rules);
    }
    return out;
  }, Object.keys(NOT_A_SETTINGS_ROW));

  expect(
    rogue.map((r) => `${r.selector} { grid-template-columns: ${r.value} }`),
    "these rules size a label column by hand instead of taking `--settings-label`. " +
      "If one of them is not a settings row, add it to NOT_A_SETTINGS_ROW with the reason.",
  ).toEqual([]);
});

/**
 * Switching category must not move the page sideways.
 *
 * CALIBRATION FIRST, because it decides what a pass here means: whichever
 * category is tall enough to scroll, a browser with CLASSIC scrollbars takes
 * 15px off the content box selecting it and re-centres the page. Playwright's
 * Chromium draws OVERLAY scrollbars -- measured at 0px, including with
 * `--disable-features=OverlayScrollbar` -- so the shift itself CANNOT be
 * reproduced here, and measuring `__body`'s left edge across the categories
 * would pass whether or not the fix exists.
 *
 * So this asserts the declaration that makes the shift impossible instead, and
 * the movement stays a manual acceptance item. A gate may only rule on what it
 * can observe (P-38); what it must not do is look like it ruled on more.
 */
test("the settings mode reserves its scrollbar gutter", async ({ page }) => {
  await openSettings(page);

  const gutter = await page.evaluate(
    () => getComputedStyle(document.querySelector(".mfp-settings-mode")!).scrollbarGutter,
  );
  expect(
    gutter,
    "without a reserved gutter, selecting a category that scrolls narrows the " +
      "content box by a scrollbar and moves the whole page",
  ).toBe("stable both-edges");
});

test("an install started in 設定 is still reported after 設定 closes", async ({ page }) => {
  await stubSlowInstall(page);
  // yt-dlp missing, so its 自動安裝 button is not disabled for want of one.
  await page.route("**/v1/tools", (route) =>
    route.fulfill({
      json: {
        tools: TOOLS.map((tool) =>
          tool.name === "yt-dlp"
            ? { ...tool, installed: false, source: null, path: null, version: null }
            : tool,
        ),
      },
    }),
  );

  await openSettings(page);
  await showCategory(page, "diagnostics");
  await page.getByRole("button", { name: /自動安裝（約 18 MB）/ }).click();

  const jobs = page.getByTestId("background-jobs");
  await expect(jobs).toBeVisible();
  await expect(jobs).toContainText("安裝影片下載引擎");

  // The whole point. The panel that started it is gone; the transfer is not.
  await page.getByRole("button", { name: "關閉設定" }).click();
  await expect(page.locator("[data-testid='settings-mode']")).toHaveCount(0);
  await expect(jobs).toBeVisible();
  await expect(jobs).toContainText("安裝影片下載引擎");

  // And it is still reported from a completely different view.
  await page.locator(".mfp-header .mfp-ext__button").click();
  await page.getByTestId("extension-menu").getByText("引用長圖", { exact: true }).click();
  await page.locator(".mfp-stack").waitFor();
  await expect(jobs).toBeVisible();
  await expect(jobs).toContainText("安裝影片下載引擎");
});
