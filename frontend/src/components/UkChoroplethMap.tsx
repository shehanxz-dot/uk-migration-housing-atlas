"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { getMapChoropleth } from "@/lib/api";
import type {
  ChoroplethMetricParam,
  MapChoroplethFeature,
  MapSummaryCouncil,
} from "@/lib/types";
import {
  UK_DEFAULT_BOUNDS,
  UK_LANDMASS_GEOJSON,
  UK_LANDMASS_POLYGONS,
} from "@/lib/ukLandmassGeoJson";
import { cn, formatNumber } from "@/lib/utils";
import { useTheme } from "@/components/ThemeProvider";

type MapMetricKey =
  | "asylum_support_per_1000"
  | "hmo_per_1000"
  | "crime_rate_per_1000_latest_12m";

interface MetricConfig {
  key: MapMetricKey;
  apiParam: ChoroplethMetricParam;
  label: string;
  unit: string;
  stops: [number, string][];
  ramp: string[];
}

const METRIC_CONFIGS: Record<MapMetricKey, MetricConfig> = {
  asylum_support_per_1000: {
    key: "asylum_support_per_1000",
    apiParam: "asylum_per_1000",
    label: "Asylum Support per 1,000",
    unit: "per 1,000 residents",
    stops: [
      [0, "#1e3a5f"],
      [0.8, "#2563eb"],
      [2.0, "#3b82f6"],
      [4.0, "#60a5fa"],
      [7.0, "#93c5fd"],
    ],
    ramp: ["#dbeafe", "#93c5fd", "#3b82f6", "#1d4ed8", "#1e3a8a"],
  },
  hmo_per_1000: {
    key: "hmo_per_1000",
    apiParam: "hmo_per_1000",
    label: "Licensed HMOs per 1,000",
    unit: "per 1,000 residents",
    stops: [
      [0, "#134e4a"],
      [0.5, "#0f766e"],
      [1.5, "#14b8a6"],
      [3.0, "#2dd4bf"],
      [6.0, "#5eead4"],
    ],
    ramp: ["#ccfbf1", "#5eead4", "#14b8a6", "#0f766e", "#115e59"],
  },
  crime_rate_per_1000_latest_12m: {
    key: "crime_rate_per_1000_latest_12m",
    apiParam: "crime_per_1000",
    label: "Crime Rate per 1,000",
    unit: "latest 12m per 1,000",
    stops: [
      [0, "#451a03"],
      [60, "#92400e"],
      [90, "#d97706"],
      [120, "#f59e0b"],
      [160, "#fcd34d"],
    ],
    ramp: ["#fef3c7", "#fcd34d", "#f59e0b", "#b45309", "#78350f"],
  },
};

const LIGHT_STOPS: Record<MapMetricKey, [number, string][]> = {
  asylum_support_per_1000: [
    [0, "#dbeafe"],
    [0.8, "#93c5fd"],
    [2.0, "#3b82f6"],
    [4.0, "#1d4ed8"],
    [7.0, "#1e3a8a"],
  ],
  hmo_per_1000: [
    [0, "#ccfbf1"],
    [0.5, "#5eead4"],
    [1.5, "#14b8a6"],
    [3.0, "#0f766e"],
    [6.0, "#115e59"],
  ],
  crime_rate_per_1000_latest_12m: [
    [0, "#fef3c7"],
    [60, "#fcd34d"],
    [90, "#f59e0b"],
    [120, "#b45309"],
    [160, "#78350f"],
  ],
};

function getThemeStops(
  activeMetric: MapMetricKey,
  isDark: boolean
): [number, string][] {
  return isDark
    ? METRIC_CONFIGS[activeMetric].stops
    : LIGHT_STOPS[activeMetric];
}

function interpolateColor(value: number, stops: [number, string][]): string {
  if (value <= stops[0][0]) return stops[0][1];
  for (let i = 1; i < stops.length; i++) {
    if (value <= stops[i][0]) {
      return stops[i][1];
    }
  }
  return stops[stops.length - 1][1];
}

