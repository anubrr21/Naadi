export type SimParams = {
  sensorAngleDeg: number;
  rotationAngleDeg: number;
  sensorOffset: number;
  stepSize: number;
  deposit: number;
  decay: number;
  diffusion: number;
  foodStrength: number;
  stepsPerFrame: number;
  exposure: number;
  bloom: number;
};

export const JONES_DEFAULTS: SimParams = {
  sensorAngleDeg: 22.5,
  rotationAngleDeg: 45,
  sensorOffset: 9,
  stepSize: 1,
  deposit: 5,
  decay: 0.1,
  diffusion: 1,
  foodStrength: 2,
  stepsPerFrame: 1,
  exposure: 1,
  bloom: 0.9,
};

export type ParamSpec = {
  key: keyof SimParams;
  label: string;
  min: number;
  max: number;
  step: number;
  unit?: string;
  hint: string;
};

export const PARAM_SPECS: ParamSpec[] = [
  { key: "sensorAngleDeg", label: "Sensor angle", min: 5, max: 90, step: 0.5, unit: "°", hint: "Angle between the front sensor and each side sensor (SA)." },
  { key: "rotationAngleDeg", label: "Rotation angle", min: 5, max: 90, step: 0.5, unit: "°", hint: "How far an agent turns toward the stronger side (RA)." },
  { key: "sensorOffset", label: "Sensor distance", min: 1, max: 30, step: 1, unit: " cells", hint: "How far ahead the sensors look (SO)." },
  { key: "stepSize", label: "Step size", min: 0.25, max: 3, step: 0.25, unit: " cells", hint: "Distance moved per step (SS)." },
  { key: "deposit", label: "Trail deposit", min: 0.5, max: 20, step: 0.5, hint: "Trail left behind after each successful move (depT)." },
  { key: "decay", label: "Trail decay", min: 0.01, max: 0.5, step: 0.01, hint: "Fraction of the trail lost every step." },
  { key: "diffusion", label: "Diffusion", min: 0, max: 1, step: 0.05, hint: "Blend toward the 3 × 3 mean every step (1 = full mean filter)." },
  { key: "foodStrength", label: "Food strength", min: 0, max: 10, step: 0.1, hint: "Attractant added per step at the most populated cells; scales with real population." },
  { key: "stepsPerFrame", label: "Steps per frame", min: 1, max: 4, step: 1, hint: "Simulation steps run for each drawn frame." },
];

export const LOOK_SPECS: ParamSpec[] = [
  { key: "exposure", label: "Exposure", min: 0.2, max: 4, step: 0.05, hint: "Brightness of the trails." },
  { key: "bloom", label: "Glow", min: 0, max: 2, step: 0.05, hint: "Strength of the bloom glow." },
];
