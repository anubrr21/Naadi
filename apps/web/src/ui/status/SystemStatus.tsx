"use client";

import { useCallback, useEffect, useState } from "react";
import { fetchHealth, type HealthResult } from "@/lib/health";
import styles from "./SystemStatus.module.css";

const LABELS: Record<string, string> = {
  postgis: "PostGIS spatial database",
  redis: "Redis result cache",
};

type State = { phase: "checking" } | { phase: "done"; result: HealthResult; at: Date };

export function SystemStatus() {
  const [state, setState] = useState<State>({ phase: "checking" });

  const check = useCallback(async () => {
    setState({ phase: "checking" });
    const result = await fetchHealth();
    setState({ phase: "done", result, at: new Date() });
  }, []);

  useEffect(() => {
    let cancelled = false;
    const run = async () => {
      const result = await fetchHealth();
      if (!cancelled) setState({ phase: "done", result, at: new Date() });
    };
    void run();
    const id = setInterval(run, 30_000);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, []);

  return (
    <section className={styles.card} aria-labelledby="status-heading" aria-live="polite">
      <header className={styles.header}>
        <h2 id="status-heading" className={styles.title}>
          System status
        </h2>
        <button type="button" className={styles.refresh} onClick={check}>
          Check again
        </button>
      </header>
      <StatusBody state={state} />
    </section>
  );
}

function StatusBody({ state }: { state: State }) {
  if (state.phase === "checking") {
    return (
      <p className={styles.muted}>
        <span className={`${styles.dot} ${styles.dotPending}`} aria-hidden="true" />
        Checking the API…
      </p>
    );
  }

  const { result, at } = state;
  const time = at.toLocaleTimeString();

  if (result.kind === "error") {
    return (
      <div>
        <Row ok={false} label="NAADI API" detail={result.message} />
        <p className={styles.footnote}>Last checked {time}</p>
      </div>
    );
  }

  const { report } = result;
  return (
    <div>
      <Row ok label="NAADI API" detail={`Version ${report.version}`} />
      {Object.entries(report.services).map(([key, s]) => (
        <Row
          key={key}
          ok={s.ok}
          label={LABELS[key] ?? key}
          detail={s.latency_ms === null ? s.detail : `${s.detail} · ${s.latency_ms} ms`}
        />
      ))}
      <p className={styles.footnote}>
        {report.status === "ok"
          ? "All services are up."
          : "Some services are down. Start them with docker compose (see README)."}{" "}
        Last checked {time}
      </p>
    </div>
  );
}

function Row({ ok, label, detail }: { ok: boolean; label: string; detail: string }) {
  return (
    <div className={styles.row}>
      <span
        className={`${styles.dot} ${ok ? styles.dotOk : styles.dotDown}`}
        role="img"
        aria-label={ok ? "Up" : "Down"}
      />
      <span className={styles.label}>{label}</span>
      <span className={styles.detail}>{detail}</span>
    </div>
  );
}
