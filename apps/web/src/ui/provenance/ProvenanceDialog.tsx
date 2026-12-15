"use client";

import { useEffect, useRef } from "react";
import type { ProvenanceEntry } from "@/sim/domain";
import styles from "./ProvenanceDialog.module.css";

export function ProvenanceDialog({ entry, onClose }: { entry: ProvenanceEntry; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    dialog.showModal();
    const close = () => onClose();
    dialog.addEventListener("close", close);
    return () => {
      dialog.removeEventListener("close", close);
      if (dialog.open) dialog.close();
    };
  }, [onClose]);

  return (
    <dialog
      ref={ref}
      className={styles.dialog}
      aria-labelledby="prov-title"
      onClick={(e) => {
        if (e.target === ref.current) ref.current?.close();
      }}
    >
      <div className={styles.content}>
        <header className={styles.header}>
          <h2 id="prov-title">{entry.title}</h2>
          <button type="button" className={styles.close} onClick={() => ref.current?.close()} aria-label="Close">
            ×
          </button>
        </header>
        <dl className={styles.fields}>
          <dt>Dataset</dt>
          <dd>{entry.dataset}</dd>
          <dt>Source</dt>
          <dd>
            <a href={entry.source_url} target="_blank" rel="noreferrer">
              {entry.source_url}
            </a>
          </dd>
          <dt>Licence</dt>
          <dd>{entry.license}</dd>
          <dt>Version</dt>
          <dd>{entry.version}</dd>
          <dt>SHA-256</dt>
          <dd className={styles.mono}>{entry.sha256}</dd>
        </dl>
        <h3 className={styles.sub}>How it was processed</h3>
        <ol className={styles.steps}>
          {entry.processing.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
      </div>
    </dialog>
  );
}
