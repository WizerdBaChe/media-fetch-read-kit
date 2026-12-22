import { expect, type Page } from "@playwright/test";

/**
 * The queue the geometry tests measure, served by stubbing `/v1` rather than
 * by running `mfp serve`. A layout assertion must not depend on whatever
 * happens to be in the developer's real queue.
 */

interface TaskSeed {
  id: string;
  state: string;
  author: string;
  errorCode?: string | null;
  outputDir?: string | null;
  itemsTotal?: number | null;
  policyPinned?: boolean;
  pathDegradation?: "L0" | "L1";
  origins?: { relation: string; url: string; author: string | null }[];
}

function task(seed: TaskSeed) {
  return {
    id: seed.id,
    state: seed.state,
    platform: "youtube",
    postId: seed.id,
    canonicalUrl: `https://www.youtube.com/watch?v=${seed.id}`,
    sourceUrl: `https://www.youtube.com/watch?v=${seed.id}`,
    hintIndex: null,
    author: seed.author,
    title: null,
    policy: null,
    policyPinned: seed.policyPinned ?? false,
    variants: [],
    chosen: null,
    selected: false,
    selectedIndices: null,
    expiresAt: null,
    progress: {
      bytesDone: 0,
      bytesTotal: null,
      bytesPerSec: 0,
      etaSeconds: null,
      itemsDone: 0,
      itemsTotal: seed.itemsTotal ?? null,
    },
    outputDir: seed.outputDir ?? null,
    partPath: null,
    pathDegradation: seed.pathDegradation ?? "L0",
    origins: seed.origins ?? [],
    errorCode: seed.errorCode ?? null,
    createdAt: "2026-08-23T00:00:00Z",
    updatedAt: "2026-08-23T00:00:00Z",
    completedAt: seed.state === "COMPLETED" ? "2026-08-23T00:01:00Z" : null,
  };
}

/**
 * Chosen for their WIDTH, not for coverage. Each row here is the widest thing
 * its column has to hold: the longest error label, the fullest action set,
 * a pinned policy, a shortened-path note.
 */
export const WIDEST_ROWS = [
  task({
    id: "failed1",
    state: "FAILED",
    author: "一個作者名字長到需要被截斷的頻道",
    errorCode: "upstream_structure_changed",
  }),
  task({
    id: "done1",
    state: "COMPLETED",
    author: "channel-with-output",
    outputDir: "D:/out/post",
    itemsTotal: 13,
    policyPinned: true,
    pathDegradation: "L1",
  }),
  task({ id: "ready1", state: "READY", author: "ready-channel", itemsTotal: 3 }),
  task({ id: "paused1", state: "PAUSED", author: "paused-channel" }),
];

/** Rows holding a video that is not the post's own. Not in `WIDEST_ROWS`:
 *  what these measure is the note beside the author, not the columns. */
export const ORIGIN_ROWS = [
  task({
    id: "quoted1",
    state: "READY",
    author: "一個作者名字長到需要被截斷的頻道",
    itemsTotal: 1,
    origins: [
      { relation: "quoted", url: "https://x.com/fifteen_letters/status/21", author: "Someone" },
    ],
  }),
  task({
    id: "linked1",
    state: "READY",
    author: "short",
    itemsTotal: 1,
    origins: [
      {
        relation: "linked",
        url: "https://a-rather-long-name.of-a-video-site.example.com/watch/1",
        author: null,
      },
    ],
  }),
];

/**
 * The Electron preload's bridge, which a browser never has.
 *
 * Install it BEFORE `page.goto`, and every `desktop()` in the renderer answers
 * the way it does in the product people actually run.
 *
 * This is not a convenience. The shell decides what the widest cell in the
 * queue CONTAINS: with no bridge, 開啟檔案位置 (97px) renders as 複製路徑
 * (72px). So every geometry run before 2026-08-31 measured a table 25px
 * narrower than the shipped one and passed, while 移除 hung 14px outside the
 * window in the app itself -- P-38 again, one layer further out: the gate was
 * not ruling on the artifact.
 *
 * Duck-typed by `shared/lib/desktop.ts`, so every method the UI calls has to
 * be here; a partial bridge is treated as no bridge, silently.
 */
export async function installDesktopBridge(page: Page): Promise<void> {
  await page.addInitScript(() => {
    (window as unknown as { mfpDesktop: unknown }).mfpDesktop = {
      isDesktop: true,
      openPath: async () => ({ ok: true }),
      showInFolder: async () => ({ ok: true }),
      pickVideo: async () => ({ path: null }),
      revealLogs: async () => ({ ok: true }),
    };
  });
}

