import { expect, test, type Page } from "@playwright/test";
import { WINDOW } from "../../electron/window-geometry";
import { FULL_LAYOUT_MIN, SUBJECT_MIN } from "../src/entities/task/model/columns";
import { ORIGIN_ROWS, WIDEST_ROWS, installDesktopBridge, stubServer } from "./fixtures";

/**
 * What a real browser can see and jsdom cannot: where the ink actually lands.
 *
 * Every assertion here is RELATIVE -- a header edge against its own column's
 * body edge, a cell's centre against its own row's centre, the table against
 * the window this product ships in. Absolute pixel expectations would break on
 * the first font change and teach everyone to update the number instead of
 * reading the failure.
 */

/**
 * Where a column's ink actually lands, as opposed to where its boxes are.
 *
 * This used to be `Range.getClientRects()` over the whole cell. For a cell
 * holding controls that returns their BORDER BOXES, which is why this file
 * passed for a year on a defect anyone could see: 「操作」's header sits 11px
 * left of 「重新下載」's text, because `.mfp-button` insets its label by 10px of
 * padding and 1px of border -- and a COMPLETED row's first button is a GHOST
 * (`actions.ts`: no `primary`, no `danger`), so the box being measured is not
 * painted at all. The gate ruled on a rectangle the reader cannot see. That is
 * P-38 on the very test written to prevent P-38.
 *
 * The rule now: a reader's eye lands on
 *   - the GLYPHS of any text, and
 *   - the border box of a control that actually PAINTS one -- a bordered
 *     select, a checkbox, the progress bar. For those the box IS the ink.
 *
 * A control painting neither border nor background contributes only its text,
 * so a ghost button's padding is invisible to the eye and now invisible here.
 */
async function inkOf(page: Page, selector: string) {
  return page.evaluate((sel) => {
    const root = document.querySelector(sel);
    if (!root) return null;

    const rects: { left: number; right: number; top: number; bottom: number }[] = [];
    const keep = (r: DOMRect) => {
      if (r.width > 0 && r.height > 0) {
        rects.push({ left: r.left, right: r.right, top: r.top, bottom: r.bottom });
      }
    };

    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      if (!node.textContent?.trim()) continue;
      const range = document.createRange();
      range.selectNodeContents(node);
      for (const rect of range.getClientRects()) keep(rect);
    }

    const invisible = (colour: string) =>
      colour === "transparent" || /,\s*0\s*\)$/.test(colour);

    // The root itself is excluded: a `<th>` paints its own background, and a
    // cell's box is the thing we are measuring ink INSIDE of.
    for (const node of root.querySelectorAll("*")) {
      const style = getComputedStyle(node);
      if (style.visibility === "hidden" || style.display === "none") continue;

      // A form control draws its own widget whatever the CSS says.
      const isWidget = ["INPUT", "SELECT", "TEXTAREA", "PROGRESS", "IMG", "CANVAS"].includes(
        node.tagName,
      );
      const hasFill = !invisible(style.backgroundColor);
      const hasEdge = (["top", "right", "bottom", "left"] as const).some(
        (side) =>
          parseFloat(style.getPropertyValue(`border-${side}-width`)) > 0 &&
          style.getPropertyValue(`border-${side}-style`) !== "none" &&
          !invisible(style.getPropertyValue(`border-${side}-color`)),
      );

      if (isWidget || hasFill || hasEdge) keep(node.getBoundingClientRect());
    }

    if (!rects.length) return null;
    return {
      left: Math.min(...rects.map((r) => r.left)),
      right: Math.max(...rects.map((r) => r.right)),
      top: Math.min(...rects.map((r) => r.top)),
      bottom: Math.max(...rects.map((r) => r.bottom)),
    };
  }, selector);
}

async function settle(page: Page) {
  await page.locator(".mfp-row").first().waitFor();
  // A transition caught mid-flight reports its interpolated value, which is
  // flaky rather than stably wrong -- the worst kind of test.
  await page.evaluate(() => {
    document.getAnimations().forEach((a) => {
      try {
        a.finish();
      } catch {
        /* infinite keyframes cannot finish; nothing in this table has any */
      }
    });
    void document.body.offsetHeight;
  });
}