function shortCouncilLabel(name: string): string {
  return name
    .replace(/, City of$/i, "")
    .replace(/ upon Tyne$/i, "")
    .replace(/ City$/i, "")
    .replace(/City of /i, "");
}

function parseGeometry(
  raw: string | Record<string, unknown> | null
): GeoJSON.Geometry | null {
  if (!raw) return null;
  try {
    const parsed = typeof raw === "string" ? JSON.parse(raw) : raw;
    if (parsed && typeof parsed === "object") {
      if (
        "type" in parsed &&
        parsed.type === "Feature" &&
        "geometry" in parsed
      ) {
        return (parsed as { geometry: GeoJSON.Geometry }).geometry;
      }
      if ("type" in parsed && "coordinates" in parsed) {
        return parsed as unknown as GeoJSON.Geometry;
      }
    }
  } catch {
    return null;
  }
  return null;
}

function buildFallbackCirclePolygon(
  lon: number,
  lat: number,
  radiusDeg = 0.1
): GeoJSON.Polygon {
  const coords: [number, number][] = [];
  for (let i = 0; i <= 14; i++) {
    const angle = (i / 14) * Math.PI * 2;
    coords.push([
      lon + Math.cos(angle) * radiusDeg * 1.4,
      lat + Math.sin(angle) * radiusDeg,
    ]);
  }
  return { type: "Polygon", coordinates: [coords] };
}

function isWebGLSupported(): boolean {
  if (typeof document === "undefined") return false;
  try {
    const canvas = document.createElement("canvas");
    const gl =
      canvas.getContext("webgl2") ||
      canvas.getContext("webgl") ||
      canvas.getContext("experimental-webgl");
    return Boolean(gl);
  } catch {
    return false;
  }
}

function buildColorExpression(
  activeMetric: MapMetricKey,
  isDark: boolean
): maplibregl.ExpressionSpecification {
  const stops = getThemeStops(activeMetric, isDark);
  const expr: unknown[] = [
    "interpolate",
    ["linear"],
    ["coalesce", ["get", activeMetric], 0],
  ];
  for (const [stop, color] of stops) {
    expr.push(stop, color);
  }
  return expr as maplibregl.ExpressionSpecification;
}

function buildPopupHtml(
  council: {
    lad_name: string;
    region: string;
    lad_code: string;
    population: number;
    metricValue: number;
  },
  activeCfg: MetricConfig,
  isDark: boolean
): string {
  const titleColor = isDark ? "#f8fafc" : "#0f172a";
  const mutedColor = isDark ? "#94a3b8" : "#64748b";
  const borderColor = isDark ? "#334155" : "#e2e8f0";
  const labelColor = isDark ? "#cbd5e1" : "#475569";
  const linkColor = isDark ? "#60a5fa" : "#1d4ed8";

  return `
    <div style="min-width: 195px;">
      <div style="font-weight: 700; font-size: 13px; color: ${titleColor};">${council.lad_name}</div>
      <div style="font-size: 11px; color: ${mutedColor}; margin-bottom: 6px;">${council.region} · ${council.lad_code}</div>
      <div style="display:flex; justify-content:space-between; gap:12px; font-size:12px; padding-top:4px; border-top:1px solid ${borderColor};">
        <span style="color:${labelColor};">${activeCfg.label}</span>
        <strong style="font-variant-numeric: tabular-nums; color:${titleColor};">${council.metricValue.toFixed(2)}</strong>
      </div>
      <div style="display:flex; justify-content:space-between; gap:12px; font-size:11px; margin-top:3px; color:${mutedColor};">
        <span>Population</span>
        <span style="font-variant-numeric: tabular-nums;">${formatNumber(council.population)}</span>
      </div>
      <div style="font-size:10px; color:${linkColor}; margin-top:6px; font-weight:600;">Click to open council dossier &rarr;</div>
    </div>
  `;
}

