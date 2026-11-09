/**
 * The support list, tested for the two ways it can be wrong.
 *
 * A list like this fails by CLAIMING, not by crashing: it names a platform
 * the product does not really handle, or it quietly omits the caveat that
 * would have saved the user an hour. So most of these assertions are about
 * what the panel must NOT say, each paired with proof that it rendered.
 */

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { SupportedSitesInfo } from "./SupportedSitesInfo";

async function open() {
  render(<SupportedSitesInfo />);
  await userEvent.click(screen.getByRole("button", { name: "支援哪些網站" }));
}

describe("the trigger", () => {
  it("keeps the panel closed until asked", () => {
    render(<SupportedSitesInfo />);

    expect(screen.queryByTestId("supported-sites")).toBeNull();
    expect(screen.getByRole("button", { name: "支援哪些網站" })).toHaveAttribute(
      "aria-expanded",
      "false",
    );
  });

  it("does not submit the form it sits inside", () => {
    // The paste box is a <form> and Enter submits it. A trigger that
    // defaulted to type=submit would fire a parse every time someone
    // clicked the question mark.
    render(<SupportedSitesInfo />);

    expect(screen.getByRole("button", { name: "支援哪些網站" })).toHaveAttribute(
      "type",
      "button",
    );
  });

  it("closes on Escape, the only dismissal a keyboard user has", async () => {
    await open();
    expect(screen.getByTestId("supported-sites")).toBeInTheDocument();

    await userEvent.keyboard("{Escape}");

    expect(screen.queryByTestId("supported-sites")).toBeNull();
  });
});

describe("what the list claims", () => {
  it("names every platform inputs.py actually recognizes", async () => {
    await open();
    const panel = screen.getByTestId("supported-sites");

    for (const name of ["Instagram", "Threads", "YouTube", "X（Twitter）", "Bilibili"]) {
      expect(panel).toHaveTextContent(name);
    }
  });

  it("says Instagram and Threads share the dedicated path", async () => {
    // Not decoration: it is why those two behave differently from the
    // yt-dlp platforms when something goes wrong.
    await open();

    expect(screen.getByTestId("supported-sites")).toHaveTextContent("專屬取得路徑");
  });

  it("states the caveat on each platform that has one", async () => {
    await open();
    const panel = screen.getByTestId("supported-sites");

    // Each caveat below was measured on a real link, not assumed:
    //  - an old yt-dlp 403s every YouTube format
    //  - an X post with no video fails ("No video could be found in this
    //    tweet"), which is one of the three links tested
    //  - Bilibili's top tier is premium-gated, and this tool never logs in
    expect(panel).toHaveTextContent("需要較新版本");
    expect(panel).toHaveTextContent("純圖片或純文字的貼文抓不到");
    expect(panel).toHaveTextContent("大會員畫質");
  });

  it("mentions the danmaku file it silently writes", async () => {
    // The product saves an extra file the user did not ask for. Doing that
    // without saying so anywhere is the same defect as changing a URL
    // without reporting it (INV-7).
    await open();

    expect(screen.getByTestId("supported-sites")).toHaveTextContent(".danmaku.xml");
  });
});

describe("what the list must not claim", () => {
  it("does not present Facebook as supported", async () => {
    // `identify()` has no Facebook hosts at all -- it falls to `generic`,
    // and most Facebook content needs a login this product never does.
    await open();

    expect(screen.getByTestId("supported-sites")).toHaveTextContent("Facebook 沒有專屬支援");
  });

  it("says profile pages and logged-in content are refused", async () => {
    await open();
    const panel = screen.getByTestId("supported-sites");

    expect(panel).toHaveTextContent("個人檔案頁");
    expect(panel).toHaveTextContent("不登入任何帳號");
  });
});