/**
 * Opens the app in the shell the product SHIPS in.
 *
 * `desktop` by default, and that default is the whole point: the browser
 * fallback draws a NARROWER 操作 cell (複製路徑 for 開啟檔案位置), so a suite
 * that only ever ran without the preload bridge was measuring a table the
 * product does not have. `"browser"` is still a real shell -- `mfp serve`
 * answers one -- so the fit is checked in both.
 */
async function open(page: Page, shell: "desktop" | "browser" = "desktop") {
  if (shell === "desktop") await installDesktopBridge(page);
  await stubServer(page);
  await page.goto("/");
  await settle(page);
}

/**
 * EVERY row, not the first one.
 *
 * The old version measured `.mfp-row:first-of-type` and that alone hid the
 * 2026-08-30 report. In `WIDEST_ROWS` the first row is FAILED, whose only
 * state action is 「重試」 with `primary: true` -- an orange filled button, so
 * its painted box starts exactly where the header does and the column is
 * genuinely aligned. The 11px drift lives on the COMPLETED row, whose
 * 「重新下載」 carries neither `primary` nor `danger` and is therefore a ghost:
 * no box, and the eye lands 10px of padding plus 1px of border further right.
 *
 * One column, two rows, two different optical left edges. A test that looks at
 * one row cannot see that at all -- which is P-42: the missing thing was an
 * input SHAPE, not a wrong rule.
 */
for (const [layout, width] of [
  ["full", WINDOW.width],
  ["narrow", WINDOW.minWidth],
] as const) {
  test(`every column's header sits on the same edge as its own values (${layout})`, async ({
    page,
  }) => {
    await open(page);
    await page.setViewportSize({ width, height: WINDOW.height });
    await expect(page.locator(".mfp-table")).toHaveAttribute("data-layout", layout);
    await settle(page);
    await assertHeadersOverTheirOwnValues(page);
  });
}

/** Extracted so both layouts run the identical measurement. The narrow one is
 *  a different column SET, and a column set nobody measured is exactly how the
 *  11px this file was rewritten for stayed invisible. */
async function assertHeadersOverTheirOwnValues(page: Page) {
  const columns = await page.evaluate(() =>
    [...document.querySelectorAll(".mfp-table thead th")].map((th) => ({
      id: (th as HTMLElement).dataset.col!,
      align: (th as HTMLElement).dataset.align!,
    })),
  );
  const rowCount = await page.locator(".mfp-row").count();
  expect(columns.length).toBeGreaterThan(0);
  expect(rowCount).toBeGreaterThan(1);

  // Every column and every row reported together, the passing ones included. A
  // one-sided calibration -- printing only what failed -- cannot tell a real
  // defect from an instrument that rejects everything, and this measure was
  // rewritten precisely because the old one could not tell those apart.
  const drift: { where: string; edge: string; head: number; body: number; off: number }[] = [];
  for (const column of columns) {
    const head = await inkOf(page, `.mfp-table thead th[data-col="${column.id}"]`);
    if (!head) continue; // a header with no ink of its own (the select-all)
    const edge = column.align === "right" ? "right" : "left";

    for (let row = 1; row <= rowCount; row += 1) {
      const body = await inkOf(page, `.mfp-row:nth-of-type(${row}) td[data-col="${column.id}"]`);
      if (!body) continue; // an empty cell
      drift.push({
        where: `${column.id} row ${row}`,
        edge,
        head: +head[edge].toFixed(1),
        body: +body[edge].toFixed(1),
        off: +(body[edge] - head[edge]).toFixed(1),
      });
    }
  }

  const off = drift.filter((d) => Math.abs(d.off) > 1);
  expect(
    off.map((d) => `${d.where}: ${d.off}px`),
    "the label is not over its own column's ink. Everything measured:\n" +
      drift
        .map((d) => `  ${d.where} (${d.edge}): head ${d.head}, body ${d.body}, off ${d.off}`)
        .join("\n"),
  ).toEqual([]);
}

