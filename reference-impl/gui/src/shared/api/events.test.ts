/**
 * Tests for the event-stream subscription, and specifically for the
 * watchdog that R5-8 exists because of.
 *
 * The measured failure (2026-08-16): the API was killed, the dev proxy
 * logged ECONNRESET, and the page's indicator stayed green for more than 30
 * seconds because `onerror` never fired. Every test below that drives time
 * forward without delivering a frame is checking that this cannot recur.
 */

import { describe, expect, it, vi } from "vitest";
import {
  RECONNECT_EVERY_MS,
  STALE_AFTER_MS,
  subscribeEvents,
  type EventSourceLike,
  type StreamStatus,
  type Timers,
} from "./events";

class FakeSource implements EventSourceLike {
  listeners = new Map<string, (event: MessageEvent) => void>();
  closed = false;
  onopen: ((event: Event) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;

  addEventListener(type: string, listener: (event: MessageEvent) => void): void {
    this.listeners.set(type, listener);
  }

  close(): void {
    this.closed = true;
  }

  emit(type: string, data: unknown): void {
    this.listeners.get(type)?.({ data: JSON.stringify(data) } as MessageEvent);
  }

  emitRaw(type: string, data: string): void {
    this.listeners.get(type)?.({ data } as MessageEvent);
  }
}

/** A clock the test moves by hand, with the watchdog attached to it. */
function fakeTimers() {
  let now = 0;
  const ticks: Array<() => void> = [];
  const timers: Timers = {
    setInterval: (fn) => {
      ticks.push(fn);
      return ticks.length - 1;
    },
    clearInterval: (handle) => {
      ticks[handle as number] = () => {};
    },
    now: () => now,
  };
  return {
    timers,
    advance(ms: number) {
      now += ms;
      for (const tick of ticks) tick();
    },
  };
}

function setup() {
  const sources: FakeSource[] = [];
  const clock = fakeTimers();
  const statuses: StreamStatus[] = [];
  const stop = subscribeEvents(
    { onStatus: (status) => statuses.push(status) },
    () => {
      const next = new FakeSource();
      sources.push(next);
      return next;
    },
    clock.timers,
  );
  /** The stream currently in use — the last one the factory handed out. */
  const source = () => sources[sources.length - 1]!;
  return { sources, source, clock, statuses, stop };
}

describe("stream liveness", () => {
  it("starts as connecting, not as open", () => {
    const { statuses } = setup();
    expect(statuses).toEqual(["connecting"]);
  });

  it("reports open as soon as any frame arrives", () => {
    const { source, statuses } = setup();
    source().emit("ping", { t: 1 });
    expect(statuses).toEqual(["connecting", "open"]);
  });

  it("goes stale when the frames stop, with no socket error at all", () => {
    // The measured case: the socket says nothing, ever. If liveness were
    // inferred from `onerror` this test could not pass.
    const { source, clock, statuses } = setup();
    source().emit("ping", { t: 1 });

    clock.advance(STALE_AFTER_MS + 1000);

    expect(statuses).toEqual(["connecting", "open", "stale"]);
  });

  it("stays open while heartbeats keep arriving", () => {
    const { source, clock, statuses } = setup();
    source().emit("ping", { t: 1 });

    for (let i = 0; i < 10; i++) {
      clock.advance(STALE_AFTER_MS - 2000);
      source().emit("ping", { t: i });
    }

    expect(statuses).toEqual(["connecting", "open"]);
  });

  it("does not re-report open on every heartbeat", () => {
    // Each report is a store write and a re-render; a 5s heartbeat would
    // otherwise repaint the whole table for the rest of the session.
    const { source, statuses } = setup();
    for (let i = 0; i < 5; i++) source().emit("ping", { t: i });
    expect(statuses.filter((status) => status === "open")).toHaveLength(1);
  });

  it("recovers to open when the stream comes back", () => {
    const { source, clock, statuses } = setup();
    source().emit("ping", { t: 1 });
    clock.advance(STALE_AFTER_MS + 1000);
    source().emit("ping", { t: 2 });

    expect(statuses).toEqual(["connecting", "open", "stale", "open"]);
  });

  it("treats a real event as proof of life too, not just a ping", () => {
    const { source, clock, statuses } = setup();
    source().emit("ping", { t: 1 });
    clock.advance(STALE_AFTER_MS - 1000);
    source().emit("task", { id: "t1" });
    clock.advance(STALE_AFTER_MS - 1000);

    expect(statuses).toEqual(["connecting", "open"]);
  });

  it("stops the watchdog on unsubscribe, so a closed stream cannot go stale", () => {
    const { source, clock, statuses, stop } = setup();
    source().emit("ping", { t: 1 });
    stop();

    clock.advance(STALE_AFTER_MS * 5);

    expect(source().closed).toBe(true);
    expect(statuses).toEqual(["connecting", "open", "closed"]);
  });

  it("a socket error after the stream was live is reported as stale", () => {
    const { source, statuses } = setup();
    source().emit("ping", { t: 1 });
    source().onerror?.(new Event("error"));
    expect(statuses).toEqual(["connecting", "open", "stale"]);
  });

  it("a socket error before the stream ever opened stays connecting", () => {
    // The browser retries on its own; calling the first failed attempt an
    // outage would flash a red banner during a normal cold start.
    const { source, statuses } = setup();
    source().onerror?.(new Event("error"));
    expect(statuses).toEqual(["connecting"]);
  });
});

describe("reconnection", () => {
  it("redials a stale stream instead of waiting for a page reload", () => {
    // `EventSource` auto-reconnect is not unconditional: when the API dies,
    // the proxy answers the pending stream with an ordinary error response,
    // which is fatal for EventSource. Measured 2026-08-16 -- the API came
    // back and the server still reported zero subscribers.
    const { clock, sources } = setup();
    expect(sources).toHaveLength(1);

    clock.advance(STALE_AFTER_MS + RECONNECT_EVERY_MS + 1000);

    expect(sources.length).toBeGreaterThan(1);
  });

  it("closes the dead stream before opening the next one", () => {
    // A half-dead EventSource still holds one of the six connections a
    // browser allows per origin. Leaking one per attempt would wedge every
    // request on the origin, not merely this stream.
    const { clock, sources } = setup();
    clock.advance(STALE_AFTER_MS + RECONNECT_EVERY_MS + 1000);

    expect(sources[0]!.closed).toBe(true);
    expect(sources[sources.length - 1]!.closed).toBe(false);
  });

  it("does not redial faster than the backoff", () => {
    const { clock, sources } = setup();
    clock.advance(STALE_AFTER_MS + 1000);
    const afterFirst = sources.length;

    clock.advance(RECONNECT_EVERY_MS - 2000);

    expect(sources).toHaveLength(afterFirst);
  });

  it("stops redialling once the stream is healthy again", () => {
    const { clock, sources, source, statuses } = setup();
    clock.advance(STALE_AFTER_MS + RECONNECT_EVERY_MS + 1000);
    source().emit("ping", { t: 1 });
    const afterRecovery = sources.length;

    clock.advance(STALE_AFTER_MS - 2000);

    expect(sources).toHaveLength(afterRecovery);
    expect(statuses[statuses.length - 1]).toBe("open");
  });

  it("redials no more after unsubscribe", () => {
    const { clock, sources, stop } = setup();
    stop();
    clock.advance(STALE_AFTER_MS * 10);
    expect(sources).toHaveLength(1);
  });
});

describe("frame handling", () => {
  it("delivers each event type to its handler", () => {
    const source = new FakeSource();
    const onTask = vi.fn();
    const onNotice = vi.fn();
    subscribeEvents({ onTask, onNotice }, () => source, fakeTimers().timers);

    source.emit("task", { id: "t1" });
    source.emit("notice", { level: "info", code: "x", message: "m" });

    expect(onTask).toHaveBeenCalledWith({ id: "t1" });
    expect(onNotice).toHaveBeenCalledWith({ level: "info", code: "x", message: "m" });
  });

  it("survives a malformed frame instead of losing the stream", () => {
    const source = new FakeSource();
    const onTask = vi.fn();
    const statuses: StreamStatus[] = [];
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    subscribeEvents(
      { onTask, onStatus: (status) => statuses.push(status) },
      () => source,
      fakeTimers().timers,
    );

    source.emitRaw("task", "{not json");
    source.emit("task", { id: "t2" });

    expect(onTask).toHaveBeenCalledTimes(1);
    expect(onTask).toHaveBeenCalledWith({ id: "t2" });
    expect(statuses).toContain("open");
    spy.mockRestore();
  });

  it("counts a malformed frame as proof of life", () => {
    // It arrived. The server is talking to us; only its payload was bad.
    const source = new FakeSource();
    const clock = fakeTimers();
    const statuses: StreamStatus[] = [];
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    subscribeEvents({ onStatus: (s) => statuses.push(s) }, () => source, clock.timers);

    source.emitRaw("task", "{not json");
    clock.advance(STALE_AFTER_MS - 1000);

    expect(statuses).toEqual(["connecting", "open"]);
    spy.mockRestore();
  });
});
