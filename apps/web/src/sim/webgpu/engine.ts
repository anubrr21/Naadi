import { packWater } from "../fields";
import { quadToClip, EngineError, type Engine, type EngineInputs, type EngineStats, type ScreenQuad } from "../engine";
import type { SimParams } from "../params";
import {
  blurShader,
  colorizeShader,
  diffuseShader,
  downsampleShader,
  initShader,
  renderShader,
  stepShader,
} from "./shaders";

const MAX_AGENTS = 2_000_000;
const AGENT_BYTES = 16;
const PARAMS_BYTES = 64;
const QUAD_BYTES = 32;
const TEX_FORMAT: GPUTextureFormat = "rgba16float";

type Level = { a: GPUTexture; b: GPUTexture; w: number; h: number };

export class WebGPUEngine implements Engine {
  readonly backend = "webgpu" as const;
  readonly maxAgents: number;

  private agentCount: number;
  private params: SimParams | null = null;
  private frameNo = 0;
  private cur = 0;
  private gpuMs: number | null = null;
  private pendingTiming = false;
  private destroyed = false;

  private readonly paramsBuf: GPUBuffer;
  private readonly quadBuf: GPUBuffer;
  private readonly agents: GPUBuffer;
  private readonly trails: [GPUBuffer, GPUBuffer];
  private readonly deposit: GPUBuffer;
  private readonly food: GPUBuffer;
  private readonly water: GPUBuffer;
  private readonly colorTex: GPUTexture;
  private readonly levels: [Level, Level];

  private readonly initPipe: GPUComputePipeline;
  private readonly stepPipe: GPUComputePipeline;
  private readonly diffusePipe: GPUComputePipeline;
  private readonly colorizePipe: GPUComputePipeline;
  private readonly downPipe: GPUComputePipeline;
  private readonly blurHPipe: GPUComputePipeline;
  private readonly blurVPipe: GPUComputePipeline;
  private readonly renderPipe: GPURenderPipeline;

  private readonly initBG: GPUBindGroup;
  private readonly stepBG: [GPUBindGroup, GPUBindGroup];
  private readonly diffuseBG: [GPUBindGroup, GPUBindGroup];
  private readonly colorizeBG: [GPUBindGroup, GPUBindGroup];
  private readonly bloomBGs: { pipe: GPUComputePipeline; bg: GPUBindGroup; w: number; h: number }[];
  private readonly renderBG: GPUBindGroup;

  static async create(
    canvas: HTMLCanvasElement,
    inputs: EngineInputs,
    onLost: (reason: string) => void,
  ): Promise<WebGPUEngine> {
    if (!("gpu" in navigator) || !navigator.gpu) {
      throw new EngineError("This browser doesn't support WebGPU.");
    }
    const adapter = await navigator.gpu.requestAdapter({ powerPreference: "high-performance" });
    if (!adapter) throw new EngineError("No WebGPU adapter is available on this device.");
    const device = await adapter.requestDevice({
      requiredLimits: {
        maxStorageBufferBindingSize: adapter.limits.maxStorageBufferBindingSize,
        maxBufferSize: adapter.limits.maxBufferSize,
      },
    });
    const context = canvas.getContext("webgpu");
    if (!context) throw new EngineError("Couldn't create a WebGPU canvas context.");
    const format = navigator.gpu.getPreferredCanvasFormat();
    context.configure({ device, format, alphaMode: "premultiplied" });
    const engine = new WebGPUEngine(device, context, format, inputs, adapter.limits.maxStorageBufferBindingSize);
    void device.lost.then((info) => {
      if (!engine.destroyed) onLost(info.message || info.reason || "unknown");
    });
    return engine;
  }