/**
 * The check nothing was making: the table's fixed columns must FIT the window
 * the product ships in.
 *
 * Both halves of that sentence live outside this file -- the widths in
 * `QUEUE_COLUMNS`, the window in `electron/window-geometry.ts` -- and no test
 * held the two together, so they drifted until the absorber column was being
 * starved to nothing at the size the app opens at.
 *
 * The viewport here is the OUTER window width, and a real Electron frame takes
 * a few pixels off that before the renderer sees it. So this is the weakest
 * honest form of the check: passing means the table fits a window slightly
 * WIDER than the one we ship, and failing means it certainly does not fit.
 *
 * Run in BOTH shells since 2026-08-31. The cell that overflowed only exists in
 * the desktop one, and this test passed throughout: what a window has to fit
 * is what the shell draws, and the shell was never part of the measurement.
 */
for (const shell of ["desktop", "browser"] as const) {
for (const [label, width] of [
  ["the smallest window it allows", WINDOW.minWidth],
  ["the window it opens at", WINDOW.width],
] as const) {
  test(`the queue table fits ${label} (${width}px, ${shell} shell)`, async ({ page }) => {
    await open(page, shell);
    await page.setViewportSize({ width, height: WINDOW.minHeight });
    // The layout follows a media query, so React re-renders AFTER the resize.
    // Measuring before that re-render lands reports the previous layout, which
    // is a flaky pass rather than an honest one.
    const expected = width < FULL_LAYOUT_MIN ? "narrow" : "full";
    await expect(page.locator(".mfp-table")).toHaveAttribute("data-layout", expected);
    await settle(page);

    const measured = await page.evaluate(() => {
      const main = document.querySelector(".mfp-main")!;
      return {
        client: main.clientWidth,
        scroll: main.scrollWidth,
        columns: [...document.querySelectorAll(".mfp-table col")].map((col) => ({
          id: (col as HTMLElement).dataset.col!,
          width: +col.getBoundingClientRect().width.toFixed(1),
        })),
      };
    });

    const shape =
      `${expected} layout, columns: ` +
      measured.columns.map((c) => `${c.id} ${c.width}`).join(", ");

    // Not "wider than zero". 來源 is the absorber, so it is the column every
    // other one takes from, and it has a declared floor for exactly that
    // reason -- it was measured at 46px in the shipped window and 0px at the
    // smallest one, and a column at zero says nothing is missing.
    const subject = measured.columns.find((c) => c.id === "subject");
    expect(subject, `來源 is not being drawn at all — ${shape}`).toBeDefined();
    expect(
      subject!.width,
      `來源 has ${subject!.width}px and needs ${SUBJECT_MIN} — ${shape}`,
    ).toBeGreaterThanOrEqual(SUBJECT_MIN);

    expect(
      measured.columns.filter((c) => c.width < 1),
      `a column was starved to nothing at ${width}px — ${shape}`,
    ).toEqual([]);

    expect(
      measured.scroll - measured.client,
      `the table needs ${measured.scroll}px inside a ${measured.client}px window, so ` +
        `the last column's controls sit outside it — ${shape}`,
    ).toBeLessThanOrEqual(1);
  });
}
}

/**
 * The same defect one level closer to the cause, and stated as the property
 * rather than as its symptom.
 *
 * `scrollWidth` above says the TABLE spilled; it does not say which column, or
 * which row, or which button. This walks every cell of every row and reports
 * the control that sits outside its own column -- so the failure names
 * 「已完成 / 移除 / 14px」 instead of a number about the window.
 *
 * Window-independent, so it holds in both layouts and at any size: a column
 * whose declared width cannot hold its widest content is wrong wherever it is
 * drawn. It is also the check that generalises -- the next control added to a
 * row will be caught here without anyone remembering to re-measure.
 */
