import { EngineError, type Backend, type Engine, type EngineInputs } from "./engine";
import { WebGL2Engine } from "./webgl2/engine";
import { WebGPUEngine } from "./webgpu/engine";

export type CreatedEngine = {
  engine: Engine;
  canvas: HTMLCanvasElement;
  fallbackReason: string | null;
};

function makeCanvas(container: HTMLElement): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.setAttribute("aria-hidden", "true");
  canvas.style.cssText = "position:absolute;inset:0;width:100%;height:100%;pointer-events:none;";
  container.appendChild(canvas);
  return canvas;
}

export async function createEngine(
  container: HTMLElement,
  inputs: EngineInputs,
  prefer: Backend | null,
  onLost: (reason: string) => void,
): Promise<CreatedEngine> {
  let fallbackReason: string | null = null;
  if (prefer !== "webgl2") {
    const canvas = makeCanvas(container);
    try {
      const engine = await WebGPUEngine.create(canvas, inputs, onLost);
      return { engine, canvas, fallbackReason: null };
    } catch (err) {
      canvas.remove();
      fallbackReason = err instanceof Error ? err.message : "WebGPU failed to start.";
    }
  } else {
    fallbackReason = "WebGL2 was requested in the address bar.";
  }
  const canvas = makeCanvas(container);
  try {
    return { engine: new WebGL2Engine(canvas, inputs, onLost), canvas, fallbackReason };
  } catch (err) {
    canvas.remove();
    const reason = err instanceof Error ? err.message : "WebGL2 failed to start.";
    throw new EngineError(`${fallbackReason ?? ""} ${reason}`.trim());
  }
}
