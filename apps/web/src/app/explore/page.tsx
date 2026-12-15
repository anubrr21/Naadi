import type { Metadata } from "next";
import { LivingMapClient } from "@/modes/living-map/LivingMapClient";

export const metadata: Metadata = {
  title: "Hyderabad · NAADI",
  description: "A Physarum organism growing a network over Hyderabad's real population.",
};

export default function ExplorePage() {
  return <LivingMapClient domain="hyderabad" />;
}
