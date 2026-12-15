"use client";

import dynamic from "next/dynamic";

const LivingMap = dynamic(() => import("./LivingMap").then((m) => m.LivingMap), {
  ssr: false,
  loading: () => null,
});

export function LivingMapClient({ domain }: { domain: string }) {
  return <LivingMap domain={domain} />;
}