  private constructor(
    private readonly device: GPUDevice,
    private readonly context: GPUCanvasContext,
    format: GPUTextureFormat,
    private readonly inputs: EngineInputs,
    maxBinding: number,
  ) {
    const { width: W, height: H } = inputs;
    const cells = W * H;
    this.maxAgents = Math.min(MAX_AGENTS, Math.floor(maxBinding / AGENT_BYTES));
    this.agentCount = Math.min(150_000, this.maxAgents);

    const storage = GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_DST;
    this.paramsBuf = device.createBuffer({ size: PARAMS_BYTES, usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST });
    this.quadBuf = device.createBuffer({ size: QUAD_BYTES, usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST });
    this.agents = device.createBuffer({ size: this.maxAgents * AGENT_BYTES, usage: storage });
    this.trails = [
      device.createBuffer({ size: cells * 4, usage: storage }),
      device.createBuffer({ size: cells * 4, usage: storage }),
    ];
    this.deposit = device.createBuffer({ size: cells * 4, usage: storage });
    this.food = device.createBuffer({ size: cells * 4, usage: storage });
    const packed = packWater(inputs.water);
    this.water = device.createBuffer({ size: Math.max(4, packed.byteLength), usage: storage });
    device.queue.writeBuffer(this.food, 0, inputs.food);
    device.queue.writeBuffer(this.water, 0, packed);

    const texUsage = GPUTextureUsage.STORAGE_BINDING | GPUTextureUsage.TEXTURE_BINDING;
    const tex = (w: number, h: number) =>
      device.createTexture({ size: [w, h], format: TEX_FORMAT, usage: texUsage });
    this.colorTex = tex(W, H);
    const w1 = Math.ceil(W / 2), h1 = Math.ceil(H / 2);
    const w2 = Math.ceil(w1 / 2), h2 = Math.ceil(h1 / 2);
    this.levels = [
      { a: tex(w1, h1), b: tex(w1, h1), w: w1, h: h1 },
      { a: tex(w2, h2), b: tex(w2, h2), w: w2, h: h2 },
    ];

    const compute = (code: string) =>
      device.createComputePipeline({
        layout: "auto",
        compute: { module: device.createShaderModule({ code }), entryPoint: "main" },
      });
    this.initPipe = compute(initShader);
    this.stepPipe = compute(stepShader);
    this.diffusePipe = compute(diffuseShader);
    this.colorizePipe = compute(colorizeShader);
    this.downPipe = compute(downsampleShader);
    this.blurHPipe = compute(blurShader(true));
    this.blurVPipe = compute(blurShader(false));

    const renderModule = device.createShaderModule({ code: renderShader });
    this.renderPipe = device.createRenderPipeline({
      layout: "auto",
      vertex: { module: renderModule, entryPoint: "vs" },
      fragment: { module: renderModule, entryPoint: "fs", targets: [{ format }] },
      primitive: { topology: "triangle-strip" },
    });

    const bg = (pipe: GPUComputePipeline | GPURenderPipeline, resources: GPUBindingResource[]) =>
      device.createBindGroup({
        layout: pipe.getBindGroupLayout(0),
        entries: resources.map((resource, binding) => ({ binding, resource })),
      });
    const buf = (buffer: GPUBuffer) => ({ buffer });

    this.initBG = bg(this.initPipe, [buf(this.paramsBuf), buf(this.agents), buf(this.water)]);
    this.stepBG = [0, 1].map((k) =>
      bg(this.stepPipe, [buf(this.paramsBuf), buf(this.agents), buf(this.trails[k]!), buf(this.deposit), buf(this.water)]),
    ) as [GPUBindGroup, GPUBindGroup];
    this.diffuseBG = [0, 1].map((k) =>
      bg(this.diffusePipe, [
        buf(this.paramsBuf),
        buf(this.trails[k]!),
        buf(this.trails[1 - k]!),
        buf(this.deposit),
        buf(this.food),
        buf(this.water),
      ]),
    ) as [GPUBindGroup, GPUBindGroup];
    this.colorizeBG = [0, 1].map((k) =>
      bg(this.colorizePipe, [buf(this.paramsBuf), buf(this.trails[k]!), this.colorTex.createView()]),
    ) as [GPUBindGroup, GPUBindGroup];

    const [l1, l2] = this.levels;
    const pass = (pipe: GPUComputePipeline, src: GPUTexture, dst: GPUTexture, w: number, h: number) => ({
      pipe,
      bg: bg(pipe, [src.createView(), dst.createView()]),
      w,
      h,
    });
    this.bloomBGs = [
      pass(this.downPipe, this.colorTex, l1.a, l1.w, l1.h),
      pass(this.blurHPipe, l1.a, l1.b, l1.w, l1.h),
      pass(this.blurVPipe, l1.b, l1.a, l1.w, l1.h),
      pass(this.downPipe, l1.a, l2.a, l2.w, l2.h),
      pass(this.blurHPipe, l2.a, l2.b, l2.w, l2.h),
      pass(this.blurVPipe, l2.b, l2.a, l2.w, l2.h),
    ];

    const sampler = device.createSampler({ magFilter: "linear", minFilter: "linear", addressModeU: "clamp-to-edge", addressModeV: "clamp-to-edge" });
    this.renderBG = bg(this.renderPipe, [
      buf(this.quadBuf),
      sampler,
      this.colorTex.createView(),
      l1.a.createView(),
      l2.a.createView(),
    ]);
  }

  setParams(params: SimParams): void {
    this.params = params;
  }