/** Select up to 10 regionally spaced callout councils so 350+ map stays crisp */
function pickRegionalCallouts(
  features: MapChoroplethFeature[],
  metric: MapMetricKey
): MapChoroplethFeature[] {
  if (features.length <= 10) return features;

  const byRegion = new Map<string, MapChoroplethFeature>();
  const sorted = [...features].sort((a, b) => {
    const av = Number(a.properties[metric] ?? 0);
    const bv = Number(b.properties[metric] ?? 0);
    if (bv !== av) return bv - av;
    return b.properties.population - a.properties.population;
  });

  // First pick the top council in each distinct region/nation (up to 10)
  for (const f of sorted) {
    const regionKey = f.properties.region || f.properties.nation;
    if (!byRegion.has(regionKey)) {
      byRegion.set(regionKey, f);
    }
    if (byRegion.size >= 10) break;
  }

  const chosen = Array.from(byRegion.values());
  if (chosen.length < 10) {
    const used = new Set(chosen.map((f) => f.properties.lad_code));
    for (const f of sorted) {
      if (!used.has(f.properties.lad_code)) {
        chosen.push(f);
        used.add(f.properties.lad_code);
      }
      if (chosen.length >= 10) break;
    }
  }
  return chosen.slice(0, 10);
}

const SVG_W = 540;
const SVG_H = 440;
const LON_MIN = -8.6;
const LON_MAX = 2.4;
const LAT_MIN = 49.7;
const LAT_MAX = 58.9;

function projectToSvg(lon: number, lat: number): [number, number] {
  const x = ((lon - LON_MIN) / (LON_MAX - LON_MIN)) * (SVG_W - 140) + 70;
  const y = ((LAT_MAX - lat) / (LAT_MAX - LAT_MIN)) * (SVG_H - 36) + 18;
  return [x, y];
}

interface UkChoroplethMapProps {
  councils: MapSummaryCouncil[];
}