for (const [layout, width] of [
  ["full", WINDOW.width],
  ["narrow", WINDOW.minWidth],
] as const) {
  test(`no row's controls hang outside their own column (${layout})`, async ({ page }) => {
    await open(page);
    await page.setViewportSize({ width, height: WINDOW.height });
    await expect(page.locator(".mfp-table")).toHaveAttribute("data-layout", layout);
    await settle(page);

    const spills = await page.evaluate(() =>
      [...document.querySelectorAll<HTMLElement>(".mfp-row td")]
        .map((td) => {
          const box = td.getBoundingClientRect();
          const pad = parseFloat(getComputedStyle(td).paddingRight);
          // Controls only. Text that overflows is a different defect with a
          // different answer (an ellipsis), and the test below owns it.
          const controls = [...td.querySelectorAll<HTMLElement>("button,select,input")];
          const right = controls.reduce((max, el) => Math.max(max, el.getBoundingClientRect().right), 0);
          return {
            column: td.dataset.col!,
            state: (td.closest("tr")!.querySelector('td[data-col="state"]')?.textContent ?? "")
              .trim()
              .slice(0, 8),
            last: (controls[controls.length - 1]?.textContent ?? "").trim().slice(0, 8),
            over: +(right - (box.right - pad)).toFixed(1),
          };
        })
        .filter((cell) => cell.over > 1),
    );

    expect(
      spills.map((s) => `${s.column} (${s.state}): 「${s.last}」 is ${s.over}px past the column`),
      "a control is drawn outside the column that is supposed to hold it",
    ).toEqual([]);
  });
}

/**
 * The layout decision is made on the SPACE the table has, not on the window.
 *
 * Those two differ by a scrollbar as soon as the queue is long enough to need
 * one, and four fixture rows never are -- so the missing input shape here is
 * the LENGTH of the queue, not the width of the window.
 *
 * Calibration, stated because it changes what a pass means: Playwright's
 * Chromium draws OVERLAY scrollbars, measured at viewport 1258 / content 1258.
 * So this browser cannot reproduce the mismatch, and this test cannot prove
 * the fix by catching it. What it CAN check is the property that makes the
 * mismatch impossible -- that the width the table is measured against is the
 * width it is drawn in -- and that assertion holds in any browser.
 */
test("a scrolling queue does not starve 來源 at the breakpoint", async ({ page }) => {
  const crowd = Array.from({ length: 40 }, (_, i) =>
    WIDEST_ROWS.map((row) => ({ ...row, id: `${(row as { id: string }).id}-${i}` })),
  ).flat();
  await open(page);
  await page.route("**/v1/queue**", (route) =>
    route.request().method() === "GET"
      ? route.fulfill({ json: crowd })
      : route.fulfill({ json: {} }),
  );

  await page.setViewportSize({ width: FULL_LAYOUT_MIN, height: WINDOW.minHeight });
  await page.reload();
  await settle(page);

  const measured = await page.evaluate(() => {
    const main = document.querySelector(".mfp-main")!;
    const fit = document.querySelector(".mfp-table-fit")!;
    const subject = document.querySelector('.mfp-table col[data-col="subject"]')!;
    return {
      layout: document.querySelector(".mfp-table")!.getAttribute("data-layout"),
      viewport: window.innerWidth,
      client: main.clientWidth,
      space: +fit.getBoundingClientRect().width.toFixed(1),
      scrolls: main.scrollHeight > main.clientHeight,
      subject: +subject.getBoundingClientRect().width.toFixed(1),
    };
  });

  expect(measured.scrolls, "the fixture did not produce a vertical scrollbar").toBe(true);

  // The property that makes the class impossible: the box the decision is
  // measured on IS the box the table is drawn in. If a future change reads a
  // media query again, this is what stops it silently.
  expect(
    measured.space,
    `the measured box is ${measured.space}px but the table has ${measured.client}px`,
  ).toBeCloseTo(measured.client, 0);

  expect(
    measured.subject,
    `來源 has ${measured.subject}px and needs ${SUBJECT_MIN} — ${measured.layout} layout in ` +
      `${measured.space}px of space (viewport ${measured.viewport})`,
  ).toBeGreaterThanOrEqual(SUBJECT_MIN);
});

