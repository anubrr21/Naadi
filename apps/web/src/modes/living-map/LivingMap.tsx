"use client";

import {
  addProtocol,
  Map as MapLibreMap,
  NavigationControl,
  Popup,
  setWorkerUrl,
  type MapLayerMouseEvent,
} from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { Protocol } from "pmtiles";
import { useCallback, useEffect, useRef, useState } from "react";
import { naadiStyle } from "@/map/style";
import { createEngine } from "@/sim/createEngine";
import { loadDomain, type DomainData, type PlaceProperties } from "@/sim/domain";
import { AgentAutoScaler, type Engine, type EngineState, type EngineStats, type ScreenQuad } from "@/sim/engine";
import { foodField } from "@/sim/fields";
import { JONES_DEFAULTS, type SimParams } from "@/sim/params";
import { ControlsPanel } from "@/ui/controls/ControlsPanel";
import { ProvenanceDialog } from "@/ui/provenance/ProvenanceDialog";
import styles from "./LivingMap.module.css";

const ATTRIBUTION =
  '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a> contributors (ODbL) · <a href="https://protomaps.com" target="_blank" rel="noreferrer">Protomaps</a> · GHS-POP 2025 © European Union';
const BIG_PLACE = 60_000;
const MAX_RESTARTS = 3;

let protocolAdded = false;

type LoadState =
  | { phase: "loading" }
  | { phase: "error"; message: string }
  | { phase: "ready"; data: DomainData };

function groundCellM(d: DomainData): number {
  const lat = ((d.info.south + d.info.northSnapped) / 2) * (Math.PI / 180);
  return d.info.cellSizeM * Math.cos(lat);
}

function placePopup(p: PlaceProperties): HTMLElement {
  const root = document.createElement("div");
  root.className = styles.popup ?? "";
  const title = document.createElement("strong");
  title.textContent = p.name;
  const pop = document.createElement("div");
  pop.className = styles.popupFigure ?? "";
  pop.textContent = `${p.population.toLocaleString("en-IN")} people`;
  const meta = document.createElement("div");
  meta.className = styles.popupMeta ?? "";
  meta.textContent = `OSM ${p.place_type} · nearest-place area ${p.voronoi_area_km2.toFixed(1)} km²`;
  const src = document.createElement("div");
  src.className = styles.popupSource ?? "";
  src.textContent = p.touches_domain_edge
    ? "GHS-POP 2025. Partial: this area is cut by the edge of the map."
    : "GHS-POP 2025 within this place's Voronoi area.";
  root.append(title, pop, meta, src);
  return root;
}

