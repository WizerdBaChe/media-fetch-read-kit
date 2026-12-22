/**
 * The words for a video that is not the post's own (P-102).
 *
 * An X post can lead to a video in the post it quotes or on a page it links
 * to, or show another account's again. The user asked for that video to be fetched all the same and to say
 * where it is from (2026-12-22). One home for the wording, because the queue
 * and the explain page both say it.
 */
import type { MediaOrigin, MediaRelation } from "../api/types";

/** Exhaustive on purpose: a relation added on the Python side is a compile
 *  error here once `types.ts` has it, and `test_wire_enums.py` is what makes
 *  `types.ts` have it. */
const WHERE: Record<MediaRelation, string> = {
  quoted: "它引用的貼文",
  linked: "它附的連結那邊",
  reused: "別人的貼文",
};

const HOW: Record<MediaRelation, string> = {
  quoted: "引用",
  linked: "連結",
  reused: "沿用",
};

/** `@maker` for an X post, the host for any other page. The queue row has
 *  room for a name and not for an address. Only X's own host gets the account
 *  form: any site can have a path that looks like one, and a linked address is
 *  chosen by the post's author. */
function shortPlace(url: string): string {
  try {
    const { hostname, pathname } = new URL(url);
    const host = hostname.replace(/^www\./, "");
    const handle = /^\/([A-Za-z0-9_]+)\/status\/\d+/.exec(pathname)?.[1];
    const onX = host === "x.com" || host === "twitter.com";
    return onX && handle && handle !== "i" ? `@${handle}` : host;
  } catch {
    return url;
  }
}

/** Without the address: `它引用的貼文`. For text a person hands to an AI,
 *  where a link chosen by the post's author has no business (INV-B6). */
export function originWhere(origin: MediaOrigin): string {
  return WHERE[origin.relation] ?? "別的頁面";
}

/** For the queue row: `出自 @maker（引用）`. Whose it is comes first, because
 *  the end is what a narrow window cuts. */
export function originLabel(origin: MediaOrigin): string {
  return `出自 ${shortPlace(origin.url)}（${HOW[origin.relation] ?? "別處"}）`;
}

/** One note for a whole row. Several places are counted, not listed: a second
 *  note would push the first out of a narrow window. */
export function originsLabel(origins: MediaOrigin[]): string {
  const [first] = origins;
  if (first === undefined) return "";
  return origins.length === 1
    ? originLabel(first)
    : `出自 ${shortPlace(first.url)} 等 ${origins.length} 處`;
}

/** With the whole address, for where there is room for it. */
export function originSentence(origin: MediaOrigin): string {
  return `不是這則貼文自己的，出自${originWhere(origin)}：${origin.url}`;
}
