import { quadToClip, EngineError, type Engine, type EngineInputs, type EngineStats, type ScreenQuad } from "../engine";
import type { SimParams } from "../params";

const MAX_AGENTS = 600_000;
const AGENT_TEX_W = 1024;

const fullscreenVS = `#version 300 es
void main() {
  vec2 p = vec2(float((gl_VertexID & 1) * 2 - 1), float((gl_VertexID >> 1) * 2 - 1));
  gl_Position = vec4(p, 0.0, 1.0);
}`;

const common = `#version 300 es
precision highp float;
precision highp int;
precision highp usampler2D;
uniform ivec2 uGrid;
uniform uint uSeed;
uint pcg(uint v) {
  uint s = v * 747796405u + 2891336453u;
  uint w = ((s >> ((s >> 28u) + 4u)) ^ s) * 277803737u;
  return (w >> 22u) ^ w;
}
float rand(uint i, uint salt) {
  return float(pcg(i ^ pcg(salt))) / 4294967295.0;
}
`;

const agentFS = `${common}
uniform sampler2D uAgents;
uniform sampler2D uTrail;
uniform sampler2D uWater;
uniform int uCount;
uniform float uSA, uRA, uSO, uSS;
out vec4 outAgent;
bool blocked(vec2 p) {
  if (p.x < 0.0 || p.y < 0.0 || p.x >= float(uGrid.x) || p.y >= float(uGrid.y)) return true;
  return texelFetch(uWater, ivec2(p), 0).r > 0.5;
}
float sense(vec2 p, float a) {
  vec2 q = p + vec2(cos(a), sin(a)) * uSO;
  if (blocked(q)) return -1.0;
  return texelFetch(uTrail, ivec2(q), 0).r;
}
void main() {
  ivec2 t = ivec2(gl_FragCoord.xy);
  int idx = t.y * ${AGENT_TEX_W} + t.x;
  vec4 a = texelFetch(uAgents, t, 0);
  if (idx >= uCount) { outAgent = vec4(a.xyz, 0.0); return; }
  uint i = uint(idx);
  float f = sense(a.xy, a.z);
  float fl = sense(a.xy, a.z + uSA);
  float fr = sense(a.xy, a.z - uSA);
  float h = a.z;
  if (f > fl && f > fr) {
  } else if (f < fl && f < fr) {
    h += rand(i, uSeed) < 0.5 ? -uRA : uRA;
  } else if (fl < fr) {
    h -= uRA;
  } else if (fr < fl) {
    h += uRA;
  }
  vec2 next = a.xy + vec2(cos(h), sin(h)) * uSS;
  if (blocked(next)) {
    outAgent = vec4(a.xy, rand(i, uSeed ^ 0x9e3779b9u) * 6.2831853, 0.0);
  } else {
    outAgent = vec4(next, h, 1.0);
  }
}`;

const depositVS = `#version 300 es
precision highp float;
uniform sampler2D uAgents;
uniform ivec2 uGrid;
void main() {
  ivec2 t = ivec2(gl_VertexID % ${AGENT_TEX_W}, gl_VertexID / ${AGENT_TEX_W});
  vec4 a = texelFetch(uAgents, t, 0);
  if (a.w < 0.5) { gl_Position = vec4(2.0, 2.0, 0.0, 1.0); return; }
  vec2 cell = floor(a.xy) + 0.5;
  gl_Position = vec4(cell.x / float(uGrid.x) * 2.0 - 1.0, cell.y / float(uGrid.y) * 2.0 - 1.0, 0.0, 1.0);
  gl_PointSize = 1.0;
}`;

const depositFS = `#version 300 es
precision highp float;
uniform float uDeposit;
out vec4 outValue;
void main() { outValue = vec4(uDeposit, 0.0, 0.0, 1.0); }`;