export function LivingMap({ domain }: { domain: string }) {
  const mapEl = useRef<HTMLDivElement>(null);
  const overlayEl = useRef<HTMLDivElement>(null);
  const engineRef = useRef<Engine | null>(null);
  const paramsRef = useRef<SimParams>(JONES_DEFAULTS);
  const runningRef = useRef(true);
  const autoRef = useRef(true);
  const showOrganismRef = useRef(true);

  const [load, setLoad] = useState<LoadState>({ phase: "loading" });
  const [engineState, setEngineState] = useState<EngineState>({ phase: "starting" });
  const [params, setParams] = useState<SimParams>(JONES_DEFAULTS);
  const [running, setRunning] = useState(true);
  const [auto, setAuto] = useState(true);
  const [showOrganism, setShowOrganism] = useState(true);
  const [showPlaces, setShowPlaces] = useState(true);
  const [stats, setStats] = useState<(EngineStats & { fps: number }) | null>(null);
  const [provenanceKey, setProvenanceKey] = useState<string | null>(null);
  const [mapRef, setMapRef] = useState<MapLibreMap | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce) {
      runningRef.current = false;
      queueMicrotask(() => setRunning(false));
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadDomain(domain, controller.signal)
      .then((data) => setLoad({ phase: "ready", data }))
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setLoad({ phase: "error", message: err instanceof Error ? err.message : "Loading failed." });
      });
    return () => controller.abort();
  }, [domain, attempt]);

  useEffect(() => {
    if (load.phase !== "ready" || !mapEl.current || !overlayEl.current) return;
    const { info, places, basemapUrl, population, water } = load.data;
    const overlay = overlayEl.current;

    if (!protocolAdded) {
      setWorkerUrl(new URL("/vendor/maplibre-gl-worker.mjs", window.location.origin).href);
      addProtocol("pmtiles", new Protocol().tile);
      protocolAdded = true;
    }

    const map = new MapLibreMap({
      container: mapEl.current,
      style: naadiStyle(basemapUrl, ATTRIBUTION),
      center: [(info.west + info.east) / 2, (info.south + info.northSnapped) / 2],
      zoom: 10,
      minZoom: 9,
      maxZoom: 16,
      maxBounds: [
        [info.west - 0.3, info.south - 0.3],
        [info.east + 0.3, info.northSnapped + 0.3],
      ],
      dragRotate: false,
      pitchWithRotate: false,
      touchPitch: false,
      maxPitch: 0,
      renderWorldCopies: false,
      attributionControl: { compact: false },
    });
    map.touchZoomRotate.disableRotation();
    map.keyboard.disableRotation();
    map.addControl(new NavigationControl({ showCompass: false }), "bottom-right");
    queueMicrotask(() => setMapRef(map));

    const popup = new Popup({ closeButton: false, closeOnClick: false, offset: 10 });
    map.on("load", () => {
      map.addSource("places", { type: "geojson", data: places });
      map.addLayer({
        id: "places-halo",
        type: "circle",
        source: "places",
        filter: [">=", ["get", "population"], BIG_PLACE],
        paint: {
          "circle-color": "rgba(0,0,0,0)",
          "circle-stroke-color": "#ffc857",
          "circle-stroke-width": 1,
          "circle-stroke-opacity": 0.4,
          "circle-radius": ["interpolate", ["linear"], ["sqrt", ["get", "population"]], 240, 7, 450, 12],
        },
      });
      map.addLayer({
        id: "places",
        type: "circle",
        source: "places",
        paint: {
          "circle-color": "#ffc857",
          "circle-opacity": [
            "interpolate",
            ["linear"],
            ["zoom"],
            9,
            ["case", [">=", ["get", "population"], BIG_PLACE], 0.9, 0],
            11,
            ["case", [">=", ["get", "population"], 15_000], 0.85, 0.25],
            13,
            0.85,
          ],
          "circle-radius": ["interpolate", ["linear"], ["sqrt", ["get", "population"]], 0, 1.2, 200, 2.2, 450, 4],
          "circle-blur": 0.2,
        },
      });
    });
    const onEnter = (e: MapLayerMouseEvent) => {
      const f = e.features?.[0];
      if (!f || f.geometry.type !== "Point") return;
      map.getCanvas().style.cursor = "pointer";
      popup
        .setLngLat(f.geometry.coordinates as [number, number])
        .setDOMContent(placePopup(f.properties as unknown as PlaceProperties))
        .addTo(map);
    };
    const onLeave = () => {
      map.getCanvas().style.cursor = "";
      popup.remove();
    };
    map.on("mousemove", "places", onEnter);
    map.on("mouseleave", "places", onLeave);

    let raf = 0;
    let disposed = false;
    let canvas: HTMLCanvasElement | null = null;
    let restarts = 0;
    const scaler = new AgentAutoScaler(20_000, 2_000_000);
    const inputs = { width: info.width, height: info.height, food: foodField(population, water), water };
    const prefer = new URLSearchParams(window.location.search).get("renderer") === "webgl2" ? "webgl2" : null;

    const resize = () => {
      if (!canvas) return;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.max(1, Math.round(overlay.clientWidth * dpr));
      canvas.height = Math.max(1, Math.round(overlay.clientHeight * dpr));
    };
    const ro = new ResizeObserver(resize);
    ro.observe(overlay);

    const quad = (): ScreenQuad | null => {
      if (!canvas || !showOrganismRef.current) return null;
      const sx = canvas.width / overlay.clientWidth;
      const sy = canvas.height / overlay.clientHeight;
      const pt = (lng: number, lat: number): [number, number] => {
        const p = map.project([lng, lat]);
        return [p.x * sx, p.y * sy];
      };
      return { nw: pt(info.west, info.northSnapped), ne: pt(info.east, info.northSnapped), sw: pt(info.west, info.south) };
    };

    let last = performance.now();
    let fpsAcc = 0;
    let fpsFrames = 0;
    let lastStats = last;
    let pulse = 0;
    const loop = (now: number) => {
      if (disposed) return;
      const engine = engineRef.current;
      const dt = now - last;
      last = now;
      fpsAcc += dt;
      fpsFrames++;
      if (engine && canvas) {
        engine.setParams(paramsRef.current);
        engine.frame(quad(), canvas.width, canvas.height, now / 1000, runningRef.current);
        if (runningRef.current && autoRef.current && !document.hidden) {
          engine.setAgentCount(scaler.next(engine.stats().agents, dt, now));
        }
        if (now - lastStats > 500) {
          setStats({ ...engine.stats(), fps: Math.round((fpsFrames * 1000) / fpsAcc) });
          fpsAcc = 0;
          fpsFrames = 0;
          lastStats = now;
        }
      }
      pulse += dt;
      if (map.getLayer("places-halo") && pulse > 66) {
        const t = (now % 2400) / 2400;
        map.setPaintProperty("places-halo", "circle-stroke-opacity", 0.45 * (1 - t));
        map.setPaintProperty("places-halo", "circle-stroke-width", 0.5 + 4 * t);
        pulse = 0;
      }
      raf = requestAnimationFrame(loop);
    };

    const start = async () => {
      setEngineState({ phase: "starting" });
      try {
        const created = await createEngine(overlay, inputs, prefer, (reason) => {
          if (disposed) return;
          engineRef.current = null;
          canvas?.remove();
          canvas = null;
          if (restarts++ < MAX_RESTARTS) {
            void start();
          } else {
            setEngineState({ phase: "failed", message: `The graphics device stopped (${reason}) and couldn't be restarted.` });
          }
        });
        if (disposed) {
          created.engine.destroy();
          created.canvas.remove();
          return;
        }
        canvas = created.canvas;
        resize();
        created.engine.setParams(paramsRef.current);
        created.engine.reset();
        engineRef.current = created.engine;
        setEngineState({ phase: "running", backend: created.engine.backend, fallbackReason: created.fallbackReason });
      } catch (err) {
        setEngineState({ phase: "failed", message: err instanceof Error ? err.message : "The simulation couldn't start." });
      }
    };
    void start();
    raf = requestAnimationFrame(loop);

    return () => {
      disposed = true;
      cancelAnimationFrame(raf);
      ro.disconnect();
      engineRef.current?.destroy();
      engineRef.current = null;
      canvas?.remove();
      popup.remove();
      map.remove();
      setMapRef(null);
    };
  }, [load]);

  useEffect(() => {
    paramsRef.current = params;
  }, [params]);
  useEffect(() => {
    runningRef.current = running;
  }, [running]);
  useEffect(() => {
    autoRef.current = auto;
  }, [auto]);
  useEffect(() => {
    showOrganismRef.current = showOrganism;
  }, [showOrganism]);
  useEffect(() => {
    if (!mapRef?.getLayer("places")) return;
    const v = showPlaces ? "visible" : "none";
    mapRef.setLayoutProperty("places", "visibility", v);
    mapRef.setLayoutProperty("places-halo", "visibility", v);
  }, [showPlaces, mapRef]);

  const reset = useCallback(() => engineRef.current?.reset(), []);
  const setAgents = useCallback((n: number) => {
    autoRef.current = false;
    setAuto(false);
    engineRef.current?.setAgentCount(n);
  }, []);

  const data = load.phase === "ready" ? load.data : null;

  return (
    <div className={styles.root}>
      <div ref={mapEl} className={styles.map} />
      <div ref={overlayEl} className={styles.overlay} />

      {load.phase === "loading" && (
        <div className={styles.center} role="status">
          <div className={styles.spinner} aria-hidden="true" />
          Loading Hyderabad&apos;s population, water and basemap…
        </div>
      )}
      {load.phase === "error" && (
        <div className={styles.center} role="alert">
          <p className={styles.errorTitle}>{load.message}</p>
          <p className={styles.errorHint}>
            The data for this area hasn&apos;t been built yet, or the API isn&apos;t running.
          </p>
          <button type="button" className={styles.retry} onClick={() => setAttempt((a) => a + 1)}>
            Try again
          </button>
        </div>
      )}

      {data && (
        <ControlsPanel
          domainName="Hyderabad"
          engineState={engineState}
          stats={stats}
          params={params}
          onParams={setParams}
          running={running}
          onRunning={setRunning}
          auto={auto}
          onAuto={setAuto}
          onAgents={setAgents}
          onReset={reset}
          showOrganism={showOrganism}
          onShowOrganism={setShowOrganism}
          showPlaces={showPlaces}
          onShowPlaces={setShowPlaces}
          provenance={data.provenance}
          gridLabel={`${data.info.width} × ${data.info.height} cells, about ${groundCellM(data).toFixed(0)} m each`}
          onProvenance={setProvenanceKey}
        />
      )}
      {data && provenanceKey && data.provenance[provenanceKey] && (
        <ProvenanceDialog entry={data.provenance[provenanceKey]} onClose={() => setProvenanceKey(null)} />
      )}
    </div>
  );
}
