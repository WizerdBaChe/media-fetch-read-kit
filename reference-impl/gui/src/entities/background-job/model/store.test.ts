/**
 * The three rules that make this store safe to point a 3 GB transfer at.
 */

import { beforeEach, describe, expect, it } from "vitest";
import { runningJobs, useBackgroundJobs } from "./store";

const reset = () => useBackgroundJobs.setState({ jobs: [] });
const at = (id: string) => useBackgroundJobs.getState().jobs.find((job) => job.id === id);

beforeEach(reset);

describe("background jobs", () => {
  it("restarts a job in place rather than listing it twice", () => {
    const { start, finish } = useBackgroundJobs.getState();
    start("tool:download:a", "下載 A");
    finish("tool:download:a", { ok: false, detail: "斷線" });
    start("tool:download:a", "下載 A");

    // The same download retried is one thing that happened twice. Two rows
    // would make the status bar's count say something untrue.
    expect(useBackgroundJobs.getState().jobs).toHaveLength(1);
    expect(at("tool:download:a")?.phase).toBe("running");
    expect(at("tool:download:a")?.detail).toBeNull();
  });

  it("ignores progress that arrives after the job finished", () => {
    const { start, finish, progress } = useBackgroundJobs.getState();
    start("tool:install", "安裝程式");
    finish("tool:install", { ok: true, detail: "已加入" });
    // The request returned, but SSE is a stream and a last event can land
    // after it. Reopening a finished job's progress line would show a
    // completed transfer as still moving.
    progress("tool:install", { detail: "複製中…", ratio: 0.4 });

    expect(at("tool:install")?.phase).toBe("done");
    expect(at("tool:install")?.detail).toBe("已加入");
    expect(at("tool:install")?.ratio).toBe(1);
  });

  it("keeps a failed job's last known ratio but a finished one reads full", () => {
    const { start, progress, finish } = useBackgroundJobs.getState();
    start("a", "A");
    progress("a", { ratio: 0.62, detail: "下載中 62%" });
    finish("a", { ok: false, detail: "磁碟空間不足" });

    expect(at("a")?.ratio).toBeCloseTo(0.62);
    expect(at("a")?.phase).toBe("failed");
  });

  it("never sweeps a running job when clearing finished ones", () => {
    const { start, finish, clearFinished } = useBackgroundJobs.getState();
    start("done", "已完成的");
    finish("done", { ok: true, detail: "好了" });
    start("live", "還在跑的");

    clearFinished();

    // 「清除已完成」 quietly cancelling a 3 GB transfer would be the worst
    // button in this application.
    const jobs = useBackgroundJobs.getState().jobs;
    expect(jobs.map((job) => job.id)).toEqual(["live"]);
    expect(runningJobs(jobs)).toHaveLength(1);
  });

  it("dismisses one job without touching the others", () => {
    const { start, dismiss } = useBackgroundJobs.getState();
    start("a", "A");
    start("b", "B");
    dismiss("a");

    expect(useBackgroundJobs.getState().jobs.map((job) => job.id)).toEqual(["b"]);
  });

  it("keeps the order things were started in", () => {
    const { start } = useBackgroundJobs.getState();
    start("first", "1");
    start("second", "2");
    start("third", "3");

    expect(useBackgroundJobs.getState().jobs.map((job) => job.id)).toEqual([
      "first",
      "second",
      "third",
    ]);
  });
});