const diffuseFS = `${common}
uniform sampler2D uTrail;
uniform sampler2D uDeposit;
uniform sampler2D uFood;
uniform sampler2D uWater;
uniform float uDiffusion, uFoodStrength, uDecay;
out vec4 outTrail;
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy);
  float sum = 0.0;
  for (int dy = -1; dy <= 1; dy++) {
    for (int dx = -1; dx <= 1; dx++) {
      sum += texelFetch(uTrail, clamp(p + ivec2(dx, dy), ivec2(0), uGrid - 1), 0).r;
    }
  }
  float t = mix(texelFetch(uTrail, p, 0).r, sum / 9.0, uDiffusion);
  t += texelFetch(uDeposit, p, 0).r;
  t += texelFetch(uFood, p, 0).r * uFoodStrength;
  t *= 1.0 - uDecay;
  if (texelFetch(uWater, p, 0).r > 0.5) t = 0.0;
  outTrail = vec4(t, 0.0, 0.0, 1.0);
}`;

const colorizeFS = `${common}
uniform sampler2D uTrail;
uniform float uExposure;
out vec4 outColor;
vec3 ramp(float t) {
  vec3 cyan = vec3(0.247, 0.949, 0.878);
  vec3 gold = vec3(1.0, 0.784, 0.341);
  vec3 magenta = vec3(1.0, 0.31, 0.639);
  if (t < 0.55) return mix(cyan * 0.35, cyan, smoothstep(0.0, 0.55, t));
  if (t < 0.85) return mix(cyan, gold, smoothstep(0.55, 0.85, t));
  return mix(gold, magenta, smoothstep(0.85, 1.0, t));
}
void main() {
  float v = texelFetch(uTrail, ivec2(gl_FragCoord.xy), 0).r;
  float n = 1.0 - exp(-max(v, 0.0) * uExposure / 40.0);
  outColor = vec4(ramp(n) * n * (0.6 + 2.4 * n * n), 1.0);
}`;

const blurFS = `#version 300 es
precision highp float;
uniform sampler2D uSrc;
uniform vec2 uDir;
uniform float uThreshold;
uniform vec2 uOut;
out vec4 outColor;
const float W[5] = float[5](0.2270270270, 0.1945945946, 0.1216216216, 0.0540540541, 0.0162162162);
void main() {
  vec2 size = vec2(textureSize(uSrc, 0));
  vec2 uv = gl_FragCoord.xy / uOut;
  vec2 res = vec2(1.0) / size;
  vec3 c = texture(uSrc, uv).rgb * W[0];
  for (int k = 1; k < 5; k++) {
    vec2 o = uDir * float(k) * 2.0 * res;
    c += texture(uSrc, uv + o).rgb * W[k];
    c += texture(uSrc, uv - o).rgb * W[k];
  }
  float lum = dot(c, vec3(0.2126, 0.7152, 0.0722));
  outColor = vec4(c * mix(1.0, smoothstep(0.08, 0.5, lum), uThreshold), 1.0);
}`;

const renderVS = `#version 300 es
uniform vec2 uNW, uNE, uSW;
out vec2 vUV;
void main() {
  vec2 uv = vec2(float(gl_VertexID & 1), float(gl_VertexID >> 1));
  vUV = uv;
  gl_Position = vec4(uNW + (uNE - uNW) * uv.x + (uSW - uNW) * uv.y, 0.0, 1.0);
}`;

const renderFS = `#version 300 es
precision highp float;
uniform sampler2D uBase;
uniform sampler2D uGlow;
uniform float uBloom, uTime;
in vec2 vUV;
out vec4 outColor;
vec3 aces(vec3 x) {
  return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0);
}
void main() {
  vec3 c = texture(uBase, vUV).rgb + uBloom * 1.6 * texture(uGlow, vUV).rgb;
  vec3 m = aces(c * 1.2);
  float a = clamp(max(m.r, max(m.g, m.b)) * 1.25, 0.0, 1.0);
  float g = fract(sin(dot(gl_FragCoord.xy + uTime, vec2(12.9898, 78.233))) * 43758.5453) - 0.5;
  m = clamp(m + g * 0.025 * a, 0.0, a);
  outColor = vec4(m, a);
}`;

