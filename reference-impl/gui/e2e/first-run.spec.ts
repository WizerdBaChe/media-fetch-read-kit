import { expect, test, type Page } from "@playwright/test";
import { EXTENSIONS } from "../src/features/pick-extension/ui/ExtensionMenu";
import { TOOLS, openSettings, stubServer } from "./fixtures";

/**
 * The machine this product is hardest on: one that has just installed it.
 *
 * Everything here is measured against a stub that says yt-dlp and ffmpeg are
 * not on this computer and no explanation has been seen — the state every
 * new user is in and the one no automated layer had ever rendered. The unit
 * suites prove the components; this proves the WINDOW, which is the
 * distinction P-37 was written about and the reason these specs exist at all
 * (jsdom has no layout engine, so nothing there can see a dialog that does
 * not fit or a banner with no room for its button).
 */

/** Nothing installed, and the explanations never seen: a fresh machine. */
const NOTHING_INSTALLED = TOOLS.map((tool) =>
  tool.name === "chrome"
    ? tool
    : { ...tool, installed: false, source: null, path: null, version: null },
);

async function freshMachine(page: Page) {
  await stubServer(page);
  await page.route("**/v1/tools", (route) =>
    route.fulfill({ json: { tools: NOTHING_INSTALLED } }),
  );
  await page.route("**/v1/guides", (route) => route.fulfill({ json: { seen: [] } }));
  await page.goto("/");
}

test("a brand-new user is told what is missing before they try anything", async ({ page }) => {
  await freshMachine(page);

  const dialog = page.getByTestId("first-run");
  await expect(dialog).toBeVisible();
  // In the words of somebody who has never heard of either program.
  await expect(dialog).toContainText("影片下載引擎");
  await expect(dialog).toContainText("影音合併工具");
  // And the size of what it is about to transfer, before they press it.
  await expect(dialog.getByRole("button", { name: /自動安裝（約 106 MB）/ })).toBeVisible();
});

test("the first-run dialog fits the window it opens in", async ({ page }) => {
  /**
   * The check jsdom cannot make. This dialog holds three tool rows with
   * buttons and a progress bar, and P-37(b) is precisely a control sitting
   * below the fold in a viewport no component test ever had — there, the
   * one button that finishes the job.
   */
  await freshMachine(page);
  const dialog = page.getByTestId("first-run");
  await expect(dialog).toBeVisible();

  const box = (await dialog.boundingBox())!;
  const viewport = page.viewportSize()!;
  expect(box.width, "wider than the window").toBeLessThanOrEqual(viewport.width);
  expect(box.height, "taller than the window").toBeLessThanOrEqual(viewport.height);

  // The exit is reachable without scrolling the page under the dialog.
  const skip = dialog.getByRole("button", { name: /先跳過|開始使用/ });
  const skipBox = (await skip.boundingBox())!;
  expect(skipBox.y + skipBox.height).toBeLessThanOrEqual(viewport.height);
});

test("skipping it leaves the warning where the work happens", async ({ page }) => {
  await freshMachine(page);
  await page.getByTestId("first-run").getByRole("button", { name: /先跳過/ }).click();

  await expect(page.getByTestId("first-run")).toHaveCount(0);
  // The queue is usable, and the reason it cannot download anything is on
  // the same screen as the button that would try.
  const banner = page.getByTestId("tools-missing");
  await expect(banner).toBeVisible();
  await expect(banner.getByRole("button", { name: /自動安裝/ })).toBeVisible();
  await expect(page.locator(".mfp-row").first()).toBeVisible();
});

test("the banner keeps its button on one line at the narrow width", async ({ page }) => {
  // 900px is the smallest window the desktop shell allows; the banner is a
  // row of text and a button, and text that grows pushes the button out.
  await page.setViewportSize({ width: 900, height: 700 });
  await freshMachine(page);
  await page.getByTestId("first-run").getByRole("button", { name: /先跳過/ }).click();

  const banner = page.getByTestId("tools-missing");
  const button = banner.getByRole("button", { name: /自動安裝/ });
  const bannerBox = (await banner.boundingBox())!;
  const buttonBox = (await button.boundingBox())!;

  expect(buttonBox.x + buttonBox.width).toBeLessThanOrEqual(bannerBox.x + bannerBox.width + 1);
  expect(buttonBox.width, "the label is being squeezed to nothing").toBeGreaterThan(60);
});

