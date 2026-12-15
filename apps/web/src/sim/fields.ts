export const FOOD_CLIP_QUANTILE = 0.999;

export function quantile(values: Float32Array, q: number): number {
  const positive: number[] = [];
  for (const v of values) if (v > 0) positive.push(v);
  if (positive.length === 0) return 0;
  positive.sort((a, b) => a - b);
  const idx = Math.min(positive.length - 1, Math.max(0, Math.floor(q * (positive.length - 1))));
  return positive[idx] ?? 0;
}

export function foodField(population: Float32Array, water: Uint8Array): Float32Array<ArrayBuffer> {
  const clip = quantile(population, FOOD_CLIP_QUANTILE);
  const food = new Float32Array(population.length);
  if (clip <= 0) return food;
  for (let i = 0; i < population.length; i++) {
    if (water[i]) continue;
    const p = population[i] ?? 0;
    food[i] = Math.min(p, clip) / clip;
  }
  return food;
}

export function packWater(water: Uint8Array): Uint32Array<ArrayBuffer> {
  const words = new Uint32Array(Math.ceil(water.length / 4));
  for (let i = 0; i < water.length; i++) {
    if (water[i]) words[i >> 2]! |= 1 << ((i & 3) * 8);
  }
  return words;
}
