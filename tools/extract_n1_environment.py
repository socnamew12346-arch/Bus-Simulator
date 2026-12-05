#!/usr/bin/env python3
"""Extract real OSM features for the Dhaka-Chattogram N1 corridor.

This tool never invents map features: every emitted geometry comes from an OSM
node/way and its source tags. Features with no OSM geometry are omitted and are
reported in the README as missing rather than guessed.
"""
from __future__ import annotations

import argparse
import json
import os
from collections import Counter
from typing import Any

import osmium

# Broad corridor envelope for Dhaka -> Chattogram. The route filter below keeps
# N1-tagged roads, while the envelope captures nearby environment on both sides.
DEFAULT_BBOX = (90.00, 22.00, 92.20, 24.20)  # west, south, east, north

WAY_GROUPS = {
    "roads": {"highway"},
    "waterways": {"waterway"},
    "landuse": {"landuse", "natural"},
    "buildings": {"building"},
    "structures": {"bridge", "tunnel", "man_made", "railway"},
    "places": {"place"},
    "poi": {"amenity", "shop", "tourism", "leisure", "office"},
}
NODE_GROUPS = {"places", "poi", "natural", "water"}


def in_bbox(lon: float, lat: float, bbox: tuple[float, float, float, float]) -> bool:
    return bbox[0] <= lon <= bbox[2] and bbox[1] <= lat <= bbox[3]


def feature(group: str, osm_type: str, osm_id: int, tags: dict[str, str], coords: list[list[float]], geometry: str) -> dict[str, Any]:
    return {
        "type": "Feature",
        "id": f"{osm_type}/{osm_id}",
        "geometry": {"type": geometry, "coordinates": coords},
        "properties": {"source": "OpenStreetMap", "group": group, **tags},
    }


class CorridorHandler(osmium.SimpleHandler):
    def __init__(self, bbox: tuple[float, float, float, float]) -> None:
        super().__init__()
        self.bbox = bbox
        self.groups: dict[str, list[dict[str, Any]]] = {k: [] for k in WAY_GROUPS}
        self.counts: Counter[str] = Counter()
        self.tag_values: Counter[str] = Counter()

    def _group_for_tags(self, tags: osmium.osm.TagList) -> str | None:
        keys = {k for k, _ in tags}
        # A highway way is always retained as a road, including N1 and local
        # side roads within the corridor envelope.
        if "highway" in keys:
            return "roads"
        for group, accepted in WAY_GROUPS.items():
            if keys & accepted:
                return group
        return None

    def way(self, w: osmium.osm.Way) -> None:
        tags = {k: v for k, v in w.tags}
        group = self._group_for_tags(w.tags)
        if group is None:
            return
        coords: list[list[float]] = []
        for n in w.nodes:
            if not n.location.valid():
                continue
            coords.append([round(n.lon, 7), round(n.lat, 7)])
        if len(coords) < 2:
            return
        if not any(in_bbox(p[0], p[1], self.bbox) for p in coords):
            return
        # Keep all roads in the corridor, while preserving ref/name so the
        # runtime can choose N1 and side roads without losing real context.
        geom = "LineString" if group in {"roads", "waterways", "structures"} else "LineString"
        self.groups[group].append(feature(group, "way", w.id, tags, coords, geom))
        self.counts[group] += 1
        if group == "roads" and tags.get("ref"):
            self.tag_values[f"road_ref:{tags['ref']}"] += 1

    def node(self, n: osmium.osm.Node) -> None:
        if not n.location.valid() or not in_bbox(n.location.lon, n.location.lat, self.bbox):
            return
        tags = {k: v for k, v in n.tags}
        keys = set(tags)
        group = "places" if "place" in keys else "poi" if keys & WAY_GROUPS["poi"] else "natural" if keys & {"natural", "water"} else None
        if group is None:
            return
        self.groups[group].append(feature(group, "node", n.id, tags, [[round(n.location.lon, 7), round(n.location.lat, 7)]], "Point"))
        self.counts[group] += 1


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("pbf", help="Input .osm.pbf from Geofabrik")
    ap.add_argument("output", help="Output GeoJSON directory")
    ap.add_argument("--bbox", nargs=4, type=float, default=DEFAULT_BBOX, metavar=("WEST", "SOUTH", "EAST", "NORTH"))
    args = ap.parse_args()
    bbox = tuple(args.bbox)
    os.makedirs(args.output, exist_ok=True)
    handler = CorridorHandler(bbox)
    handler.apply_file(args.pbf, locations=True, idx="flex_mem")
    manifest = {
        "source": "OpenStreetMap",
        "source_file": os.path.abspath(args.pbf),
        "bbox": bbox,
        "feature_counts": dict(handler.counts),
        "road_refs": dict(handler.tag_values),
        "missing_by_design": [
            "Exact tree locations when OSM has no tree node",
            "Building 3D height/material when OSM tags do not provide them",
            "SRTM elevation (separate dataset and processing step)",
            "Unmapped objects absent from the downloaded OSM extract",
        ],
    }
    for group, features in handler.groups.items():
        with open(os.path.join(args.output, f"{group}.geojson"), "w", encoding="utf-8") as f:
            json.dump({"type": "FeatureCollection", "features": features}, f, ensure_ascii=False)
    with open(os.path.join(args.output, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
