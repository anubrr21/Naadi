import { describe, expect, it } from "vitest";
import { foodField, packWater, quantile } from "./fields";
import { AgentAutoScaler, quadToClip } from "./engine";

describe("foodField", () => {
  it("is proportional to population below the clip and zero on water", () => {
    const pop = new Float32Array([0, 10, 20, 40, 1000]);
    const water = new Uint8Array([0, 0, 1, 0, 0]);
    const food = foodField(pop, water);
    const clip = quantile(pop, 0.999);
    expect(food[0]).toBe(0);
    expect(food[2]).toBe(0);
    expect(food[1]! / food[3]!).toBeCloseTo(Math.min(10, clip) / Math.min(40, clip));
    expect(Math.max(...food)).toBeLessThanOrEqual(1);
  });

  it("returns all zeros when there's no population", () => {
    expect([...foodField(new Float32Array(4), new Uint8Array(4))]).toEqual([0, 0, 0, 0]);
  });
});

describe("packWater", () => {
  it("packs one byte per cell into 32-bit words", () => {
    const words = packWater(new Uint8Array([1, 0, 0, 1, 0, 1]));
    expect(words[0]).toBe(0x01000001);
    expect(words[1]).toBe(0x00000100);
  });
});

describe("quadToClip", () => {
  it("maps screen corners to clip space", () => {
    const c = quadToClip({ nw: [0, 0], ne: [100, 0], sw: [0, 50] }, 100, 50);
    expect([...c.subarray(0, 6)]).toEqual([-1, 1, 1, 1, -1, -1]);
  });
});

describe("AgentAutoScaler", () => {
  const run = (scaler: AgentAutoScaler, start: number, interval: number, from: number, to: number) => {
    let count = start;
    for (let t = from; t <= to; t += interval) count = scaler.next(count, interval, t);
    return count;
  };

  it("cuts agents when frames fall below 48 fps", () => {
    expect(run(new AgentAutoScaler(1000, 100_000), 50_000, 25, 0, 1100)).toBe(37_500);
  });

  it("cuts hard when frames are far too slow", () => {
    expect(run(new AgentAutoScaler(1000, 400_000), 400_000, 200, 0, 1000)).toBe(100_000);
  });

  it("adds agents only while frames keep pace with the display", () => {
    expect(run(new AgentAutoScaler(1000, 100_000), 50_000, 16.7, 0, 1100)).toBe(55_000);
  });

  it("holds steady between 48 fps and the display rate", () => {
    const scaler = new AgentAutoScaler(1000, 100_000);
    const warm = run(scaler, 50_000, 16.7, 0, 1100);
    expect(run(scaler, warm, 20, 1120, 4200)).toBe(warm);
  });

  it("doesn't climb back past a count that was too slow", () => {
    const scaler = new AgentAutoScaler(1000, 200_000);
    let count = run(scaler, 100_000, 16.7, 0, 1100);
    count = run(scaler, count, 25, 1120, 2200);
    const ceiling = Math.round(110_000 * 0.92);
    count = run(scaler, count, 16.7, 2210, 9000);
    expect(count).toBeLessThanOrEqual(ceiling);
  });

  it("ignores long gaps such as a hidden tab", () => {
    expect(run(new AgentAutoScaler(1000, 100_000), 50_000, 1000, 0, 5000)).toBe(50_000);
  });

  it("stays within its limits", () => {
    expect(run(new AgentAutoScaler(45_000, 52_000), 50_000, 16.7, 0, 1100)).toBe(52_000);
  });
});
