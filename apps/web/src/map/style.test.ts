import { describe, expect, it } from "vitest";
import { naadiStyle } from "./style";

describe("naadiStyle", () => {
  const style = naadiStyle("http://api/basemap.pmtiles", "© OpenStreetMap");

  it("removes every boundary layer from the basemap", () => {
    const boundaryLayers = style.layers.filter(
      (l) => "source-layer" in l && l["source-layer"] === "boundaries",
    );
    expect(boundaryLayers).toHaveLength(0);
  });

  it("keeps water, roads and labels", () => {
    const sourceLayers = new Set(
      style.layers.flatMap((l) => ("source-layer" in l ? [String(l["source-layer"])] : [])),
    );
    for (const name of ["water", "roads", "places"]) expect(sourceLayers.has(name)).toBe(true);
  });

  it("reads tiles from the self-hosted PMTiles file", () => {
    expect(style.sources.protomaps).toMatchObject({ url: "pmtiles://http://api/basemap.pmtiles" });
  });
});
