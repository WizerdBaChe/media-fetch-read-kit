/**
 * The first level of the two. Its whole job is to be findable, to say what
 * each tool is for, and to close again.
 */

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { EXTENSIONS, ExtensionMenu } from "./ExtensionMenu";

/**
 * Anchored at the start, deliberately. A menu item's accessible name is its
 * label followed by its hint, and one tool's hint may name another -- 逐字稿
 * (removed 2026-09-16) said it could turn a selection into a 引用長圖, which
 * was the point of it. An unanchored `/引用長圖/` matched both rows the
 * moment the second tool existed, and would have gone on matching more.
 */
const item = (label: string) => new RegExp(`^${label}`);

describe("ExtensionMenu", () => {
  it("opens on click and names what each tool does", async () => {
    render(<ExtensionMenu onPick={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "延伸工具" }));
    expect(screen.getByTestId("extension-menu")).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: item("引用長圖") })).toHaveTextContent(
      "疊成一張",
    );
  });

  it("offers every tool, not just the first one built", async () => {
    render(<ExtensionMenu onPick={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "延伸工具" }));
    expect(screen.getAllByRole("menuitem")).toHaveLength(EXTENSIONS.length);
    expect(screen.getByRole("menuitem", { name: item("貼文解說") })).toBeInTheDocument();
  });

  it("hands back the tool that was picked, and closes", async () => {
    const onPick = vi.fn();
    render(<ExtensionMenu onPick={onPick} />);
    await userEvent.click(screen.getByRole("button", { name: "延伸工具" }));
    await userEvent.click(screen.getByRole("menuitem", { name: item("引用長圖") }));
    expect(onPick).toHaveBeenCalledWith("quotestack");
    expect(screen.queryByTestId("extension-menu")).not.toBeInTheDocument();
  });

  it("disables one tool where that door cannot open it, with the reason", async () => {
    // A queue row hands a tool the folder it downloaded into, and 貼文解說
    // takes a post URL. Disabled with the reason rather than hidden, for the
    // same reason the whole menu is: a control that appears and disappears
    // teaches nobody where it lives.
    const onPick = vi.fn();
    render(
      <ExtensionMenu
        onPick={onPick}
        unavailable={{ brief: "貼文解說要貼上一個貼文連結" }}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: "延伸工具" }));

    const item_ = screen.getByRole("menuitem", { name: item("貼文解說") });
    expect(item_).toBeDisabled();
    expect(item_).toHaveAttribute("title", "貼文解說要貼上一個貼文連結");
    // ...and the reason is on the row, not only in the title: a menu row has
    // a line under its name already, and a reader who cannot hover is the
    // reader this menu is hardest for (UX walkthrough F6).
    expect(item_).toHaveTextContent("貼文解說要貼上一個貼文連結");
    expect(
      document.getElementById(item_.getAttribute("aria-describedby") ?? "")?.textContent,
    ).toBe("貼文解說要貼上一個貼文連結");
    // BESIDE what the tool does, not instead of it: 停用不隱藏 (D-80) is
    // there so people learn what lives in this menu.
    expect(item_).toHaveTextContent("交給你的 AI 看");
    // The others in the same menu stay live: it is one tool that cannot be
    // used here, not the menu.
    expect(screen.getByRole("menuitem", { name: item("引用長圖") })).toBeEnabled();
  });

  it("closes on Escape, so it is not a trap", async () => {
    render(<ExtensionMenu onPick={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "延伸工具" }));
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByTestId("extension-menu")).not.toBeInTheDocument();
  });

  it("stays visible but disabled where it can do nothing, with the reason", () => {
    // Hiding it on the rows that cannot use it would teach nobody where the
    // button lives; a disabled one that says why teaches both.
    render(
      <ExtensionMenu
        compact
        label="延伸"
        disabledReason="下載完成後才能使用"
        onPick={vi.fn()}
      />,
    );
    const button = screen.getByRole("button", { name: "延伸" });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("title", "下載完成後才能使用");
    // And to more than a mouse (F6): twelve of these render at once, one per
    // queue row, and the reason was reachable only by hovering -- so what a
    // keyboard or a screen reader got was a grey control with no reason,
    // which reads as 「壞了」 rather than 「還不能用」.
    const described = document.getElementById(
      button.getAttribute("aria-describedby") ?? "",
    );
    expect(described?.textContent).toBe("下載完成後才能使用");
    // Off-screen, not in the row: this button sits in a measured column and
    // a reason printed in the cell would move every control in it.
    expect(described).toHaveClass("mfp-sr-only");
  });

  it("describes nothing when there is nothing to explain", () => {
    // The negative control. A menu that pointed its button at some text
    // whatever the props said would pass the assertion above and mean
    // nothing.
    render(<ExtensionMenu onPick={vi.fn()} />);
    const button = screen.getByRole("button", { name: "延伸工具" });
    expect(button).toBeEnabled();
    expect(button).not.toHaveAttribute("aria-describedby");
  });
});