type Target = { tex: WebGLTexture; fb: WebGLFramebuffer; w: number; h: number };

function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export class WebGL2Engine implements Engine {
  readonly backend = "webgl2" as const;
  readonly maxAgents = MAX_AGENTS;

  private readonly gl: WebGL2RenderingContext;
  private readonly agentTexH: number;
  private agents: [Target, Target];
  private trails: [Target, Target];
  private readonly deposit: Target;
  private readonly color: Target;
  private readonly glow: [Target, Target];
  private readonly foodTex: WebGLTexture;
  private readonly waterTex: WebGLTexture;
  private readonly progs: Record<string, WebGLProgram>;
  private readonly vao: WebGLVertexArrayObject;
  private params: SimParams | null = null;
  private agentCount = 100_000;
  private frameNo = 0;
  private lastFrameMs: number | null = null;
  private resetCount = 0;

  constructor(
    canvas: HTMLCanvasElement,
    private readonly inputs: EngineInputs,
    onLost: (reason: string) => void,
  ) {
    const gl = canvas.getContext("webgl2", { premultipliedAlpha: true, alpha: true, antialias: false });
    if (!gl) throw new EngineError("This browser supports neither WebGPU nor WebGL2.");
    if (!gl.getExtension("EXT_color_buffer_float")) {
      throw new EngineError("This GPU can't render to float textures (EXT_color_buffer_float).");
    }
    if (!gl.getExtension("EXT_float_blend")) {
      throw new EngineError("This GPU can't blend float textures (EXT_float_blend).");
    }
    this.gl = gl;
    canvas.addEventListener("webglcontextlost", (e) => {
      e.preventDefault();
      onLost("WebGL context lost");
    });

    const { width: W, height: H } = inputs;
    this.agentTexH = Math.ceil(MAX_AGENTS / AGENT_TEX_W);
    this.agents = [this.target(AGENT_TEX_W, this.agentTexH, gl.RGBA32F, gl.RGBA, gl.FLOAT, gl.NEAREST), this.target(AGENT_TEX_W, this.agentTexH, gl.RGBA32F, gl.RGBA, gl.FLOAT, gl.NEAREST)];
    this.trails = [this.target(W, H, gl.R32F, gl.RED, gl.FLOAT, gl.NEAREST), this.target(W, H, gl.R32F, gl.RED, gl.FLOAT, gl.NEAREST)];
    this.deposit = this.target(W, H, gl.R32F, gl.RED, gl.FLOAT, gl.NEAREST);
    this.color = this.target(W, H, gl.RGBA16F, gl.RGBA, gl.HALF_FLOAT, gl.LINEAR);
    const gw = Math.ceil(W / 2), gh = Math.ceil(H / 2);
    this.glow = [this.target(gw, gh, gl.RGBA16F, gl.RGBA, gl.HALF_FLOAT, gl.LINEAR), this.target(gw, gh, gl.RGBA16F, gl.RGBA, gl.HALF_FLOAT, gl.LINEAR)];

    this.foodTex = this.texture(W, H, gl.R32F, gl.RED, gl.FLOAT, gl.NEAREST, inputs.food);
    const waterF = new Float32Array(W * H);
    for (let i = 0; i < waterF.length; i++) waterF[i] = inputs.water[i] ? 1 : 0;
    this.waterTex = this.texture(W, H, gl.R32F, gl.RED, gl.FLOAT, gl.NEAREST, waterF);

    this.progs = {
      agent: this.program(fullscreenVS, agentFS),
      deposit: this.program(depositVS, depositFS),
      diffuse: this.program(fullscreenVS, diffuseFS),
      colorize: this.program(fullscreenVS, colorizeFS),
      blur: this.program(fullscreenVS, blurFS),
      render: this.program(renderVS, renderFS),
    };
    this.vao = gl.createVertexArray()!;
  }

  private texture(w: number, h: number, internal: number, format: number, type: number, filter: number, data: ArrayBufferView | null = null): WebGLTexture {
    const gl = this.gl;
    const tex = gl.createTexture()!;
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texImage2D(gl.TEXTURE_2D, 0, internal, w, h, 0, format, type, data);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, filter);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, filter);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    return tex;
  }

  private target(w: number, h: number, internal: number, format: number, type: number, filter: number): Target {
    const gl = this.gl;
    const tex = this.texture(w, h, internal, format, type, filter);
    const fb = gl.createFramebuffer()!;
    gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
    if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE) {
      throw new EngineError("This GPU can't use the float render targets the simulation needs.");
    }
    return { tex, fb, w, h };
  }

  private program(vs: string, fs: string): WebGLProgram {
    const gl = this.gl;
    const compile = (type: number, src: string) => {
      const s = gl.createShader(type)!;
      gl.shaderSource(s, src);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
        throw new EngineError(`Shader failed to compile: ${gl.getShaderInfoLog(s) ?? "unknown error"}`);
      }
      return s;
    };
    const p = gl.createProgram()!;
    gl.attachShader(p, compile(gl.VERTEX_SHADER, vs));
    gl.attachShader(p, compile(gl.FRAGMENT_SHADER, fs));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
      throw new EngineError(`Shader failed to link: ${gl.getProgramInfoLog(p) ?? "unknown error"}`);
    }
    return p;
  }

  private use(name: string): WebGLProgram {
    const p = this.progs[name]!;
    this.gl.useProgram(p);
    return p;
  }

  private bindTex(p: WebGLProgram, name: string, unit: number, tex: WebGLTexture): void {
    const gl = this.gl;
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.uniform1i(gl.getUniformLocation(p, name), unit);
  }

  private f(p: WebGLProgram, name: string, ...v: number[]): void {
    const loc = this.gl.getUniformLocation(p, name);
    if (v.length === 1) this.gl.uniform1f(loc, v[0]!);
    else this.gl.uniform2f(loc, v[0]!, v[1]!);
  }

  private grid(p: WebGLProgram): void {
    const gl = this.gl;
    gl.uniform2i(gl.getUniformLocation(p, "uGrid"), this.inputs.width, this.inputs.height);
    gl.uniform1ui(gl.getUniformLocation(p, "uSeed"), (this.frameNo * 2654435761) >>> 0);
  }

  private drawTo(t: Target): void {
    const gl = this.gl;
    gl.bindFramebuffer(gl.FRAMEBUFFER, t.fb);
    gl.viewport(0, 0, t.w, t.h);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  }

  setParams(params: SimParams): void {
    this.params = params;
  }

  setAgentCount(count: number): void {
    this.agentCount = Math.max(1, Math.min(MAX_AGENTS, Math.round(count)));
  }

  reset(): void {
    const gl = this.gl;
    const { width: W, height: H, water } = this.inputs;
    const rand = mulberry32(++this.resetCount * 7919);
    const data = new Float32Array(AGENT_TEX_W * this.agentTexH * 4);
    for (let i = 0; i < MAX_AGENTS; i++) {
      let x = 0, y = 0;
      for (let k = 0; k < 16; k++) {
        x = rand() * W;
        y = rand() * H;
        if (!water[Math.floor(y) * W + Math.floor(x)]) break;
      }
      data.set([x, y, rand() * Math.PI * 2, 0], i * 4);
    }
    for (const t of this.agents) {
      gl.bindTexture(gl.TEXTURE_2D, t.tex);
      gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, AGENT_TEX_W, this.agentTexH, gl.RGBA, gl.FLOAT, data);
    }
    for (const t of [...this.trails, this.deposit]) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, t.fb);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
    }
  }

  frame(quad: ScreenQuad | null, canvasWidth: number, canvasHeight: number, time: number, simulate: boolean): void {
    const p = this.params;
    if (!p) return;
    const started = performance.now();
    const gl = this.gl;
    gl.bindVertexArray(this.vao);
    gl.disable(gl.BLEND);
    const steps = simulate ? Math.max(1, Math.round(p.stepsPerFrame)) : 0;
    for (let s = 0; s < steps; s++) {
      this.frameNo++;
      let prog = this.use("agent");
      this.grid(prog);
      this.bindTex(prog, "uAgents", 0, this.agents[0].tex);
      this.bindTex(prog, "uTrail", 1, this.trails[0].tex);
      this.bindTex(prog, "uWater", 2, this.waterTex);
      gl.uniform1i(gl.getUniformLocation(prog, "uCount"), this.agentCount);
      this.f(prog, "uSA", (p.sensorAngleDeg * Math.PI) / 180);
      this.f(prog, "uRA", (p.rotationAngleDeg * Math.PI) / 180);
      this.f(prog, "uSO", p.sensorOffset);
      this.f(prog, "uSS", p.stepSize);
      this.drawTo(this.agents[1]);
      this.agents = [this.agents[1], this.agents[0]];

      prog = this.use("deposit");
      this.grid(prog);
      this.bindTex(prog, "uAgents", 0, this.agents[0].tex);
      this.f(prog, "uDeposit", p.deposit);
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.deposit.fb);
      gl.viewport(0, 0, this.deposit.w, this.deposit.h);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE);
      gl.drawArrays(gl.POINTS, 0, this.agentCount);
      gl.disable(gl.BLEND);

      prog = this.use("diffuse");
      this.grid(prog);
      this.bindTex(prog, "uTrail", 0, this.trails[0].tex);
      this.bindTex(prog, "uDeposit", 1, this.deposit.tex);
      this.bindTex(prog, "uFood", 2, this.foodTex);
      this.bindTex(prog, "uWater", 3, this.waterTex);
      this.f(prog, "uDiffusion", p.diffusion);
      this.f(prog, "uFoodStrength", p.foodStrength);
      this.f(prog, "uDecay", p.decay);
      this.drawTo(this.trails[1]);
      this.trails = [this.trails[1], this.trails[0]];
    }

    let prog = this.use("colorize");
    this.grid(prog);
    this.bindTex(prog, "uTrail", 0, this.trails[0].tex);
    this.f(prog, "uExposure", p.exposure);
    this.drawTo(this.color);

    prog = this.use("blur");
    this.bindTex(prog, "uSrc", 0, this.color.tex);
    this.f(prog, "uDir", 1, 0);
    this.f(prog, "uThreshold", 1);
    this.f(prog, "uOut", this.glow[0].w, this.glow[0].h);
    this.drawTo(this.glow[0]);
    this.bindTex(prog, "uSrc", 0, this.glow[0].tex);
    this.f(prog, "uDir", 0, 1);
    this.f(prog, "uThreshold", 0);
    this.drawTo(this.glow[1]);

    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, canvasWidth, canvasHeight);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    if (quad) {
      prog = this.use("render");
      const c = quadToClip(quad, canvasWidth, canvasHeight);
      this.f(prog, "uNW", c[0]!, c[1]!);
      this.f(prog, "uNE", c[2]!, c[3]!);
      this.f(prog, "uSW", c[4]!, c[5]!);
      this.f(prog, "uBloom", p.bloom);
      this.f(prog, "uTime", time);
      this.bindTex(prog, "uBase", 0, this.color.tex);
      this.bindTex(prog, "uGlow", 1, this.glow[1].tex);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }
    this.lastFrameMs = performance.now() - started;
  }

  stats(): EngineStats {
    return { backend: this.backend, agents: this.agentCount, maxAgents: MAX_AGENTS, gpuMs: this.lastFrameMs };
  }

  destroy(): void {
    this.gl.getExtension("WEBGL_lose_context")?.loseContext();
  }
}
