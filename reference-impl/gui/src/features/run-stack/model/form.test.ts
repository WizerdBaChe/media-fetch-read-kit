/**
 * The form-to-request mapping, which is the one place the workspace decides
 * what the CLI would be told.
 */

import { describe, expect, it } from "vitest";

import { emptyForm, formForVideo, formIssues, toRequest } from "./form";

describe("toRequest", () => {
  it("sends the band on the burned-in path and no caption source", () => {
    const request = toRequest({ ...emptyForm("C:/v.mp4"), roi: "1300:1545" });
    expect(request.roi).toBe("1300:1545");
    expect(request.subs).toBeUndefined();
  });

  it("sends a caption file, and never a band with it", () => {
    const request = toRequest({
      ...emptyForm("C:/v.mp4"),
      captionSource: "file",
      subsFile: "C:/v.en.srt",
      // Left over from a moment on the other branch: it must not travel,
      // because two sources is a 400 the user never asked for.
      roi: "1300:1545",
    });
    expect(request.subs).toBe("C:/v.en.srt");
    expect(request.roi).toBeUndefined();
  });

  it("turns the layout fields into --set pairs, and leaves blanks out", () => {
    const request = toRequest({
      ...emptyForm("C:/v.mp4"),
      captionSource: "url",
      subsUrl: "https://youtu.be/x",
      fontSize: "18",
      linesPerStrip: "",
      headFull: true,
      uniformStrips: true,
    });
    expect(request.settings).toEqual({
      font_size: "18",
      head_mode: "full",
      tight_strips: "false",
    });
  });

  it("keeps the window out of the request when it is empty", () => {
    const request = toRequest({ ...emptyForm("C:/v.mp4"), roi: "1:2" });
    expect(request.start).toBeUndefined();
    expect(request.end).toBeUndefined();
  });

  it("trims the paths, because a pasted path arrives with a space", () => {
    const request = toRequest({ ...emptyForm("  C:/v.mp4 "), roi: "1:2" });
    expect(request.video).toBe("C:/v.mp4");
  });
});

describe("formForVideo", () => {
  it("opens on the caption file when one is already beside the video", () => {
    // The commonest reason to be here with a download: its captions are a
    // separate track, and the band picker would be the wrong path.
    const form = formForVideo("C:/v.mp4", "C:/v.en.srt");
    expect(form.captionSource).toBe("file");
    expect(form.subsFile).toBe("C:/v.en.srt");
  });

  it("opens on the band picker when nothing is beside it", () => {
    expect(formForVideo("C:/v.mp4").captionSource).toBe("burned");
  });
});

describe("formIssues", () => {
  it("says what is missing rather than just disabling the button", () => {
    expect(formIssues(emptyForm())).toContain("還沒有選影片");
    expect(formIssues(emptyForm("C:/v.mp4"))).toContain("還沒有框出字幕的位置");
  });

  it("is empty once the burned-in path has a band", () => {
    expect(formIssues({ ...emptyForm("C:/v.mp4"), roi: "1300:1545" })).toEqual([]);
  });

  it("catches a number that is not one", () => {
    const form = { ...emptyForm("C:/v.mp4"), roi: "1:2", maxStrips: "十二" };
    expect(formIssues(form)).toContain("條數上限要是整數");
  });

  it("names the setting that is wrong, not just 'invalid'", () => {
    const form = { ...emptyForm("C:/v.mp4"), roi: "1:2", fontSize: "big" };
    expect(formIssues(form)).toContain("font_size 要是整數");
  });
});
