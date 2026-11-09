import { expect, test, type Page } from "@playwright/test";
import { stubServer } from "./fixtures";

/**
 * How many ways back are on screen, and where each of them goes.
 *
 * UX walkthrough F7 (ruling R3). Every workspace drew its own
 * 「← 回到佇列」, and the page above drew 「← 回到上一步（佇列）」 next to it:
 * two names for one destination, three characters apart, with different
 * effects on the single history slot -- 回到佇列 pushes the workspace INTO
 * the slot, 上一步 spends it. A reader could not tell which one would leave
 * them able to come back, and finding out costs the thing they were holding.
 *
 * Playwright rather than jsdom, because the claim is about what is ON SCREEN
 * in the assembled app: the two controls are drawn by different layers (a
 * page and a widget) and no unit test of either can see both.
 */

const BACK = /回到/;

async function openTool(page: Page, label: string) {
  await page.locator(".mfp-header .mfp-ext__button").click();
  // The label lives in the item's <strong>; the accessible NAME also matches
  // 引用長圖, whose hint mentions 貼文解說.
  await page.getByTestId("extension-menu").getByText(label, { exact: true }).click();
}

test.beforeEach(async ({ page }) => {
  await stubServer(page);
  await page.goto("/");
  await page.locator(".mfp-row").first().waitFor();
});

test("a tool opened from the queue offers one way back, not two", async ({ page }) => {
  await openTool(page, "引用長圖");
  await page.locator(".mfp-stack").waitFor();

  const backs = page.getByRole("button", { name: BACK });
  await expect(backs).toHaveCount(1);
  // The survivor is 上一步, because its hint is the only place this product
  // says what the one slot promises.
  await expect(backs).toHaveText(/回到上一步（佇列）/);
  await expect(page.getByTestId("go-back")).toContainText("只保留最近一次的畫面");
});

test("every tool, not just the one the report named", async ({ page }) => {
  // The defect was in the shape shared by every workspace, so the check
  // is too. Driven off the labels the menu itself renders.
  for (const label of ["引用長圖", "貼文解說"]) {
    await openTool(page, label);
    await expect(page.getByRole("button", { name: BACK })).toHaveCount(1);
    await page.getByRole("button", { name: BACK }).click();
    await page.locator(".mfp-row").first().waitFor();
  }
});

test("two ways back when they lead to two different places", async ({ page }) => {
  /**
   * The positive control, and the reason this is not simply "delete one
   * button". 貼文解說 → 引用長圖 is reachable through the header's own
   * 延伸工具 menu (it stays mounted outside every workspace), and from the
   * second station 上一步 goes back to 貼文解說 while 回到佇列 leaves both.
   * Two destinations, two controls; the rule only fires when they coincide.
   */
  await openTool(page, "貼文解說");
  await page.locator(".mfp-tx").waitFor();
  await openTool(page, "引用長圖");
  await page.locator(".mfp-stack").waitFor();

  const backs = page.getByRole("button", { name: BACK });
  await expect(backs).toHaveCount(2);
  await expect(backs.first()).toHaveText(/回到上一步（貼文解說）/);
  await expect(backs.last()).toHaveText(/回到佇列/);
});

test("上一步 goes to 貼文解說, and 回到佇列 to the queue", async ({ page }) => {
  // Because a count is not a claim about where a button GOES, and this
  // finding is about two controls that looked interchangeable.
  await openTool(page, "貼文解說");
  await page.locator(".mfp-tx").waitFor();
  await openTool(page, "引用長圖");
  await page.locator(".mfp-stack").waitFor();

  await page.getByRole("button", { name: /回到上一步（貼文解說）/ }).click();
  await page.locator(".mfp-tx").waitFor();
  // And the slot is spent: one step is all this product ever promised.
  await expect(page.getByRole("button", { name: BACK })).toHaveCount(1);
  await expect(page.getByRole("button", { name: BACK })).toHaveText(/回到佇列/);

  await page.getByRole("button", { name: BACK }).click();
  await page.locator(".mfp-row").first().waitFor();
});