test("every cell sits on its row's centre line", async ({ page }) => {
  await open(page);
  const offsets = await page.evaluate(() => {
    const row = document.querySelector(".mfp-row")!;
    const box = row.getBoundingClientRect();
    const rowCentre = (box.top + box.bottom) / 2;
    return [...row.querySelectorAll(":scope > td")].map((td) => {
      const range = document.createRange();
      range.selectNodeContents(td);
      const rects = [...range.getClientRects()].filter((r) => r.width > 0 && r.height > 0);
      if (!rects.length) return { id: (td as HTMLElement).dataset.col!, off: 0 };
      const top = Math.min(...rects.map((r) => r.top));
      const bottom = Math.max(...rects.map((r) => r.bottom));
      return { id: (td as HTMLElement).dataset.col!, off: (top + bottom) / 2 - rowCentre };
    });
  });

  for (const cell of offsets) {
    // 來源 was 18px above its neighbours because `display:flex` on a `<td>`
    // stops it being a table cell at all. 2px is what different font sizes
    // and control metrics cost; 18 is a bug.
    expect(Math.abs(cell.off), `${cell.id} sits ${cell.off.toFixed(1)}px off the row centre`)
      .toBeLessThanOrEqual(2);
  }
});

test("no row is taller than one line of controls", async ({ page }) => {
  await open(page);
  const heights = await page.evaluate(() => {
    const declared = parseFloat(
      getComputedStyle(document.documentElement).getPropertyValue("--row-height"),
    );
    return {
      declared,
      rows: [...document.querySelectorAll(".mfp-row")].map((r) => r.getBoundingClientRect().height),
    };
  });

  for (const height of heights.rows) {
    // The extension button went in as a sibling of the button row rather than
    // into it, so it wrapped and every row stood 60px against a declared 34.
    expect(
      height,
      `a row is ${height.toFixed(1)}px tall against a declared ${heights.declared}px — something wrapped`,
    ).toBeLessThanOrEqual(heights.declared + 6);
  }
});

test("anything that gets cut says so with an ellipsis", async ({ page }) => {
  await open(page);
  const silentlyClipped = await page.evaluate(() =>
    [...document.querySelectorAll(".mfp-row td")]
      .filter((td) => td.scrollWidth > td.clientWidth + 1)
      .filter((td) => {
        // Either the cell itself ellipsises, or the thing inside it that
        // actually holds the long text does.
        const owns = getComputedStyle(td).textOverflow === "ellipsis";
        const inner = [...td.querySelectorAll("*")].some(
          (n) => getComputedStyle(n).textOverflow === "ellipsis",
        );
        return !owns && !inner;
      })
      .map((td) => ({
        id: (td as HTMLElement).dataset.col!,
        needs: td.scrollWidth,
        has: td.clientWidth,
        text: td.textContent?.slice(0, 40),
      })),
  );

  expect(
    silentlyClipped,
    "these cells are cut mid-word with no sign that anything is missing",
  ).toEqual([]);
});

/**
 * The note that a row's video is somebody else's is the only thing on the
 * queue that says so, and the author's name beside it is the wrong one. So the
 * start of it has to be readable at every width the window opens at, and where
 * its end does not fit it has to say so (R5-7 was this cell losing a note).
 */
for (const width of [WINDOW.minWidth, FULL_LAYOUT_MIN, WINDOW.width]) {
  test(`whose video a row holds stays readable at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: WINDOW.height });
    await installDesktopBridge(page);
    await stubServer(page, ORIGIN_ROWS);
    await page.goto("/");
    await expect(page.getByTestId("task-origin")).toHaveCount(ORIGIN_ROWS.length);

    const notes = await page.getByTestId("task-origin").evaluateAll((all) =>
      all.map((note) => {
        const said = document.createRange();
        // 「出自 」 and the first three characters of whose it is.
        said.setStart(note.firstChild!, 0);
        said.setEnd(note.firstChild!, "出自 @ab".length);
        const cell = note.closest("td")!.getBoundingClientRect();
        const box = note.getBoundingClientRect();
        return {
          text: note.textContent,
          boxPastCell: box.right - cell.right,
          namePastBox: said.getBoundingClientRect().right - box.right,
          cut: note.scrollWidth > note.clientWidth,
          ellipsis: getComputedStyle(note).textOverflow === "ellipsis",
        };
      }),
    );
    for (const note of notes) {
      expect(note.boxPastCell, `${note.text} runs out of its cell`).toBeLessThanOrEqual(1);
      expect(note.namePastBox, `${note.text} is cut before it says whose`).toBeLessThanOrEqual(1);
      expect(!note.cut || note.ellipsis, `${note.text} is cut with no sign of it`).toBe(true);
    }
  });
}
