import type { SimParams } from "./params";

export type Backend = "webgpu" | "webgl2";

export type ScreenQuad = {
  nw: [number, number];
  ne: [number, number];
  sw: [number, number];
};

export type EngineInputs = {
  width: number;
  height: number;
  food: Float32Array<ArrayBuffer>;
  water: Uint8Array;
};

export type EngineState =
  | { phase: "starting" }
  | { phase: "running"; backend: Backend; fallbackReason: string | null }
  | { phase: "failed"; message: string };

export type EngineStats = {
  backend: Backend;
  agents: number;
  maxAgents: number;
  gpuMs: number | null;
};

export interface Engine {
  readonly backend: Backend;
  readonly maxAgents: number;
  setParams(params: SimParams): void;
  setAgentCount(count: number): void;
  reset(): void;
  frame(quad: ScreenQuad | null, canvasWidth: number, canvasHeight: number, time: number, simulate: boolean): void;
  stats(): EngineStats;
  destroy(): void;
}

export class EngineError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "EngineError";
  }
}

export function quadToClip(quad: ScreenQuad, w: number, h: number): Float32Array {
  const toClip = ([x, y]: [number, number]) => [(x / w) * 2 - 1, 1 - (y / h) * 2];
  const [nwx, nwy] = toClip(quad.nw);
  const [nex, ney] = toClip(quad.ne);
  const [swx, swy] = toClip(quad.sw);
  return new Float32Array([nwx!, nwy!, nex!, ney!, swx!, swy!, 0, 0]);
}

export const MIN_SMOOTH_FPS = 48;

export const CEILING_MEMORY_MS = 10_000;

export class AgentAutoScaler {
  private samples: number[] = [];
  private lastAdjust = 0;
  private refreshMs = Infinity;
  private ceiling = Infinity;
  private ceilingAt = -Infinity;

  constructor(
    private readonly min: number,
    private readonly max: number,
    private readonly minFps: number = MIN_SMOOTH_FPS,
  ) {}

  next(current: number, frameIntervalMs: number, now: number): number {
    if (frameIntervalMs > 250) {
      this.samples = [];
      return current;
    }
    this.samples.push(frameIntervalMs);
    if (this.samples.length > 120) this.samples.shift();
    if (now - this.lastAdjust < 1000 || this.samples.length < 4) return current;
    const sorted = [...this.samples].sort((a, b) => a - b);
    const median = sorted[Math.floor(sorted.length / 2)] ?? frameIntervalMs;
    const fast = sorted[Math.floor(sorted.length / 10)] ?? frameIntervalMs;
    this.refreshMs = Math.min(this.refreshMs, Math.max(fast, 4));
    const budget = 1000 / this.minFps;
    this.lastAdjust = now;
    this.samples = [];
    if (now - this.ceilingAt > CEILING_MEMORY_MS) this.ceiling = Infinity;
    let target = current;
    if (median > budget) {
      this.ceiling = Math.round(current * 0.92);
      this.ceilingAt = now;
      target = Math.round(current * Math.max(0.25, Math.min(0.8, (budget / median) * 0.9)));
    } else if (median <= this.refreshMs * 1.15) {
      target = Math.min(Math.round(current * 1.1), this.ceiling);
    }
    return Math.max(this.min, Math.min(this.max, target));
  }
}