export function UkChoroplethMap({ councils }: UkChoroplethMapProps) {
  const router = useRouter();
  const { isDark } = useTheme();
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const popupRef = useRef<maplibregl.Popup | null>(null);
  const markersRef = useRef<maplibregl.Marker[]>([]);
  const metricRef = useRef<MapMetricKey>("asylum_support_per_1000");
  const isDarkRef = useRef<boolean>(isDark);

  const [metric, setMetric] = useState<MapMetricKey>("asylum_support_per_1000");
  const [mapFailed, setMapFailed] = useState(false);
  const [choroplethFeatures, setChoroplethFeatures] = useState<
    MapChoroplethFeature[] | null
  >(null);
  const [hoveredSvg, setHoveredSvg] = useState<MapChoroplethFeature | null>(
    null
  );

  metricRef.current = metric;
  isDarkRef.current = isDark;

  // Fetch nationwide 350+ council polygons from /api/v1/map/choropleth
  useEffect(() => {
    const controller = new AbortController();
    const apiMetric = METRIC_CONFIGS[metric].apiParam;
    getMapChoropleth(apiMetric, controller.signal)
      .then((res) => {
        if (res.features && res.features.length > 0) {
          setChoroplethFeatures(res.features);
        }
      })
      .catch((err) => {
        if (!(err instanceof DOMException && err.name === "AbortError")) {
          // Gracefully keep fallback councils prop if choropleth endpoint is unavailable
        }
      });
    return () => controller.abort();
  }, [metric]);

  // Unified feature list (prefer nationwide choropleth endpoint; fallback to overview prop)
  const activeFeatures: MapChoroplethFeature[] = useMemo(() => {
    if (choroplethFeatures && choroplethFeatures.length > 0) {
      return choroplethFeatures;
    }
    return councils.map((c) => {
      const lon = c.centroid_lon ?? -2.0;
      const lat = c.centroid_lat ?? 54.0;
      const geom =
        parseGeometry(c.boundary_geojson) ??
        buildFallbackCirclePolygon(lon, lat);
      return {
        type: "Feature",
        geometry: geom,
        properties: {
          lad_code: c.lad_code,
          lad_name: c.lad_name,
          region: c.region,
          nation: c.nation,
          population: c.population,
          centroid_lat: lat,
          centroid_lon: lon,
          value: Number(c[metric] ?? 0),
          asylum_support_total: c.asylum_support_total,
          asylum_support_per_1000: c.asylum_support_per_1000,
          contingency_hotel_count: c.contingency_hotel_count,
          dispersed_count: c.dispersed_count,
          hmo_count: c.hmo_count,
          hmo_per_1000: c.hmo_per_1000,
          crime_rate_per_1000_latest_12m: c.crime_rate_per_1000_latest_12m,
        },
      };
    });
  }, [choroplethFeatures, councils, metric]);

  const { polygonGeoJson, calloutFeatures, minVal, maxVal } = useMemo(() => {
    const polyFeatures: GeoJSON.Feature[] = [];
    const values: number[] = [];

    for (const f of activeFeatures) {
      const p = f.properties;
      const val = Number(p[metric] ?? p.value ?? 0);
      values.push(val);
      const lon = p.centroid_lon ?? -2.0;
      const lat = p.centroid_lat ?? 54.0;
      const geom = f.geometry ?? buildFallbackCirclePolygon(lon, lat, 0.08);

      polyFeatures.push({
        type: "Feature",
        geometry: geom,
        properties: {
          lad_code: p.lad_code,
          lad_name: p.lad_name,
          region: p.region,
          nation: p.nation,
          population: p.population,
          asylum_support_total: p.asylum_support_total,
          asylum_support_per_1000: p.asylum_support_per_1000,
          hmo_count: p.hmo_count,
          hmo_per_1000: p.hmo_per_1000,
          crime_rate_per_1000_latest_12m: p.crime_rate_per_1000_latest_12m ?? 0,
        },
      });
    }

    return {
      polygonGeoJson: {
        type: "FeatureCollection",
        features: polyFeatures,
      } as GeoJSON.FeatureCollection,
      calloutFeatures: pickRegionalCallouts(activeFeatures, metric),
      minVal: values.length > 0 ? Math.min(...values) : 0,
      maxVal: values.length > 0 ? Math.max(...values) : 1,
    };
  }, [activeFeatures, metric]);

  const calloutPointsGeoJson = useMemo<GeoJSON.FeatureCollection>(() => {
    return {
      type: "FeatureCollection",
      features: calloutFeatures.map((f) => ({
        type: "Feature",
        geometry: {
          type: "Point",
          coordinates: [
            f.properties.centroid_lon ?? -2.0,
            f.properties.centroid_lat ?? 54.0,
          ],
        },
        properties: {
          lad_code: f.properties.lad_code,
          lad_name: f.properties.lad_name,
          region: f.properties.region,
          population: f.properties.population,
          asylum_support_per_1000: f.properties.asylum_support_per_1000,
          hmo_per_1000: f.properties.hmo_per_1000,
          crime_rate_per_1000_latest_12m:
            f.properties.crime_rate_per_1000_latest_12m ?? 0,
        },
      })),
    };
  }, [calloutFeatures]);

  // Initialize MapLibre once
  useEffect(() => {
    const container = containerRef.current;
    if (!container || mapRef.current) return;

    if (!isWebGLSupported()) {
      setMapFailed(true);
      return;
    }

    const dark = isDarkRef.current;
    const initialColorExpr = buildColorExpression(metricRef.current, dark);

    let map: maplibregl.Map;
    try {
      map = new maplibregl.Map({
        container,
        style: {
          version: 8,
          name: "UK Atlas Offline Cartographic Style",
          sources: {
            "uk-landmass": {
              type: "geojson",
              data: UK_LANDMASS_GEOJSON,
            },
            "uk-councils": {
              type: "geojson",
              data: polygonGeoJson,
            },
            "uk-callout-points": {
              type: "geojson",
              data: calloutPointsGeoJson,
            },
          },
          layers: [
            {
              id: "ocean-background",
              type: "background",
              paint: {
                "background-color": dark ? "#090d16" : "#dce8f5",
              },
            },
            {
              id: "uk-land-fill",
              type: "fill",
              source: "uk-landmass",
              paint: {
                "fill-color": dark ? "#1e293b" : "#f8fafc",
                "fill-opacity": 1,
              },
            },
            {
              id: "uk-land-coastline",
              type: "line",
              source: "uk-landmass",
              paint: {
                "line-color": dark ? "#475569" : "#64748b",
                "line-width": 1.25,
              },
            },
            {
              id: "council-fills",
              type: "fill",
              source: "uk-councils",
              paint: {
                "fill-color": initialColorExpr,
                "fill-opacity": 0.88,
              },
            },
            {
              id: "council-borders",
              type: "line",
              source: "uk-councils",
              paint: {
                "line-color": dark ? "#0f172a" : "#334155",
                "line-width": 0.65,
                "line-opacity": 0.75,
              },
            },
            {
              id: "callout-centroids",
              type: "circle",
              source: "uk-callout-points",
              paint: {
                "circle-radius": 5,
                "circle-color": initialColorExpr,
                "circle-stroke-color": dark ? "#f8fafc" : "#0f172a",
                "circle-stroke-width": 1.5,
              },
            },
          ],
        },
        center: [-2.6, 54.3],
        zoom: 4.8,
        minZoom: 4,
        maxZoom: 11,
        attributionControl: false,
        canvasContextAttributes: {
          antialias: true,
          preserveDrawingBuffer: true,
        },
      });
    } catch {
      setMapFailed(true);
      return;
    }

    map.on("error", () => {
      setMapFailed(true);
    });

    map.addControl(
      new maplibregl.NavigationControl({ showCompass: false }),
      "top-right"
    );

    const popup = new maplibregl.Popup({
      closeButton: false,
      closeOnClick: false,
      offset: 12,
    });
    popupRef.current = popup;
    mapRef.current = map;

    const fitUkBounds = () => {
      try {
        map.resize();
        map.fitBounds(UK_DEFAULT_BOUNDS, {
          padding: { top: 24, bottom: 56, left: 28, right: 44 },
          duration: 0,
        });
        map.triggerRepaint();
      } catch {
        // ignore if container hasn't sized yet
      }
    };

    fitUkBounds();
    map.once("load", fitUkBounds);

    const showPopup = (
      e: maplibregl.MapMouseEvent & {
        features?: maplibregl.MapGeoJSONFeature[];
      }
    ) => {
      const feature = e.features?.[0];
      if (!feature || !feature.properties) return;
      map.getCanvas().style.cursor = "pointer";

      const p = feature.properties as Record<string, string | number>;
      const activeKey = metricRef.current;
      const activeCfg = METRIC_CONFIGS[activeKey];
      const html = buildPopupHtml(
        {
          lad_name: String(p.lad_name ?? ""),
          region: String(p.region ?? ""),
          lad_code: String(p.lad_code ?? ""),
          population: Number(p.population ?? 0),
          metricValue: Number(p[activeKey] ?? 0),
        },
        activeCfg,
        isDarkRef.current
      );

      popup.setLngLat(e.lngLat).setHTML(html).addTo(map);
    };

    const hidePopup = () => {
      map.getCanvas().style.cursor = "";
      popup.remove();
    };

    const handleClick = (
      e: maplibregl.MapMouseEvent & {
        features?: maplibregl.MapGeoJSONFeature[];
      }
    ) => {
      const ladCode = e.features?.[0]?.properties?.lad_code;
      if (typeof ladCode === "string" && ladCode.length > 0) {
        router.push(`/council/${encodeURIComponent(ladCode)}`);
      }
    };

    for (const layerId of ["council-fills", "callout-centroids"]) {
      map.on("mousemove", layerId, showPopup);
      map.on("mouseleave", layerId, hidePopup);
      map.on("click", layerId, handleClick);
    }

    const resizeObserver = new ResizeObserver(() => {
      if (mapRef.current) {
        mapRef.current.resize();
      }
    });
    resizeObserver.observe(container);

    return () => {
      resizeObserver.disconnect();
      for (const m of markersRef.current) {
        m.remove();
      }
      markersRef.current = [];
      popup.remove();
      map.remove();
      mapRef.current = null;
      popupRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Sync GeoJSON data, Dark/Light basemap colors, and top-10 regional callout pills
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const updateMapAppearance = () => {
      const polySource = map.getSource("uk-councils") as
        | maplibregl.GeoJSONSource
        | undefined;
      const ptSource = map.getSource("uk-callout-points") as
        | maplibregl.GeoJSONSource
        | undefined;

      if (polySource) polySource.setData(polygonGeoJson);
      if (ptSource) ptSource.setData(calloutPointsGeoJson);

      const expr = buildColorExpression(metric, isDark);
      if (map.getLayer("ocean-background")) {
        map.setPaintProperty(
          "ocean-background",
          "background-color",
          isDark ? "#090d16" : "#dce8f5"
        );
      }
      if (map.getLayer("uk-land-fill")) {
        map.setPaintProperty(
          "uk-land-fill",
          "fill-color",
          isDark ? "#1e293b" : "#f8fafc"
        );
      }
      if (map.getLayer("uk-land-coastline")) {
        map.setPaintProperty(
          "uk-land-coastline",
          "line-color",
          isDark ? "#475569" : "#64748b"
        );
      }
      if (map.getLayer("council-fills")) {
        map.setPaintProperty("council-fills", "fill-color", expr);
      }
      if (map.getLayer("council-borders")) {
        map.setPaintProperty(
          "council-borders",
          "line-color",
          isDark ? "#0f172a" : "#334155"
        );
      }
      if (map.getLayer("callout-centroids")) {
        map.setPaintProperty("callout-centroids", "circle-color", expr);
        map.setPaintProperty(
          "callout-centroids",
          "circle-stroke-color",
          isDark ? "#f8fafc" : "#0f172a"
        );
      }
      map.triggerRepaint();
    };

    if (map.isStyleLoaded()) {
      updateMapAppearance();
    } else {
      map.once("load", updateMapAppearance);
    }

    // Rebuild top-10 regional callout DOM pills (uncluttered, zero MapLibre glyph URL)
    for (const m of markersRef.current) {
      m.remove();
    }
    markersRef.current = [];

    const activeCfg = METRIC_CONFIGS[metric];
    for (const f of calloutFeatures) {
      const p = f.properties;
      const lon = p.centroid_lon ?? -2.0;
      const lat = p.centroid_lat ?? 54.0;
      const val = Number(p[metric] ?? p.value ?? 0);

      const el = document.createElement("button");
      el.type = "button";
      el.dataset.ladCode = p.lad_code;
      el.className = isDark
        ? "atlas-map-label pointer-events-auto rounded border border-slate-600/90 bg-slate-900/90 px-1.5 py-0.5 text-[10px] font-semibold leading-none text-slate-100 shadow-md backdrop-blur transition hover:z-20 hover:border-blue-400 hover:bg-blue-950 hover:text-blue-200"
        : "atlas-map-label pointer-events-auto rounded border border-slate-300/90 bg-white/95 px-1.5 py-0.5 text-[10px] font-semibold leading-none text-slate-900 shadow-sm transition hover:z-20 hover:border-blue-600 hover:bg-blue-50 hover:text-blue-800";
      el.textContent = shortCouncilLabel(p.lad_name);
      el.title = `${p.lad_name}: ${val.toFixed(2)} ${activeCfg.unit}`;

      el.addEventListener("click", (ev) => {
        ev.stopPropagation();
        router.push(`/council/${encodeURIComponent(p.lad_code)}`);
      });

      el.addEventListener("mouseenter", () => {
        const popup = popupRef.current;
        if (!popup) return;
        popup
          .setLngLat([lon, lat])
          .setHTML(
            buildPopupHtml(
              {
                lad_name: p.lad_name,
                region: p.region,
                lad_code: p.lad_code,
                population: p.population,
                metricValue: val,
              },
              activeCfg,
              isDarkRef.current
            )
          )
          .addTo(map);
      });

      el.addEventListener("mouseleave", () => {
        popupRef.current?.remove();
      });

      const marker = new maplibregl.Marker({
        element: el,
        anchor: "center",
        offset: [0, -14],
      })
        .setLngLat([lon, lat])
        .addTo(map);

      markersRef.current.push(marker);
    }
  }, [
    polygonGeoJson,
    calloutPointsGeoJson,
    calloutFeatures,
    metric,
    isDark,
    router,
  ]);

  const activeConfig = METRIC_CONFIGS[metric];
  const activeRamp = isDark
    ? activeConfig.stops.map((s) => s[1])
    : activeConfig.ramp;

  const svgCoastlinePaths = useMemo(() => {
    return UK_LANDMASS_POLYGONS.map(
      (ring) =>
        ring
          .map(([lon, lat], idx) => {
            const [x, y] = projectToSvg(lon, lat);
            return `${idx === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
          })
          .join(" ") + " Z"
    );
  }, []);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div
          className="flex flex-wrap items-center gap-2"
          role="tablist"
          aria-label="Map layer metric"
        >
          {(Object.keys(METRIC_CONFIGS) as MapMetricKey[]).map((key) => {
            const cfg = METRIC_CONFIGS[key];
            const isActive = metric === key;
            return (
              <button
                key={key}
                type="button"
                role="tab"
                aria-selected={isActive}
                onClick={() => setMetric(key)}
                className={cn(
                  "rounded-md border px-3 py-1.5 text-xs font-medium transition",
                  isActive
                    ? "border-slate-900 bg-slate-900 text-white dark:border-blue-500 dark:bg-blue-600 dark:text-white"
                    : "border-slate-200 bg-slate-50 text-slate-700 hover:border-slate-300 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-300 dark:hover:bg-slate-800"
                )}
              >
                {cfg.label}
              </button>
            );
          })}
        </div>
        <span className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">
          {formatNumber(activeFeatures.length)} UK Local Authority Districts
        </span>
      </div>

      {mapFailed ? (
        <div
          data-council-count={activeFeatures.length}
          className={cn(
            "relative overflow-hidden rounded-lg border border-slate-200 dark:border-slate-700",
            isDark ? "bg-[#090d16]" : "bg-[#dce8f5]"
          )}
          aria-label="Interactive UK Local Authority Choropleth Map (SVG)"
        >
          <svg
            viewBox={`0 0 ${SVG_W} ${SVG_H}`}
            className="h-[440px] w-full select-none"
            role="img"
            aria-label="United Kingdom Local Authority Choropleth Map"
          >
            <rect
              width={SVG_W}
              height={SVG_H}
              fill={isDark ? "#090d16" : "#dce8f5"}
            />
            {svgCoastlinePaths.map((d, idx) => (
              <path
                key={idx}
                d={d}
                fill={isDark ? "#1e293b" : "#f8fafc"}
                stroke={isDark ? "#475569" : "#64748b"}
                strokeWidth="1.25"
              />
            ))}
            {activeFeatures.map((f) => {
              const p = f.properties;
              const lon = p.centroid_lon ?? -2.0;
              const lat = p.centroid_lat ?? 54.0;
              const [cx, cy] = projectToSvg(lon, lat);
              const val = Number(p[metric] ?? p.value ?? 0);
              const fill = interpolateColor(val, getThemeStops(metric, isDark));
              return (
                <circle
                  key={p.lad_code}
                  cx={cx}
                  cy={cy}
                  r={activeFeatures.length > 50 ? 3.5 : 7}
                  fill={fill}
                  stroke={isDark ? "#0f172a" : "#ffffff"}
                  strokeWidth="0.75"
                  className="cursor-pointer"
                  onClick={() =>
                    router.push(`/council/${encodeURIComponent(p.lad_code)}`)
                  }
                  onMouseEnter={() => setHoveredSvg(f)}
                  onMouseLeave={() => setHoveredSvg(null)}
                />
              );
            })}
            {calloutFeatures.map((f) => {
              const p = f.properties;
              const [cx, cy] = projectToSvg(
                p.centroid_lon ?? -2.0,
                p.centroid_lat ?? 54.0
              );
              return (
                <text
                  key={`lbl-${p.lad_code}`}
                  x={cx}
                  y={cy - 8}
                  textAnchor="middle"
                  className={cn(
                    "atlas-map-label pointer-events-none text-[9px] font-semibold",
                    isDark ? "fill-slate-100" : "fill-slate-900"
                  )}
                  style={{
                    paintOrder: "stroke",
                    stroke: isDark ? "#0b1120" : "#ffffff",
                    strokeWidth: 3,
                  }}
                >
                  {shortCouncilLabel(p.lad_name)}
                </text>
              );
            })}
          </svg>

          {hoveredSvg && (
            <div className="pointer-events-none absolute right-3 top-3 rounded-lg border border-slate-200 bg-white/95 p-3 text-xs shadow-md backdrop-blur dark:border-slate-700 dark:bg-slate-900/95">
              <div className="font-bold text-slate-900 dark:text-slate-100">
                {hoveredSvg.properties.lad_name}
              </div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400">
                {hoveredSvg.properties.region} · {hoveredSvg.properties.lad_code}
              </div>
              <div className="mt-1.5 flex items-center justify-between gap-4 border-t border-slate-100 pt-1.5 dark:border-slate-800">
                <span className="text-slate-600 dark:text-slate-300">
                  {activeConfig.label}
                </span>
                <strong className="tabular-nums text-slate-900 dark:text-slate-100">
                  {Number(
                    hoveredSvg.properties[metric] ??
                      hoveredSvg.properties.value ??
                      0
                  ).toFixed(2)}
                </strong>
              </div>
            </div>
          )}

          <div className="pointer-events-none absolute bottom-3 left-3 rounded-md border border-slate-200/90 bg-white/95 px-3 py-2 shadow-sm backdrop-blur dark:border-slate-700 dark:bg-slate-900/90">
            <p className="text-[11px] font-semibold text-slate-800 dark:text-slate-100">
              {activeConfig.label}
            </p>
            <div className="mt-1.5 flex items-center gap-1">
              {activeRamp.map((color, idx) => (
                <span
                  key={idx}
                  className="h-2.5 w-7 first:rounded-l last:rounded-r"
                  style={{ backgroundColor: color }}
                />
              ))}
            </div>
            <div className="mt-1 flex justify-between text-[10px] text-slate-500 dark:text-slate-400 tabular-nums">
              <span>{minVal.toFixed(1)}</span>
              <span>{activeConfig.unit}</span>
              <span>{maxVal.toFixed(1)}</span>
            </div>
          </div>
        </div>
      ) : (
        <div
          data-council-count={activeFeatures.length}
          className={cn(
            "relative overflow-hidden rounded-lg border border-slate-200 dark:border-slate-700",
            isDark ? "bg-[#090d16]" : "bg-[#dce8f5]"
          )}
        >
          <div
            ref={containerRef}
            className="h-[440px] w-full"
            aria-label="Interactive UK Local Authority Choropleth Map"
          />
          <div className="pointer-events-none absolute bottom-3 left-3 rounded-md border border-slate-200/90 bg-white/95 px-3 py-2 shadow-sm backdrop-blur dark:border-slate-700 dark:bg-slate-900/90">
            <p className="text-[11px] font-semibold text-slate-800 dark:text-slate-100">
              {activeConfig.label}
            </p>
            <div className="mt-1.5 flex items-center gap-1">
              {activeRamp.map((color, idx) => (
                <span
                  key={idx}
                  className="h-2.5 w-7 first:rounded-l last:rounded-r"
                  style={{ backgroundColor: color }}
                />
              ))}
            </div>
            <div className="mt-1 flex justify-between text-[10px] text-slate-500 dark:text-slate-400 tabular-nums">
              <span>{minVal.toFixed(1)}</span>
              <span>{activeConfig.unit}</span>
              <span>{maxVal.toFixed(1)}</span>
            </div>
          </div>
        </div>
      )}

      <p className="text-[11px] text-slate-500 dark:text-slate-400">
        Hover any UK Local Authority District for per-1,000 rates; click any
        council polygon or regional callout to open its full dossier.
      </p>
    </div>
  );
}
