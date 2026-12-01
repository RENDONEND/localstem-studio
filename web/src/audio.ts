export interface TrackConf {
  gain: number;
  pan: number;
  mute: boolean;
  solo: boolean;
}

/**
 * Motor Web Audio. Un único AudioContext = un único reloj:
 * todos los stems comparten sample-accurate sync (plan §4.3 / R6).
 */
export class StudioAudio {
  readonly ctx: AudioContext;
  private master: GainNode;
  readonly analyser: AnalyserNode;
  private buffers = new Map<string, AudioBuffer>();
  private nodes = new Map<
    string,
    { src: AudioBufferSourceNode; gain: GainNode; pan: StereoPannerNode; conf: TrackConf }
  >();
  private confs: Record<string, TrackConf> = {};
  private playing = false;
  private offset = 0; // posición lógica (seg) del transporte
  private startedCtx = 0; // ctx.currentTime cuando arrancó el offset actual
  private startedOffset = 0;
  private timer: number | null = null;
  private tempo = 1; // ratio (0.25..4); 1 = sin cambio
  private detune = 0; // cents (semitonos * 100)
  loop = { enabled: false, a: 0, b: 0 };
  onTime: (t: number) => void = () => {};
  onPlayState: (playing: boolean) => void = () => {};

  get startedCtxTime(): number {
    return this.startedCtx;
  }

  get transportOffset(): number {
    return this.offset;
  }

  get tempoRate(): number {
    return this.tempo;
  }

  setTempoPitch(rate: number, cents: number) {
    const r = Math.min(4, Math.max(0.25, rate));
    const c = Math.min(1200, Math.max(-1200, cents));
    if (this.tempo === r && this.detune === c) return;
    if (!this.playing) {
      this.tempo = r;
      this.detune = c;
      return;
    }
    const t = this.currentTime; // posición previa (tiempo de buffer)
    this.tempo = r;
    this.detune = c;
    this.offset = t;
    this._restart();
  }

  constructor() {
    this.ctx = new AudioContext();
    this.master = this.ctx.createGain();
    this.master.gain.value = 0.9;
    this.analyser = this.ctx.createAnalyser();
    this.analyser.fftSize = 512;
    this.master.connect(this.analyser);
    this.analyser.connect(this.ctx.destination);
  }

  async load(name: string, url: string): Promise<AudioBuffer> {
    const res = await fetch(url);
    if (!res.ok) throw new Error(`HTTP ${res.status} al cargar ${name}`);
    const buf = await res.arrayBuffer();
    const audio = await this.ctx.decodeAudioData(buf);
    this.buffers.set(name, audio);
    this.confs[name] = { gain: 0.9, pan: 0, mute: false, solo: false };
    return audio;
  }

  durationOf(name: string): number {
    return this.buffers.get(name)?.duration ?? 0;
  }

  get allLoaded(): boolean {
    return this.buffers.size > 0;
  }

  async ensureStarted(): Promise<void> {
    if (this.ctx.state === "suspended") await this.ctx.resume();
  }

  get isPlaying() {
    return this.playing;
  }

  get currentTime(): number {
    if (!this.playing) return this.offset;
    // el buffer avanza a `tempo`x: posición = offset + dt*tempo (tiempo de buffer)
    const t = this.offset + (this.ctx.currentTime - this.startedCtx) * this.tempo;
    return t >= 0 ? t : 0;
  }

  setConf(name: string, patch: Partial<TrackConf>) {
    const conf = this.confs[name];
    if (!conf) return;
    this.confs[name] = { ...conf, ...patch };
    const node = this.nodes.get(name);
    if (node) node.gain.gain.setTargetAtTime(this._gainFor(name), this.ctx.currentTime, 0.02);
  }

  _gainFor(name: string): number {
    const conf = this.confs[name];
    if (!conf) return 0.9;
    const soloActive = Object.values(this.confs).some((c) => c.solo);
    return conf.mute || (soloActive && !conf.solo) ? 0 : conf.gain;
  }

  async play() {
    await this.ensureStarted();
    if (this.playing) return;
    if (this.offset >= this._maxDur()) this.offset = 0;
    this._spawnAll();
    this.playing = true;
    this.startedCtx = this.ctx.currentTime;
    this.startedOffset = this.offset;
    this.onPlayState(true);
    this.timer = window.setInterval(() => {
      const t = this.currentTime;
      this.onTime(t);
      if (this.loop.enabled && t >= this.loop.b) {
        this.offset = this.loop.a;
        this._restart();
      } else if (!this.loop.enabled && t >= this._maxDur()) {
        this.playing = false;
        this.offset = this._maxDur();
        this.onTime(this.offset);
        this._stopNodes();
        if (this.timer) clearInterval(this.timer);
        this.timer = null;
        this.onPlayState(false);
      }
    }, 100);
  }

  pause() {
    if (!this.playing) return;
    this.offset = this.currentTime;
    this.playing = false;
    this._stopNodes();
    if (this.timer) {
      clearInterval(this.timer);
      this.timer = null;
    }
    this.onTime(this.offset);
    this.onPlayState(false);
  }

  stop() {
    this.pause();
    this.offset = 0;
    this.onTime(0);
  }

  seek(t: number) {
    const max = this._maxDur();
    this.offset = Math.max(0, Math.min(t, max));
    if (this.playing) this._restart();
    else this.onTime(this.offset);
  }

  _restart() {
    this._stopNodes();
    this.startedCtx = this.ctx.currentTime;
    this.startedOffset = this.offset;
    this._spawnAll();
  }

