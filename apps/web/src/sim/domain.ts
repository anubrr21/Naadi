import type { FeatureCollection, Point } from "geojson";
import { fileUrl, getBinary, getJson } from "@/lib/api";

export type DomainInfo = {
  name: string;
  west: number;
  south: number;
  east: number;
  north: number;
  northSnapped: number;
  width: number;
  height: number;
  cellSizeM: number;
};

export type PlaceProperties = {
  name: string;
  place_type: string;
  population: number;
  voronoi_area_km2: number;
  touches_domain_edge: boolean;
  wikidata: string | null;
};

export type PlacesCollection = FeatureCollection<Point, PlaceProperties>;

export type ProvenanceEntry = {
  title: string;
  dataset: string;
  source_url: string;
  license: string;
  version: string;
  sha256: string;
  processing: string[];
  stats?: Record<string, unknown>;
};

export type Provenance = Record<string, ProvenanceEntry>;

export type DomainData = {
  info: DomainInfo;
  population: Float32Array;
  water: Uint8Array;
  places: PlacesCollection;
  provenance: Provenance;
  basemapUrl: string;
};

function num(v: unknown, field: string): number {
  if (typeof v !== "number" || !Number.isFinite(v)) {
    throw new Error(`The domain description has an invalid ${field}.`);
  }
  return v;
}

export function parseDomainInfo(raw: unknown): DomainInfo {
  if (typeof raw !== "object" || raw === null) throw new Error("The domain description is empty.");
  const r = raw as Record<string, unknown>;
  if (typeof r.name !== "string") throw new Error("The domain description has no name.");
  const info: DomainInfo = {
    name: r.name,
    west: num(r.west, "west"),
    south: num(r.south, "south"),
    east: num(r.east, "east"),
    north: num(r.north, "north"),
    northSnapped: num(r.north_snapped, "north_snapped"),
    width: num(r.width, "width"),
    height: num(r.height, "height"),
    cellSizeM: num(r.cell_size_m, "cell_size_m"),
  };
  if (!Number.isInteger(info.width) || !Number.isInteger(info.height) || info.width <= 0 || info.height <= 0) {
    throw new Error("The domain grid size is invalid.");
  }
  return info;
}

export async function loadDomain(name: string, signal?: AbortSignal): Promise<DomainData> {
  const base = `/api/domains/${name}`;
  const [infoRaw, popBuf, waterBuf, places, provenance] = await Promise.all([
    getJson(base, signal),
    getBinary(`${base}/files/population.f32`, signal),
    getBinary(`${base}/files/water.u8`, signal),
    getJson(`${base}/places`, signal),
    getJson(`${base}/provenance`, signal),
  ]);
  const info = parseDomainInfo(infoRaw);
  const cells = info.width * info.height;
  if (popBuf.byteLength !== cells * 4) {
    throw new Error("The population layer doesn't match the domain grid.");
  }
  if (waterBuf.byteLength !== cells) {
    throw new Error("The water layer doesn't match the domain grid.");
  }
  return {
    info,
    population: new Float32Array(popBuf),
    water: new Uint8Array(waterBuf),
    places: places as PlacesCollection,
    provenance: provenance as Provenance,
    basemapUrl: fileUrl(name, "basemap.pmtiles"),
  };
}
