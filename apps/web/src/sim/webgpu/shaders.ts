export const DEPOSIT_SCALE = 256;

const prelude = `
struct Params {
  width: u32,
  height: u32,
  agentCount: u32,
  seed: u32,
  sensorAngle: f32,
  rotationAngle: f32,
  sensorOffset: f32,
  stepSize: f32,
  deposit: f32,
  decay: f32,
  diffusion: f32,
  foodStrength: f32,
  exposure: f32,
  bloom: f32,
  time: f32,
  pad: f32,
}

struct Agent {
  pos: vec2f,
  heading: f32,
  pad: f32,
}

fn pcg(v: u32) -> u32 {
  let s = v * 747796405u + 2891336453u;
  let w = ((s >> ((s >> 28u) + 4u)) ^ s) * 277803737u;
  return (w >> 22u) ^ w;
}

fn rand(i: u32, salt: u32) -> f32 {
  return f32(pcg(i ^ pcg(salt))) / 4294967295.0;
}
`;

const waterHelpers = `
fn isWaterCell(i: u32) -> bool {
  return ((water[i >> 2u] >> ((i & 3u) * 8u)) & 0xffu) != 0u;
}

fn cellOf(p: vec2f) -> i32 {
  if (p.x < 0.0 || p.y < 0.0 || p.x >= f32(P.width) || p.y >= f32(P.height)) {
    return -1;
  }
  return i32(u32(p.y) * P.width + u32(p.x));
}
`;

export const initShader = `
${prelude}
@group(0) @binding(0) var<uniform> P: Params;
@group(0) @binding(1) var<storage, read_write> agents: array<Agent>;
@group(0) @binding(2) var<storage, read> water: array<u32>;
${waterHelpers}

@compute @workgroup_size(256)
fn main(@builtin(global_invocation_id) gid: vec3u) {
  let i = gid.x;
  if (i >= arrayLength(&agents)) {
    return;
  }
  var pos = vec2f(0.0);
  for (var k = 0u; k < 16u; k++) {
    pos = vec2f(rand(i, P.seed + k * 2u) * f32(P.width), rand(i, P.seed + k * 2u + 1u) * f32(P.height));
    let c = cellOf(pos);
    if (c >= 0 && !isWaterCell(u32(c))) {
      break;
    }
  }
  agents[i] = Agent(pos, rand(i, P.seed + 977u) * 6.2831853, 0.0);
}
`;

export const stepShader = `
${prelude}
@group(0) @binding(0) var<uniform> P: Params;
@group(0) @binding(1) var<storage, read_write> agents: array<Agent>;
@group(0) @binding(2) var<storage, read> trail: array<f32>;
@group(0) @binding(3) var<storage, read_write> deposit: array<atomic<u32>>;
@group(0) @binding(4) var<storage, read> water: array<u32>;
${waterHelpers}

fn sense(p: vec2f, angle: f32) -> f32 {
  let q = p + vec2f(cos(angle), sin(angle)) * P.sensorOffset;
  let c = cellOf(q);
  if (c < 0 || isWaterCell(u32(c))) {
    return -1.0;
  }
  return trail[u32(c)];
}

@compute @workgroup_size(256)
fn main(@builtin(global_invocation_id) gid: vec3u) {
  let i = gid.x;
  if (i >= P.agentCount) {
    return;
  }
  var a = agents[i];
  let f = sense(a.pos, a.heading);
  let fl = sense(a.pos, a.heading + P.sensorAngle);
  let fr = sense(a.pos, a.heading - P.sensorAngle);
  if (f > fl && f > fr) {
  } else if (f < fl && f < fr) {
    a.heading += select(-P.rotationAngle, P.rotationAngle, rand(i, P.seed) < 0.5);
  } else if (fl < fr) {
    a.heading -= P.rotationAngle;
  } else if (fr < fl) {
    a.heading += P.rotationAngle;
  }
  let next = a.pos + vec2f(cos(a.heading), sin(a.heading)) * P.stepSize;
  let c = cellOf(next);
  if (c < 0 || isWaterCell(u32(c))) {
    a.heading = rand(i, P.seed ^ 0x9e3779b9u) * 6.2831853;
  } else {
    a.pos = next;
    atomicAdd(&deposit[u32(c)], u32(P.deposit * ${DEPOSIT_SCALE}.0));
  }
  agents[i] = a;
}
`;

export const diffuseShader = `
${prelude}
@group(0) @binding(0) var<uniform> P: Params;
@group(0) @binding(1) var<storage, read> trailIn: array<f32>;
@group(0) @binding(2) var<storage, read_write> trailOut: array<f32>;
@group(0) @binding(3) var<storage, read_write> deposit: array<atomic<u32>>;
@group(0) @binding(4) var<storage, read> food: array<f32>;
@group(0) @binding(5) var<storage, read> water: array<u32>;
${waterHelpers}

@compute @workgroup_size(16, 16)
fn main(@builtin(global_invocation_id) gid: vec3u) {
  if (gid.x >= P.width || gid.y >= P.height) {
    return;
  }
  let i = gid.y * P.width + gid.x;
  var sum = 0.0;
  for (var dy = -1; dy <= 1; dy++) {
    for (var dx = -1; dx <= 1; dx++) {
      let x = u32(clamp(i32(gid.x) + dx, 0, i32(P.width) - 1));
      let y = u32(clamp(i32(gid.y) + dy, 0, i32(P.height) - 1));
      sum += trailIn[y * P.width + x];
    }
  }
  var t = mix(trailIn[i], sum / 9.0, P.diffusion);
  t += f32(atomicExchange(&deposit[i], 0u)) / ${DEPOSIT_SCALE}.0;
  t += food[i] * P.foodStrength;
  t *= 1.0 - P.decay;
  if (isWaterCell(i)) {
    t = 0.0;
  }
  trailOut[i] = t;
}
`;

