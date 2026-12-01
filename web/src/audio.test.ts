import { beforeEach, describe, expect, it, vi } from "vitest";
import { Metronome, StudioAudio, meterLevels } from "./audio";
import { type FakeAudioContext, installFakeAudio } from "../test/setup";

let fake: FakeAudioContext;

function engineWith(seconds = 2): { engine: StudioAudio; ctx: FakeAudioContext } {
  const engine = new StudioAudio();
  // insertar buffers directamente (sin fetch/decodeAudioData)
  (engine as unknown as { buffers: Map<string, AudioBuffer> }).buffers.set(
    "vocals",
    (engine.ctx as unknown as FakeAudioContext).makeBuffer(2, seconds),
  );
  (engine as unknown as { confs: Record<string, unknown> }).confs = {
    vocals: { gain: 0.9, pan: 0, mute: false, solo: false },
  };
  return { engine, ctx: engine.ctx as unknown as FakeAudioContext };
}

beforeEach(() => {
  fake = installFakeAudio();
  fake.currentTime = 0;
});

describe("StudioAudio", () => {
  it("crea un contexto y arranca en pausa", () => {
    const { engine } = engineWith();
    expect(engine.allLoaded).toBe(true);
    expect(engine.isPlaying).toBe(false);
    expect(engine.currentTime).toBe(0);
    expect(engine.durationOf("vocals")).toBe(2);
  });

  it("avanza el transporte con el reloj del AudioContext", async () => {
    const { engine, ctx } = engineWith();
    await engine.play();
    ctx.currentTime = 0.5;
    expect(engine.currentTime).toBeCloseTo(0.5, 5);
    engine.pause();
    ctx.currentTime = 3;
    expect(engine.currentTime).toBeCloseTo(0.5, 5); // congelado al pausar
  });

  it("el tiempo se multiplica por el ratio de tempo (tiempo de buffer)", async () => {
    const { engine, ctx } = engineWith();
    engine.setTempoPitch(2, 0);
    await engine.play();
    ctx.currentTime = 0.5;
    // con ratio 2 el buffer avanza el doble: 0.5 s reales = 1 s de buffer
    expect(engine.currentTime).toBeCloseTo(1.0, 5);
    expect(engine.tempoRate).toBe(2);
  });

  it("aplica playbackRate y detune a las fuentes", async () => {
    const { engine, ctx } = engineWith();
    engine.setTempoPitch(1.25, 300);
    await engine.play();
    expect(engine.tempoRate).toBe(1.25);
    const src = ctx.created[ctx.created.length - 1];
    expect(src.playbackRate.value).toBe(1.25);
    expect(src.detune.value).toBe(300);
  });

  it("cambiar el tempo en reproducción no salta la posición", async () => {
    const { engine, ctx } = engineWith();
    await engine.play();
    ctx.currentTime = 1.0;
    const before = engine.currentTime;
    engine.setTempoPitch(2, 0); // reinicia el transporte desde currentTime
    expect(engine.currentTime).toBeCloseTo(before, 5);
    expect(engine.isPlaying).toBe(true);
  });

  it("acota el ratio de tempo y el detune", () => {
    const { engine } = engineWith();
    engine.setTempoPitch(99, 0);
    expect(engine.tempoRate).toBe(4);
    engine.setTempoPitch(0.01, 0);
    expect(engine.tempoRate).toBe(0.25);
  });

  it("gain/mute/solo: el solo silencia el resto", () => {
    const { engine } = engineWith();
    const internals = engine as unknown as {
      confs: Record<string, { gain: number; pan: number; mute: boolean; solo: boolean }>;
      _gainFor: (n: string) => number;
    };
    internals.confs.drums = { gain: 1, pan: 0, mute: false, solo: false };
    engine.setConf("vocals", { gain: 0.5 });
    expect(internals._gainFor("vocals")).toBeCloseTo(0.5);
    engine.setConf("vocals", { mute: true });
    expect(internals._gainFor("vocals")).toBe(0);
    engine.setConf("vocals", { mute: false, solo: true });
    expect(internals._gainFor("vocals")).toBeCloseTo(0.5);
    expect(internals._gainFor("drums")).toBe(0); // exclusivo del solo
  });

  it("seek acota al final del buffer", async () => {
    const { engine } = engineWith(2);
    engine.seek(99);
    expect(engine.currentTime).toBe(2);
    engine.seek(-5);
    expect(engine.currentTime).toBe(0);
  });

  it("el loop salta a A al llegar a B", async () => {
    vi.useFakeTimers();
    try {
      const { engine, ctx } = engineWith(10);
      engine.loop = { enabled: true, a: 1, b: 2 };
      await engine.play();
      ctx.currentTime = 0.5;
      await engine.play(); // ya reproduciendo: no reinicia
      ctx.currentTime = 1.9;
      await vi.advanceTimersByTimeAsync(150);
      expect(engine.currentTime).toBeLessThan(2); // todavía dentro del loop
      ctx.currentTime = 2.1; // supera B
      await vi.advanceTimersByTimeAsync(150);
      expect(engine.currentTime).toBeCloseTo(1, 5); // saltó a A
      engine.pause();
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("Metronome", () => {
  it("usa la rejilla de beats del análisis", () => {
    const { engine } = engineWith();
    const metro = new Metronome(engine, { bpm: 120, beats_s: [0, 0.5, 1, 1.5, 2], downbeats_s: [0, 2] });
    expect(metro.isRunning).toBe(false);
    const internals = metro as unknown as { firstAtOrAfter: (p: number) => number; isDownbeat: (i: number) => boolean };
    expect(internals.firstAtOrAfter(0.4)).toBe(1);
    expect(internals.isDownbeat(0)).toBe(true);
    expect(internals.isDownbeat(1)).toBe(false);
  });

  it("convierte tiempo de buffer a tiempo real usando el ratio de tempo", async () => {
    const { engine, ctx } = engineWith();
    const metro = new Metronome(engine, { bpm: 120, beats_s: [0, 0.5, 1, 1.5] });
    engine.setTempoPitch(2, 0); // toca el doble de rápido
    await engine.play();
    const internals = metro as unknown as { ctxTimeFor: (songTime: number) => number };
    // 1 s de buffer = 0.5 s reales con ratio 2
    expect(internals.ctxTimeFor(1)).toBeCloseTo(ctx.currentTime + 0.5, 5);
  });

  it("sintetiza la rejilla por BPM cuando no hay beats", () => {
    const { engine } = engineWith();
    const metro = new Metronome(engine, { bpm: 60 });
    const internals = metro as unknown as { beatTime: (i: number) => number };
    expect(internals.beatTime(2)).toBeCloseTo(2, 5); // 60 bpm = 1 s por beat
  });
});

describe("meterLevels", () => {
  it("normaliza a 0..1 y responde al nivel", () => {
    const engine = new StudioAudio();
    const analyser = engine.analyser;
    const buf = new Uint8Array(analyser.fftSize);
    buf.fill(128);
    let levels = meterLevels(analyser);
    expect(levels.l).toBeGreaterThanOrEqual(0);
    expect(levels.l).toBeLessThanOrEqual(1);
    buf.fill(255); // señal al máximo
    levels = meterLevels(analyser);
    expect(levels.l).toBeGreaterThan(0.9);
    expect(levels.peak).toBeGreaterThan(0.9);
  });
});
