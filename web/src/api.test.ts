import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "./api";

afterEach(() => {
  vi.unstubAllGlobals();
});

function stubFetch(response: unknown, ok = true, status = 200) {
  const fetchMock = vi.fn().mockResolvedValue({
    ok,
    status,
    json: async () => response,
    text: async () => (typeof response === "string" ? response : JSON.stringify(response)),
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("api.render", () => {
  it("envía la mezcla (stems + tempo/pitch) al endpoint correcto", async () => {
    const fetchMock = stubFetch({
      ok: true,
      format: "wav",
      url: "/api/jobs/j_abc/render.wav",
      filename: "mix.wav",
      size: 1024,
      duration_s: 12,
      sample_rate: 44100,
      channels: 2,
      tempo: 1.25,
      pitch: -2,
    });
    const res = await api.render("j_abc", {
      stems: [{ name: "vocals", gain: 0.8, pan: -0.3, mute: false, solo: true }],
      tempo: 1.25,
      pitch: -2,
    });
    expect(res.url).toBe("/api/jobs/j_abc/render.wav");
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/jobs/j_abc/render");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({
      stems: [{ name: "vocals", gain: 0.8, pan: -0.3, mute: false, solo: true }],
      tempo: 1.25,
      pitch: -2,
    });
  });

  it("propaga el error del servidor con su detalle", async () => {
    stubFetch("rubberband no está instalado en este entorno", false, 503);
    await expect(api.render("j_abc", { stems: [], tempo: 2, pitch: 0 })).rejects.toThrow(/503/);
  });
});

describe("api.stemUrl / renderUrl / zipUrl", () => {
  it("construye las URLs con el formato correcto", () => {
    expect(api.stemUrl("j_1", "vocals", "flac")).toBe("/api/jobs/j_1/stems/vocals.flac");
    expect(api.renderUrl("j_1")).toBe("/api/jobs/j_1/render.wav");
    expect(api.renderUrl("j_1", "mp3")).toBe("/api/jobs/j_1/render.mp3");
    expect(api.zipUrl("j_1")).toBe("/api/jobs/j_1/download.zip");
  });
});

describe("api.patchAnalysis", () => {
  it("hace PATCH con el cuerpo JSON", async () => {
    const fetchMock = stubFetch({ schema_version: 2, tempo: { bpm: 128 } });
    await api.patchAnalysis("j_1", { bpm: 128 });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/jobs/j_1/analysis");
    expect(init.method).toBe("PATCH");
    expect(JSON.parse(init.body)).toEqual({ bpm: 128 });
  });
});