export const colorizeShader = `
${prelude}
@group(0) @binding(0) var<uniform> P: Params;
@group(0) @binding(1) var<storage, read> trail: array<f32>;
@group(0) @binding(2) var outTex: texture_storage_2d<rgba16float, write>;

fn ramp(t: f32) -> vec3f {
  let cyan = vec3f(0.247, 0.949, 0.878);
  let gold = vec3f(1.0, 0.784, 0.341);
  let magenta = vec3f(1.0, 0.31, 0.639);
  if (t < 0.55) {
    return mix(cyan * 0.35, cyan, smoothstep(0.0, 0.55, t));
  }
  if (t < 0.85) {
    return mix(cyan, gold, smoothstep(0.55, 0.85, t));
  }
  return mix(gold, magenta, smoothstep(0.85, 1.0, t));
}

@compute @workgroup_size(16, 16)
fn main(@builtin(global_invocation_id) gid: vec3u) {
  if (gid.x >= P.width || gid.y >= P.height) {
    return;
  }
  let v = trail[gid.y * P.width + gid.x];
  let n = 1.0 - exp(-max(v, 0.0) * P.exposure / 40.0);
  let color = ramp(n) * n * (0.6 + 2.4 * n * n);
  textureStore(outTex, vec2i(gid.xy), vec4f(color, 1.0));
}
`;

export const downsampleShader = `
@group(0) @binding(0) var src: texture_2d<f32>;
@group(0) @binding(1) var dst: texture_storage_2d<rgba16float, write>;

@compute @workgroup_size(16, 16)
fn main(@builtin(global_invocation_id) gid: vec3u) {
  let size = textureDimensions(dst);
  if (gid.x >= size.x || gid.y >= size.y) {
    return;
  }
  let srcSize = vec2i(textureDimensions(src)) - vec2i(1);
  let base = vec2i(gid.xy) * 2;
  var c = vec3f(0.0);
  for (var dy = 0; dy < 2; dy++) {
    for (var dx = 0; dx < 2; dx++) {
      c += textureLoad(src, min(base + vec2i(dx, dy), srcSize), 0).rgb;
    }
  }
  c *= 0.25;
  let lum = dot(c, vec3f(0.2126, 0.7152, 0.0722));
  let keep = smoothstep(0.08, 0.5, lum);
  textureStore(dst, vec2i(gid.xy), vec4f(c * keep, 1.0));
}
`;

export function blurShader(horizontal: boolean): string {
  const axis = horizontal ? "vec2i(k, 0)" : "vec2i(0, k)";
  return `
@group(0) @binding(0) var src: texture_2d<f32>;
@group(0) @binding(1) var dst: texture_storage_2d<rgba16float, write>;

const W = array<f32, 5>(0.2270270270, 0.1945945946, 0.1216216216, 0.0540540541, 0.0162162162);

@compute @workgroup_size(16, 16)
fn main(@builtin(global_invocation_id) gid: vec3u) {
  let size = vec2i(textureDimensions(dst));
  let p = vec2i(gid.xy);
  if (p.x >= size.x || p.y >= size.y) {
    return;
  }
  var c = textureLoad(src, p, 0).rgb * W[0];
  for (var k = 1; k < 5; k++) {
    let o = ${axis} * 2;
    c += textureLoad(src, clamp(p + o, vec2i(0), size - vec2i(1)), 0).rgb * W[k];
    c += textureLoad(src, clamp(p - o, vec2i(0), size - vec2i(1)), 0).rgb * W[k];
  }
  textureStore(dst, p, vec4f(c, 1.0));
}
`;
}

export const renderShader = `
struct Quad {
  nw: vec2f,
  ne: vec2f,
  sw: vec2f,
  bloom: f32,
  time: f32,
}

@group(0) @binding(0) var<uniform> Q: Quad;
@group(0) @binding(1) var samp: sampler;
@group(0) @binding(2) var base: texture_2d<f32>;
@group(0) @binding(3) var glow1: texture_2d<f32>;
@group(0) @binding(4) var glow2: texture_2d<f32>;

struct VOut {
  @builtin(position) pos: vec4f,
  @location(0) uv: vec2f,
}

@vertex
fn vs(@builtin(vertex_index) vi: u32) -> VOut {
  let uv = vec2f(f32(vi & 1u), f32(vi >> 1u));
  let p = Q.nw + (Q.ne - Q.nw) * uv.x + (Q.sw - Q.nw) * uv.y;
  var out: VOut;
  out.pos = vec4f(p, 0.0, 1.0);
  out.uv = uv;
  return out;
}

fn aces(x: vec3f) -> vec3f {
  return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), vec3f(0.0), vec3f(1.0));
}

fn grain(p: vec2f, t: f32) -> f32 {
  return fract(sin(dot(p + t, vec2f(12.9898, 78.233))) * 43758.5453) - 0.5;
}

@fragment
fn fs(in: VOut) -> @location(0) vec4f {
  let c = textureSample(base, samp, in.uv).rgb
    + Q.bloom * (0.7 * textureSample(glow1, samp, in.uv).rgb + 1.1 * textureSample(glow2, samp, in.uv).rgb);
  var m = aces(c * 1.2);
  let a = clamp(max(m.r, max(m.g, m.b)) * 1.25, 0.0, 1.0);
  m += vec3f(grain(in.pos.xy, Q.time) * 0.025 * a);
  m = clamp(m, vec3f(0.0), vec3f(a));
  return vec4f(m, a);
}
`;