export async function stubServer(page: Page, tasks: unknown[] = WIDEST_ROWS) {
  // FIRST, deliberately: Playwright matches the LAST registered route that
  // fits, so a catch-all written at the bottom swallows every specific stub
  // above it -- which is exactly how this file first rendered an empty table.
  await page.route("**/v1/**", (route) => route.fulfill({ json: {} }));

  // `capabilities` is not optional: CapabilityNotice reads it unguarded, so a
  // health response without it takes the whole React tree down and the page
  // renders empty. Keep this in step with `Health` in shared/api/types.
  await page.route("**/v1/health", (route) =>
    route.fulfill({
      json: { ok: true, apiVersion: 1, capabilities: { probe: true, download: true } },
    }),
  );
  await page.route("**/v1/config", (route) =>
    route.fulfill({
      json: {
        schemaVersion: 1,
        outputRoot: "D:/output/MediaGrabbed",
        policy: "best",
        autoClearDays: 3,
        logRetentionDays: 3,
        chrome: { visible: false, executablePath: null, profileDir: null },
        serve: { host: "127.0.0.1", port: 47821 },
      },
    }),
  );
  await page.route("**/v1/queue**", (route) =>
    route.request().method() === "GET"
      ? route.fulfill({ json: tasks })
      : route.fulfill({ json: {} }),
  );
  // Closed immediately: the tests measure a settled table, and a live event
  // stream would only add a reconnect timer to every one of them.
  await page.route("**/v1/events", (route) =>
    route.fulfill({ status: 200, contentType: "text/event-stream", body: ": stub\n\n" }),
  );
  await page.route("**/v1/stack**", (route) => route.fulfill({ json: [] }));

  // --- what 設定 needs before it will render ------------------------------
  await page.route("**/v1/logs**", (route) =>
    route.fulfill({
      json: {
        logDir: "D:/state/logs",
        errorDir: "D:/state/logs/errors",
        files: 2,
        fileBytes: 4096,
        bundles: 0,
        bundleBytes: 0,
        retentionDays: 3,
        lines: [],
      },
    }),
  );
  await page.route("**/v1/doctor", (route) => route.fulfill({ json: DOCTOR }));

  // --- what the first-run surfaces need -----------------------------------
  //
  // Both are spelled out rather than left to the `{}` catch-all, which
  // satisfies the type at compile time and is a different shape at runtime,
  // and the stores read a list out of each. The default
  // here is a SET-UP machine -- every program present, every explanation
  // already seen -- because these suites measure the queue and 設定, and a
  // first-run dialog over the window would make all 39 of them time out
  // waiting for a row. That is not hypothetical: it is what happened the
  // first time this endpoint existed and this stub did not.
  await page.route("**/v1/tools", (route) => route.fulfill({ json: { tools: TOOLS } }));
  await page.route("**/v1/guides", (route) =>
    route.fulfill({ json: { seen: ["first-run", "quotestack", "brief"] } }),
  );
}

/** Every external program present, which is the state these suites measure
 *  the app in. `source: "path"` rather than `"managed"` so no row offers a
 *  removal button that no test is about. */
export const TOOLS = [
  {
    name: "yt-dlp", installed: true, source: "path", path: "C:/tools/yt-dlp.exe",
    version: "2026.08.19", manageable: true, approxBytes: 18874368,
    homepage: "https://github.com/yt-dlp/yt-dlp/releases/latest",
    installedFrom: null, installedAt: null,
  },
  {
    name: "ffmpeg", installed: true, source: "path", path: "C:/tools/ffmpeg.exe",
    version: "9.0.1", manageable: true, approxBytes: 111149056,
    homepage: "https://ffmpeg.org/download.html#build-windows",
    installedFrom: null, installedAt: null,
  },
  {
    name: "chrome", installed: true, source: "system",
    path: "C:/Program Files/Google/Chrome/Application/chrome.exe",
    version: "152.0", manageable: false, approxBytes: null,
    homepage: "https://www.google.com/chrome/",
    installedFrom: null, installedAt: null,
  },
];

/** What 相依工具檢查 shows today: the required tools present, one optional one
 *  absent. gallery-dl is deliberately not among them -- the server stopped
 *  checking a tool nothing in the product invokes (2026-08-30). */
export const DOCTOR = {
  schemaVersion: 1,
  ok: true,
  exitCode: 0,
  checks: [
    { name: "yt-dlp", found: true, ok: true, version: "2026.08.18", required: true },
    { name: "ffmpeg", found: true, ok: true, version: "7.1", required: true },
    // Absent, so the surveys exercise the row that has to EXPLAIN itself
    // rather than only the four that say 正常.
    {
      name: "javascript-runtime",
      found: false,
      ok: false,
      required: false,
      detail: "no JavaScript engine found (deno, node, bun). Note that Java is a different thing",
    },
    { name: "chrome", found: true, ok: true, version: "143.0", required: true },
  ],
};

/** The categories 設定 is divided into, in the order the nav lists them. */
export const SETTINGS_CATEGORIES = ["general", "logs", "diagnostics"] as const;

/** Open 設定 and wait for the category list. */
export async function openSettings(page: Page): Promise<void> {
  await page.locator(".mfp-header__settings").click();
  await page.locator('[data-testid="settings-panel"]').waitFor();
  await page.locator('[data-testid="settings-nav"]').waitFor();
}

/**
 * Show one category and wait for whatever it fetches.
 *
 * One category is mounted at a time, which means a check that looks at 設定
 * without navigating is looking at a third of it. Every survey in this suite
 * walks `SETTINGS_CATEGORIES` for that reason -- categorising the page must not
 * quietly narrow what the gates can see.
 */
export async function showCategory(page: Page, id: string): Promise<void> {
  await page.locator(`.mfp-settings__nav-item[data-category="${id}"]`).click();
  await expect(page.locator(".mfp-settings__page")).toHaveAttribute("data-category", id);
  // The one that answers over the network; the other two are already drawn.
  if (id === "diagnostics") await page.locator('[data-testid="doctor-panel"] table').waitFor();
}
