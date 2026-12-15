import { layers, namedFlavor, type Flavor } from "@protomaps/basemaps";
import type { LayerSpecification, StyleSpecification } from "maplibre-gl";

export const GLYPHS_URL = "https://protomaps.github.io/basemaps-assets/fonts/{fontstack}/{range}.pbf";

const HIDDEN_SOURCE_LAYERS = new Set(["boundaries"]);

export function naadiFlavor(): Flavor {
  const base = namedFlavor("black");
  return {
    ...base,
    background: "#070b18",
    earth: "#0a1022",
    water: "#0c1d33",
    park_a: "#0b1626",
    park_b: "#0b1626",
    wood_a: "#0b1626",
    wood_b: "#0b1626",
    scrub_a: "#0a1324",
    scrub_b: "#0a1324",
    buildings: "#10182d",
    highway: "#1f2a44",
    major: "#18223a",
    minor_a: "#131c31",
    minor_b: "#131c31",
    railway: "#2a2340",
    city_label: "#9aa3b8",
    city_label_halo: "#070b18",
    subplace_label: "#6c7690",
    subplace_label_halo: "#070b18",
    roads_label_major: "#56607a",
    roads_label_major_halo: "#070b18",
    roads_label_minor: "#4a536b",
    roads_label_minor_halo: "#070b18",
    pois: undefined,
    landcover: undefined,
  };
}

export function isHiddenLayer(layer: LayerSpecification): boolean {
  return "source-layer" in layer && HIDDEN_SOURCE_LAYERS.has(String(layer["source-layer"]));
}

export function naadiStyle(pmtilesUrl: string, attribution: string): StyleSpecification {
  const all = layers("protomaps", naadiFlavor(), { lang: "en" }) as LayerSpecification[];
  return {
    version: 8,
    glyphs: GLYPHS_URL,
    sources: {
      protomaps: {
        type: "vector",
        url: `pmtiles://${pmtilesUrl}`,
        attribution,
      },
    },
    layers: all.filter((l) => !isHiddenLayer(l)),
  };
}