test("every registered 延伸工具 explains itself the first time, and fits", async ({ page }) => {
  /**
   * A survey, not a witness. Driven off the app's own `EXTENSIONS` registry
   * so a fifth tool is covered the day it is registered rather than the day
   * somebody remembers this file — the property `~/.claude/rules/
   * visual-gate-scope.md` was written about, and the reason the geometry
   * suite's own sweep is built the same way.
   */
  await freshMachine(page);
  await page.getByTestId("first-run").getByRole("button", { name: /先跳過/ }).click();
  const viewport = page.viewportSize()!;

  for (const tool of EXTENSIONS) {
    await page.locator(".mfp-header .mfp-ext__button").click();
    await page.getByTestId("extension-menu").getByText(tool.label, { exact: true }).click();

    const guide = page.getByTestId(`guide-${tool.id}`);
    await expect(guide, `${tool.label} has no first-open explanation`).toBeVisible();

    // It has to be readable in the window it opens in, and the way out of it
    // has to be on screen — the two things jsdom cannot see.
    const box = (await guide.boundingBox())!;
    expect(box.height, `${tool.label} 的說明比視窗高`).toBeLessThanOrEqual(viewport.height);
    const done = guide.getByRole("button", { name: /知道了/ });
    const doneBox = (await done.boundingBox())!;
    expect(doneBox.y + doneBox.height, `${tool.label} 的關閉按鈕在視窗外`).toBeLessThanOrEqual(
      viewport.height,
    );

    await done.click();
    await expect(guide).toHaveCount(0);
    // And the way back to it is on the screen it explains.
    await expect(page.getByTestId(`guide-button-${tool.id}`)).toBeVisible();

    await page.getByRole("button", { name: /回到.*佇列/ }).click();
    await page.locator(".mfp-row").first().waitFor();
  }
});

test("the honest paragraph is its own block, not a fifth step", async ({ page }) => {
  // A caveat folded into the numbered list is a step people skim, and this
  // one decides whether somebody should trust a long-image quote as a
  // faithful capture of what was on screen.
  await freshMachine(page);
  await page.getByTestId("first-run").getByRole("button", { name: /先跳過/ }).click();
  await page.locator(".mfp-header .mfp-ext__button").click();
  await page.getByTestId("extension-menu").getByText("引用長圖", { exact: true }).click();

  const guide = page.getByTestId("guide-quotestack");
  await expect(guide.locator(".mfp-guide__caveat")).toContainText("字幕是硬燒在畫面上");
  await expect(guide.locator(".mfp-guide__steps li")).toHaveCount(3);
});

test("設定 offers the same panel, permanently", async ({ page }) => {
  await freshMachine(page);
  await page.getByTestId("first-run").getByRole("button", { name: /先跳過/ }).click();

  await openSettings(page);
  await page.locator('.mfp-settings__nav-item[data-category="diagnostics"]').click();

  // Above 相依工具檢查, because it is the block somebody sent here by the
  // banner has come to press.
  const tools = page.getByTestId("tools-panel");
  await expect(tools).toBeVisible();
  const toolsBox = (await tools.boundingBox())!;
  const doctorBox = (await page.getByTestId("doctor-panel").boundingBox())!;
  expect(toolsBox.y).toBeLessThan(doctorBox.y);
});

test("an older sidecar that has never heard of these endpoints does not blank the window", async ({
  page,
}) => {
  /**
   * The regression this file's own first run produced, kept in the shape it
   * was found in. `/v1/guides` answering `{}` -- which is what a sidecar
   * built before this round returns -- left `seen` undefined, `shouldShow`
   * called `.includes` on it, and React unmounted the entire tree. All 39
   * specs timed out waiting for a queue row.
   */
  await stubServer(page);
  await page.route("**/v1/guides", (route) => route.fulfill({ json: {} }));
  await page.route("**/v1/tools", (route) => route.fulfill({ json: {} }));
  await page.goto("/");

  await expect(page.locator(".mfp-header")).toBeVisible();
  await expect(page.locator(".mfp-status")).toBeVisible();
  expect(await page.locator(".mfp-row").count()).toBeGreaterThan(0);
  // No dialog, and no banner claiming things are missing: an answer nobody
  // could read is not evidence that anything is wrong.
  await expect(page.getByTestId("first-run")).toHaveCount(0);
  await expect(page.getByTestId("tools-missing")).toHaveCount(0);
});
