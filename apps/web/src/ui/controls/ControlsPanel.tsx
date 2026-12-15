"use client";

import { useState } from "react";
import type { Provenance } from "@/sim/domain";
import type { EngineState, EngineStats } from "@/sim/engine";
import { JONES_DEFAULTS, LOOK_SPECS, PARAM_SPECS, type ParamSpec, type SimParams } from "@/sim/params";
import { NaadiMark } from "@/ui/brand/NaadiMark";
import styles from "./ControlsPanel.module.css";

type Props = {
  domainName: string;
  engineState: EngineState;
  stats: (EngineStats & { fps: number }) | null;
  params: SimParams;
  onParams: (p: SimParams) => void;
  running: boolean;
  onRunning: (v: boolean) => void;
  auto: boolean;
  onAuto: (v: boolean) => void;
  onAgents: (n: number) => void;
  onReset: () => void;
  showOrganism: boolean;
  onShowOrganism: (v: boolean) => void;
  showPlaces: boolean;
  onShowPlaces: (v: boolean) => void;
  provenance: Provenance;
  gridLabel: string;
  onProvenance: (key: string) => void;
};

const fmt = new Intl.NumberFormat("en-IN");

function Info({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button type="button" className={styles.info} onClick={onClick} aria-label={`Data source for ${label}`}>
      i
    </button>
  );
}

type SliderSpec = Omit<ParamSpec, "key"> & { key: string };

function Slider({ spec, value, onChange }: { spec: SliderSpec; value: number; onChange: (v: number) => void }) {
  const id = `param-${spec.key}`;
  return (
    <div className={styles.slider}>
      <label htmlFor={id} title={spec.hint}>
        <span>{spec.label}</span>
        <output htmlFor={id}>
          {Number.isInteger(spec.step) ? value : value.toFixed(spec.step < 0.1 ? 2 : 1)}
          {spec.unit ?? ""}
        </output>
      </label>
      <input
        id={id}
        type="range"
        min={spec.min}
        max={spec.max}
        step={spec.step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
      />
    </div>
  );
}

export function ControlsPanel(props: Props) {
  const { engineState, stats, params, onParams, provenance } = props;
  const [advanced, setAdvanced] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const popStats = provenance.population?.stats as { grid_total?: number } | undefined;
  const set = (key: keyof SimParams) => (v: number) => onParams({ ...params, [key]: v });

  return (
    <aside className={`${styles.panel} ${collapsed ? styles.collapsed : ""}`} aria-label="Simulation controls">
      <header className={styles.header}>
        <NaadiMark size={34} />
        <div className={styles.titles}>
          <h1 className={styles.title}>
            NAADI <span lang="hi">नाड़ी</span>
          </h1>
          <p className={styles.subtitle}>{props.domainName} · living network</p>
        </div>
        <button
          type="button"
          className={styles.collapse}
          onClick={() => setCollapsed((c) => !c)}
          aria-expanded={!collapsed}
          aria-label={collapsed ? "Show controls" : "Hide controls"}
        >
          {collapsed ? "+" : "–"}
        </button>
      </header>

      {!collapsed && (
        <div className={styles.body}>
          {engineState.phase === "starting" && <p className={styles.note}>Starting the graphics engine…</p>}
          {engineState.phase === "failed" && (
            <p className={styles.error} role="alert">
              {engineState.message}
            </p>
          )}
          {engineState.phase === "running" && engineState.fallbackReason && (
            <p className={styles.warn} role="status">
              Running on WebGL2 with fewer agents. {engineState.fallbackReason}
            </p>
          )}

          <dl className={styles.stats}>
            <div>
              <dt>Agents</dt>
              <dd>{stats ? fmt.format(stats.agents) : "–"}</dd>
            </div>
            <div>
              <dt>Frame rate</dt>
              <dd>{stats ? `${stats.fps} fps` : "–"}</dd>
            </div>
            <div>
              <dt>Engine</dt>
              <dd>{engineState.phase === "running" ? (engineState.backend === "webgpu" ? "WebGPU" : "WebGL2") : "–"}</dd>
            </div>
            <div>
              <dt>
                People fed in <Info label="population" onClick={() => props.onProvenance("population")} />
              </dt>
              <dd>{popStats?.grid_total ? fmt.format(Math.round(popStats.grid_total)) : "No data"}</dd>
            </div>
          </dl>
          <p className={styles.grid}>{props.gridLabel}</p>

          <div className={styles.row}>
            <button type="button" className={styles.primary} onClick={() => props.onRunning(!props.running)}>
              {props.running ? "Pause" : "Play"}
            </button>
            <button type="button" className={styles.secondary} onClick={props.onReset}>
              Restart growth
            </button>
          </div>

          <div className={styles.agents}>
            <label className={styles.toggle}>
              <input type="checkbox" checked={props.auto} onChange={(e) => props.onAuto(e.target.checked)} />
              Adjust agent count to keep it smooth
            </label>
            {!props.auto && stats && (
              <Slider
                spec={{ key: "agents", label: "Agents", min: 20000, max: stats.maxAgents, step: 10000, hint: "Number of active agents." }}
                value={stats.agents}
                onChange={props.onAgents}
              />
            )}
          </div>

          <fieldset className={styles.layers}>
            <legend>Layers</legend>
            <label className={styles.toggle}>
              <input type="checkbox" checked={props.showOrganism} onChange={(e) => props.onShowOrganism(e.target.checked)} />
              Organism trails
              <Info label="population" onClick={() => props.onProvenance("population")} />
            </label>
            <label className={styles.toggle}>
              <input type="checkbox" checked={props.showPlaces} onChange={(e) => props.onShowPlaces(e.target.checked)} />
              Named places
              <Info label="places" onClick={() => props.onProvenance("places")} />
            </label>
            <div className={styles.toggle}>
              <span className={styles.swatch} aria-hidden="true" />
              Water barrier
              <Info label="water" onClick={() => props.onProvenance("water")} />
            </div>
            <div className={styles.toggle}>
              <span className={`${styles.swatch} ${styles.swatchMap}`} aria-hidden="true" />
              Basemap
              <Info label="basemap" onClick={() => props.onProvenance("basemap")} />
            </div>
          </fieldset>

          <button
            type="button"
            className={styles.disclosure}
            aria-expanded={advanced}
            onClick={() => setAdvanced((a) => !a)}
          >
            {advanced ? "Hide" : "Show"} advanced settings
          </button>
          {advanced && (
            <div className={styles.advanced}>
              <p className={styles.note}>Agent rules from Jones (2010). Defaults follow the paper.</p>
              {PARAM_SPECS.map((spec) => (
                <Slider key={spec.key} spec={spec} value={params[spec.key]} onChange={set(spec.key)} />
              ))}
              {LOOK_SPECS.map((spec) => (
                <Slider key={spec.key} spec={spec} value={params[spec.key]} onChange={set(spec.key)} />
              ))}
              <button type="button" className={styles.secondary} onClick={() => onParams(JONES_DEFAULTS)}>
                Back to defaults
              </button>
            </div>
          )}
        </div>
      )}
    </aside>
  );
}
