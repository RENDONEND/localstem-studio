import "@testing-library/jest-dom/vitest";
import { afterEach, vi } from "vitest";
import { cleanup } from "@testing-library/react";

/**
 * jsdom no implementa Web Audio. Este doble mínimo permite probar el motor
 * (`StudioAudio`, `Metronome`) sin navegador: el tiempo del AudioContext es
 * manual (`fake.ctx.currentTime = t`).
 */
export class FakeAudioParam {
  value: number;
  constructor(value = 0) {
    this.value = value;
  }
  setValueAtTime(v: number) {
    this.value = v;
  }
  linearRampToValueAtTime(v: number) {
    this.value = v;
  }
  exponentialRampToValueAtTime(v: number) {
    this.value = v;
  }
  setTargetAtTime(v: number) {
    this.value = v;
  }
  cancelScheduledValues() {}
}

export class FakeGainNode {
  gain = new FakeAudioParam(1);
  connect() {
    return this;
  }
  disconnect() {}
}

export class FakePannerNode {
  pan = new FakeAudioParam(0);
  connect() {
    return this;
  }
  disconnect() {}
}

export class FakeAnalyserNode {
  fftSize = 2048;
  frequencyBinCount = 1024;
  connect() {
    return this;
  }
  disconnect() {}
  getByteTimeDomainData(_a: Uint8Array) {}
  getByteFrequencyData(a: Uint8Array) {
    a.fill(0);
  }
}

export class FakeBufferSource {
  buffer: unknown = null;
  loop = false;
  playbackRate = new FakeAudioParam(1);
  detune = new FakeAudioParam(0);
  onended: (() => void) | null = null;
  startedAt = 0;
  connect() {
    return this;
  }
  disconnect() {}
  start(_when = 0, offset = 0) {
    this.startedAt = offset;
  }
  stop() {
    this.onended?.();
  }
}

export class FakeOscillator {
  type = "sine";
  frequency = new FakeAudioParam(440);
  connect() {
    return this;
  }
  disconnect() {}
  start() {}
  stop() {}
}

export class FakeAudioContext {
  currentTime = 0;
  state: AudioContextState = "running";
  sampleRate = 44100;
  destination = {} as AudioDestinationNode;
  created: FakeBufferSource[] = [];
  constructor() {
    (globalThis as unknown as { __fakeCtx: FakeAudioContext }).__fakeCtx = this;
  }
  createGain() {
    return new FakeGainNode();
  }
  createStereoPanner() {
    return new FakePannerNode();
  }
  createAnalyser() {
    return new FakeAnalyserNode();
  }
  createBufferSource() {
    const s = new FakeBufferSource();
    this.created.push(s);
    return s;
  }
  createOscillator() {
    return new FakeOscillator();
  }
  async resume() {
    this.state = "running";
  }
  async close() {
    this.state = "closed";
  }
  // buffer sintético: N muestras por canal
  makeBuffer(channels = 2, seconds = 1, sr = 44100): AudioBuffer {
    const len = Math.max(1, Math.floor(seconds * sr));
    const data = Array.from({ length: channels }, () => new Float32Array(len));
    return {
      numberOfChannels: channels,
      length: len,
      duration: seconds,
      sampleRate: sr,
      getChannelData: (i: number) => data[i],
    } as unknown as AudioBuffer;
  }
}

/** Instala el doble global y devuelve un puntero para avanzar el reloj. */
export function installFakeAudio(): FakeAudioContext {
  const ctx = new FakeAudioContext();
  (globalThis as unknown as { AudioContext: unknown }).AudioContext = function AudioContextStub() {
    return ctx;
  } as unknown as typeof AudioContext;
  return ctx;
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