  _spawnAll() {
    this.nodes.clear();
    for (const [name, buf] of this.buffers) {
      const src = this.ctx.createBufferSource();
      src.buffer = buf;
      src.loop = false;
      src.playbackRate.value = this.tempo;
      src.detune.value = this.detune;
      const gain = this.ctx.createGain();
      gain.gain.value = this._gainFor(name);
      const pan = this.ctx.createStereoPanner();
      pan.pan.value = this.confs[name]?.pan ?? 0;
      src.connect(gain);
      gain.connect(pan);
      pan.connect(this.master);
      const when = this.ctx.currentTime + 0.01;
      src.start(when, Math.max(0, this.startedOffset));
      this.nodes.set(name, { src, gain, pan, conf: this.confs[name] });
    }
  }

  _stopNodes() {
    for (const n of this.nodes.values()) {
      try {
        n.src.stop();
      } catch {
        /* already stopped */
      }
      n.src.disconnect();
      n.gain.disconnect();
      n.pan.disconnect();
    }
    this.nodes.clear();
  }

  _maxDur(): number {
    let m = 0;
    for (const b of this.buffers.values()) m = Math.max(m, b.duration);
    return m;
  }

  setMasterGain(gain: number) {
    this.master.gain.setTargetAtTime(gain, this.ctx.currentTime, 0.02);
  }

  dispose() {
    this.pause();
    this.ctx.close().catch(() => undefined);
  }
}

/** Datos del medidor maestro (rms/octuple-decibel por canal) para la UI. */
export function meterLevels(analyser: AnalyserNode): { l: number; r: number; peak: number } {
  const buf = new Uint8Array(analyser.frequencyBinCount);
  analyser.getByteTimeDomainData(buf);
  let sum = 0;
  let peak = 0;
  for (let i = 0; i < buf.length; i++) {
    const v = (buf[i] - 128) / 128;
    sum += v * v;
    if (Math.abs(v) > peak) peak = Math.abs(v);
  }
  const rms = Math.sqrt(sum / buf.length);
  const db = 20 * Math.log10(rms + 1e-6);
  const norm = Math.max(0, Math.min(1, (db + 60) / 60));
  return { l: norm, r: norm, peak };
}

export interface MetronomeGrid {
  bpm: number;
  beats_s?: number[];
  downbeats_s?: number[];
}

/**
 * Metrónomo sincronizado con el transporte (StudioAudio): busca la rejilla de
 * beats en el análisis y si no hay, la sintetiza con el BPM actual. Programación
 * por lookahead (setInterval 25 ms, horizonte +0.1 s) sobre el mismo AudioContext.
 */
export class Metronome {
  private engine: StudioAudio;
  private grid: number[] | null = null;
  private downs = new Set<number>();
  private bpm = 120;
  private next = 0;
  private timer: number | null = null;
  readonly gainValue = 0.15;

  constructor(engine: StudioAudio, grid?: Partial<MetronomeGrid>) {
    this.engine = engine;
    if (grid) this.setGrid(grid);
  }

  get isRunning(): boolean {
    return this.timer != null;
  }

  private interval(): number {
    return 60 / Math.max(20, this.bpm);
  }

  setGrid(grid: Partial<MetronomeGrid>) {
    if (grid.bpm && grid.bpm > 0) this.bpm = grid.bpm;
    this.grid = grid.beats_s && grid.beats_s.length ? [...grid.beats_s] : null;
    this.downs = new Set((grid.downbeats_s ?? []).map((x) => Math.round(x * 1000)));
    if (this.timer != null) this.sync();
  }

  setBpm(bpm: number) {
    if (!(bpm > 0)) return;
    this.bpm = bpm;
    if (this.timer != null) this.sync();
  }

  start() {
    if (this.timer != null) return;
    this.sync();
    this.timer = window.setInterval(this.tick, 25);
  }

  stop() {
    if (this.timer != null) {
      clearInterval(this.timer);
      this.timer = null;
    }
  }

  sync() {
    this.next = this.firstAtOrAfter(this.engine.currentTime);
  }

  dispose() {
    this.stop();
  }

  private firstAtOrAfter(pos: number): number {
    if (this.grid) {
      for (let i = 0; i < this.grid.length; i++) if (this.grid[i] >= pos - 0.005) return i;
      return this.grid.length;
    }
    return Math.max(0, Math.ceil(pos / this.interval()));
  }

  private beatTime(i: number): number {
    if (this.grid) {
      if (i < this.grid.length) return this.grid[i];
      const last = this.grid[this.grid.length - 1];
      return last + (i - (this.grid.length - 1)) * this.interval();
    }
    return i * this.interval();
  }

  private isDownbeat(i: number): boolean {
    return this.downs.size > 0 ? this.downs.has(Math.round(this.beatTime(i) * 1000)) : i % 4 === 0;
  }

  private ctxTimeFor(songTime: number): number {
    // el buffer avanza `tempo`x en el tiempo real: real = empezar + buffer/rate
    return this.engine.startedCtxTime + (songTime - this.engine.transportOffset) / this.engine.tempoRate;
  }

  private tick = () => {
    const ctx = this.engine.ctx;
    const horizon = ctx.currentTime + 0.1;
    let guard = 0;
    while (guard++ < 2048 && this.ctxTimeFor(this.beatTime(this.next)) <= horizon) {
      const when = this.ctxTimeFor(this.beatTime(this.next));
      if (when >= ctx.currentTime) this.click(when, this.isDownbeat(this.next));
      this.next++;
    }
  };

  private click(when: number, downbeat: boolean) {
    const ctx = this.engine.ctx;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "square";
    osc.frequency.value = downbeat ? 1500 : 1000;
    gain.gain.setValueAtTime(0.0001, when);
    gain.gain.linearRampToValueAtTime(this.gainValue, when + 0.003);
    gain.gain.exponentialRampToValueAtTime(0.0001, when + 0.045);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(when);
    osc.stop(when + 0.05);
  }
}
