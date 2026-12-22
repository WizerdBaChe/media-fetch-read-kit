import { describe, expect, it } from "vitest";
import type { MediaOrigin } from "../api/types";
import { originLabel, originSentence, originWhere } from "./origin";

const quoted: MediaOrigin = {
  relation: "quoted",
  url: "https://x.com/maker/status/1234567890000000002",
  author: "The Maker",
};
const linked: MediaOrigin = {
  relation: "linked",
  url: "https://www.youtube.com/watch?v=abcdefghijk",
  author: null,
};

describe("where a video that is not the post's own came from", () => {
  it("names the account for a post and the site for any other page", () => {
    expect(originLabel(quoted)).toBe("出自 @maker（引用）");
    expect(originLabel(linked)).toBe("出自 youtube.com（連結）");
  });

  it("does not present X's placeholder path as an account", () => {
    expect(originLabel({ ...quoted, url: "https://x.com/i/status/21" })).toBe("出自 x.com（引用）");
  });

  it("does not let another site pass for an account on X", () => {
    const url = "https://elsewhere.example/somebody/status/1";
    expect(originLabel({ ...linked, url })).toBe("出自 elsewhere.example（連結）");
  });

  it("says a video shown again is somebody else's", () => {
    expect(originLabel({ ...quoted, relation: "reused" })).toBe("出自 @maker（沿用）");
  });

  it("gives the whole address where there is room", () => {
    expect(originSentence(quoted)).toContain(quoted.url);
    expect(originSentence(linked)).toContain(linked.url);
  });

  it("still says something for an address or a relation it cannot read", () => {
    expect(originLabel({ ...linked, url: "not a url" })).toContain("not a url");
    expect(originWhere({ ...linked, relation: "borrowed" as never })).toBe("別的頁面");
  });
});
