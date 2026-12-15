import Link from "next/link";
import { NaadiMark } from "@/ui/brand/NaadiMark";
import { SystemStatus } from "@/ui/status/SystemStatus";
import styles from "./page.module.css";

const PHASES = [
  "Foundation",
  "Living map",
  "India data",
  "Science engine",
  "Bharat Naadi",
  "City Lab",
  "Baadh",
  "Lifeline",
  "Sandbox",
  "Launch",
] as const;

const CURRENT_PHASE = 1;

export default function Home() {
  return (
    <main className={styles.main}>
      <div className={styles.glow} aria-hidden="true" />

      <section className={styles.hero}>
        <NaadiMark size={176} animated />
        <h1 className={styles.wordmark}>
          NAADI
          <span className={styles.deva} lang="hi">
            नाड़ी
          </span>
        </h1>
        <p className={styles.tagline}>Let a living organism redesign India.</p>
        <p className={styles.lede}>
          A slime mould&apos;s mathematics, run on real data, to grow, test and improve
          India&apos;s transport and lifeline networks.
        </p>
        <Link href="/explore" className={styles.enter}>
          Enter NAADI
          <span aria-hidden="true">→</span>
        </Link>
        <p className={styles.enterHint}>Watch it grow over Hyderabad&apos;s real population</p>
      </section>

      <nav className={styles.roadmap} aria-label="Build phases">
        <ol>
          {PHASES.map((name, i) => (
            <li
              key={name}
              className={
                i < CURRENT_PHASE ? styles.done : i === CURRENT_PHASE ? styles.current : undefined
              }
              aria-current={i === CURRENT_PHASE ? "step" : undefined}
            >
              <span className={styles.phaseNo}>{i}</span>
              {name}
            </li>
          ))}
        </ol>
      </nav>

      <SystemStatus />

      <footer className={styles.footer}>
        No datasets are loaded yet. Every number NAADI shows will come from a named, public
        dataset, with its source one click away.
      </footer>
    </main>
  );
}