  setAgentCount(count: number): void {
    this.agentCount = Math.max(1, Math.min(this.maxAgents, Math.round(count)));
  }

  private writeParams(time: number): void {
    const p = this.params;
    if (!p) return;
    const data = new ArrayBuffer(PARAMS_BYTES);
    const u = new Uint32Array(data);
    const f = new Float32Array(data);
    u[0] = this.inputs.width;
    u[1] = this.inputs.height;
    u[2] = this.agentCount;
    u[3] = (this.frameNo * 2654435761) >>> 0;
    f[4] = (p.sensorAngleDeg * Math.PI) / 180;
    f[5] = (p.rotationAngleDeg * Math.PI) / 180;
    f[6] = p.sensorOffset;
    f[7] = p.stepSize;
    f[8] = p.deposit;
    f[9] = p.decay;
    f[10] = p.diffusion;
    f[11] = p.foodStrength;
    f[12] = p.exposure;
    f[13] = p.bloom;
    f[14] = time;
    this.device.queue.writeBuffer(this.paramsBuf, 0, data);
  }

  reset(): void {
    this.frameNo += 7919;
    this.writeParams(0);
    const enc = this.device.createCommandEncoder();
    enc.clearBuffer(this.trails[0]);
    enc.clearBuffer(this.trails[1]);
    enc.clearBuffer(this.deposit);
    const pass = enc.beginComputePass();
    pass.setPipeline(this.initPipe);
    pass.setBindGroup(0, this.initBG);
    pass.dispatchWorkgroups(Math.ceil(this.maxAgents / 256));
    pass.end();
    this.device.queue.submit([enc.finish()]);
    this.cur = 0;
  }

  frame(quad: ScreenQuad | null, canvasWidth: number, canvasHeight: number, time: number, simulate: boolean): void {
    const p = this.params;
    if (!p || this.destroyed) return;
    const { width: W, height: H } = this.inputs;
    const steps = simulate ? Math.max(1, Math.round(p.stepsPerFrame)) : 0;
    for (let s = 0; s < steps; s++) {
      this.frameNo++;
      this.writeParams(time);
      const stepEnc = this.device.createCommandEncoder();
      const pass = stepEnc.beginComputePass();
      pass.setPipeline(this.stepPipe);
      pass.setBindGroup(0, this.stepBG[this.cur]);
      pass.dispatchWorkgroups(Math.ceil(this.agentCount / 256));
      pass.setPipeline(this.diffusePipe);
      pass.setBindGroup(0, this.diffuseBG[this.cur]);
      pass.dispatchWorkgroups(Math.ceil(W / 16), Math.ceil(H / 16));
      pass.end();
      this.device.queue.submit([stepEnc.finish()]);
      this.cur = 1 - this.cur;
    }

    if (steps === 0) this.writeParams(time);
    const enc = this.device.createCommandEncoder();
    const post = enc.beginComputePass();
    post.setPipeline(this.colorizePipe);
    post.setBindGroup(0, this.colorizeBG[this.cur]);
    post.dispatchWorkgroups(Math.ceil(W / 16), Math.ceil(H / 16));
    for (const b of this.bloomBGs) {
      post.setPipeline(b.pipe);
      post.setBindGroup(0, b.bg);
      post.dispatchWorkgroups(Math.ceil(b.w / 16), Math.ceil(b.h / 16));
    }
    post.end();

    const view = this.context.getCurrentTexture().createView();
    const rpass = enc.beginRenderPass({
      colorAttachments: [{ view, loadOp: "clear", storeOp: "store", clearValue: { r: 0, g: 0, b: 0, a: 0 } }],
    });
    if (quad) {
      const q = new Float32Array(QUAD_BYTES / 4);
      q.set(quadToClip(quad, canvasWidth, canvasHeight).subarray(0, 6));
      q[6] = p.bloom;
      q[7] = time;
      this.device.queue.writeBuffer(this.quadBuf, 0, q);
      rpass.setPipeline(this.renderPipe);
      rpass.setBindGroup(0, this.renderBG);
      rpass.draw(4);
    }
    rpass.end();

    const submitted = performance.now();
    this.device.queue.submit([enc.finish()]);
    if (!this.pendingTiming) {
      this.pendingTiming = true;
      void this.device.queue.onSubmittedWorkDone().then(() => {
        this.gpuMs = performance.now() - submitted;
        this.pendingTiming = false;
      });
    }
  }

  stats(): EngineStats {
    return { backend: this.backend, agents: this.agentCount, maxAgents: this.maxAgents, gpuMs: this.gpuMs };
  }

  destroy(): void {
    this.destroyed = true;
    this.device.destroy();
  }
}
