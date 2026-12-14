import { useId } from "react";
import styles from "./NaadiMark.module.css";

type Props = {
  size?: number;
  animated?: boolean;
  title?: string;
};

export function NaadiMark({ size = 160, animated = false, title = "NAADI logo" }: Props) {
  const gradientId = useId();
  const cls = animated ? `${styles.mark} ${styles.animated}` : styles.mark;

  return (
    <svg
      className={cls}
      width={size}
      height={size}
      viewBox="0 0 200 200"
      role="img"
      aria-label={title}
    >
      <defs>
        <linearGradient id={gradientId} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="var(--naadi-cyan)" />
          <stop offset="0.55" stopColor="var(--naadi-gold)" />
          <stop offset="1" stopColor="var(--naadi-magenta)" />
        </linearGradient>
      </defs>
      <circle cx="100" cy="100" r="92" fill="none" className={styles.halo} />
      <g fill="none" stroke={`url(#${gradientId})`} strokeLinecap="round" className={styles.tubes}>
        <path d="M45 55 C72 72 82 86 100 100" strokeWidth="9" />
        <path d="M157 50 C128 70 116 86 100 100" strokeWidth="5" />
        <path d="M45 55 C84 34 126 32 157 50" strokeWidth="2.5" className={styles.loop} />
        <path d="M100 100 C92 124 74 140 55 158" strokeWidth="6.5" />
        <path d="M100 100 C118 122 132 136 152 150" strokeWidth="4" />
        <path d="M55 158 C88 172 124 170 152 150" strokeWidth="2" className={styles.loop} />
        <path d="M100 100 C104 128 101 150 104 178" strokeWidth="3" />
      </g>
      <g className={styles.nodes}>
        <circle cx="45" cy="55" r="8" fill="var(--naadi-cyan)" />
        <circle cx="157" cy="50" r="6" fill="var(--naadi-cyan)" />
        <circle cx="55" cy="158" r="7" fill="var(--naadi-magenta)" />
        <circle cx="152" cy="150" r="6" fill="var(--naadi-magenta)" />
        <circle cx="104" cy="178" r="4.5" fill="var(--naadi-magenta)" />
      </g>
      <circle cx="100" cy="100" r="19" fill="none" className={styles.pulse} />
      <circle cx="100" cy="100" r="11" fill="var(--naadi-gold)" />
    </svg>
  );
}
