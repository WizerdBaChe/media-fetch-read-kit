/**
 * What the boundary must do, and the two things it must not.
 *
 * `console.error` is silenced per-test: React logs every caught error itself,
 * and a test suite that prints a wall of red for its own deliberate throws
 * teaches people to ignore red output.
 */

import { useState } from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ErrorBoundary } from "./ErrorBoundary";

function Boom({ throws }: { throws: boolean }): React.ReactElement {
  if (throws) throw new Error("Cannot read properties of undefined (reading 'path')");
  return <p>面板內容</p>;
}

beforeEach(() => {
  vi.spyOn(console, "error").mockImplementation(() => {});
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("a subtree that fails to render", () => {
  it("is replaced by a notice, not by nothing", () => {
    render(
      <ErrorBoundary label="診斷">
        <Boom throws />
      </ErrorBoundary>,
    );

    // The whole point: the defect this replaces was a WHITE WINDOW. Anything
    // the reader can see and act on beats that; anything they cannot is the
    // same bug with extra steps.
    const notice = screen.getByTestId("error-boundary");
    expect(notice).toHaveTextContent("診斷");
    expect(notice).toHaveAttribute("role", "alert");
  });

  it("keeps the technical line, because that is what a bug report needs", () => {
    render(
      <ErrorBoundary label="設定">
        <Boom throws />
      </ErrorBoundary>,
    );

    expect(
      screen.getByText(/Cannot read properties of undefined \(reading 'path'\)/),
    ).toBeInTheDocument();
  });

  it("says what still works, so the notice is not a dead end", () => {
    render(
      <ErrorBoundary label="設定" intact="左邊的分類還在。">
        <Boom throws />
      </ErrorBoundary>,
    );

    expect(screen.getByText("左邊的分類還在。")).toBeInTheDocument();
  });

  it("logs one structured line for whoever reads the console", () => {
    render(
      <ErrorBoundary label="佇列">
        <Boom throws />
      </ErrorBoundary>,
    );

    const logged = vi.mocked(console.error).mock.calls.map((call) => String(call[0]));
    expect(logged.some((line) => line.includes("[mfp] render failed in 佇列"))).toBe(true);
  });

  it("does not touch a subtree that renders fine", () => {
    render(
      <ErrorBoundary label="佇列">
        <Boom throws={false} />
      </ErrorBoundary>,
    );

    expect(screen.getByText("面板內容")).toBeInTheDocument();
    expect(screen.queryByTestId("error-boundary")).toBeNull();
  });
});

describe("recovering", () => {
  it("重試 rebuilds the subtree rather than re-showing the failure", async () => {
    // The cause was one bad response; the next one is fine. Without a fresh
    // key React reuses the same elements and the same render throws again, so
    // the button would look broken.
    function Flaky() {
      const [attempts, setAttempts] = useState(0);
      return (
        <>
          <button type="button" onClick={() => setAttempts((n) => n + 1)}>
            外部重設
          </button>
          <ErrorBoundary label="設定">
            <Boom throws={attempts === 0} />
          </ErrorBoundary>
        </>
      );
    }
    render(<Flaky />);
    expect(screen.getByTestId("error-boundary")).toBeInTheDocument();

    // The world gets better, then the user presses 重試.
    await userEvent.click(screen.getByRole("button", { name: "外部重設" }));
    await userEvent.click(screen.getByRole("button", { name: "重試" }));

    expect(screen.getByText("面板內容")).toBeInTheDocument();
    expect(screen.queryByTestId("error-boundary")).toBeNull();
  });

  it("clears when the resetKey changes, without waiting for a click", async () => {
    function Switcher() {
      const [where, setWhere] = useState("diagnostics");
      return (
        <>
          <button type="button" onClick={() => setWhere("general")}>
            換一個分類
          </button>
          <ErrorBoundary label={where} resetKey={where}>
            <Boom throws={where === "diagnostics"} />
          </ErrorBoundary>
        </>
      );
    }
    render(<Switcher />);
    expect(screen.getByTestId("error-boundary")).toBeInTheDocument();

    // Moving to another category is the user saying "not this one". Carrying
    // the previous panel's error onto the new one would report something
    // untrue about it.
    await userEvent.click(screen.getByRole("button", { name: "換一個分類" }));

    expect(screen.getByText("面板內容")).toBeInTheDocument();
    expect(screen.queryByTestId("error-boundary")).toBeNull();
  });
});
