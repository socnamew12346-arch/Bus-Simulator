#!/usr/bin/env python3
"""Audit connectivity and mapped length in the compact N1 OSM route file.

This reports graph components formed by treating each OSM way as an edge and
snapping endpoints within a configurable tolerance. It does not infer a single
carriageway, repair gaps, or claim that a disconnected endpoint is a physical
road gap. The compact route file does not preserve oneway/lanes/width tags.
"""
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

EARTH_RADIUS_M = 6_371_008.8


def project(point: list[float], lat_ref: float) -> tuple[float, float]:
    lon, lat = point
    return (
        math.radians(lon) * EARTH_RADIUS_M * math.cos(math.radians(lat_ref)),
        math.radians(lat) * EARTH_RADIUS_M,
    )


def distance(a: list[float], b: list[float], lat_ref: float) -> float:
    ax, ay = project(a, lat_ref)
    bx, by = project(b, lat_ref)
    return math.hypot(bx - ax, by - ay)


def line_length(coords: list[list[float]], lat_ref: float) -> float:
    return sum(distance(a, b, lat_ref) for a, b in zip(coords, coords[1:]))


class UnionFind:
    def __init__(self, count: int) -> None:
        self.parent = list(range(count))
        self.rank = [0] * count

    def find(self, item: int) -> int:
        while self.parent[item] != item:
            self.parent[item] = self.parent[self.parent[item]]
            item = self.parent[item]
        return item

    def union(self, a: int, b: int) -> None:
        a, b = self.find(a), self.find(b)
        if a == b:
            return
        if self.rank[a] < self.rank[b]:
            a, b = b, a
        self.parent[b] = a
        if self.rank[a] == self.rank[b]:
            self.rank[a] += 1


def audit(route: dict[str, Any], tolerance_m: float = 20.0) -> dict[str, Any]:
    segments = [s for s in route.get("segments", []) if len(s.get("coordinates", [])) >= 2]
    latitudes = [p[1] for s in segments for p in (s["coordinates"][0], s["coordinates"][-1])]
    lat_ref = sum(latitudes) / len(latitudes) if latitudes else 23.0
    endpoints = [(i, side, s["coordinates"][0 if side == 0 else -1])
                 for i, s in enumerate(segments) for side in (0, 1)]
    uf = UnionFind(len(endpoints))

    # Each way itself connects its endpoints. The graph then joins endpoints
    # of different ways within the stated tolerance using a spatial grid.
    for i in range(len(segments)):
        uf.union(2 * i, 2 * i + 1)
    grid: dict[tuple[int, int], list[int]] = defaultdict(list)
    cell_size = max(tolerance_m, 1.0)
    for endpoint_index, (_, _, point) in enumerate(endpoints):
        x, y = project(point, lat_ref)
        cell = (math.floor(x / cell_size), math.floor(y / cell_size))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for other_index in grid[(cell[0] + dx, cell[1] + dy)]:
                    if distance(point, endpoints[other_index][2], lat_ref) <= tolerance_m:
                        uf.union(endpoint_index, other_index)
        grid[cell].append(endpoint_index)

    component_ways: dict[int, set[int]] = defaultdict(set)
    for way_index in range(len(segments)):
        component_ways[uf.find(2 * way_index)].add(way_index)

    components = []
    for way_indexes in component_ways.values():
        coords = [p for i in way_indexes for p in segments[i]["coordinates"]]
        components.append({
            "way_count": len(way_indexes),
            "mapped_length_km": round(sum(line_length(segments[i]["coordinates"], lat_ref)
                                           for i in way_indexes) / 1000, 3),
            "bbox_lonlat": [round(min(p[0] for p in coords), 6),
                            round(min(p[1] for p in coords), 6),
                            round(max(p[0] for p in coords), 6),
                            round(max(p[1] for p in coords), 6)],
        })
    components.sort(key=lambda item: item["mapped_length_km"], reverse=True)
    return {
        "source": route.get("source", "unknown"),
        "ref": route.get("ref", "unknown"),
        "input_segment_count": len(segments),
        "endpoint_snap_tolerance_m": tolerance_m,
        "method": "Each OSM way is an edge; way endpoints within tolerance are connected.",
        "mapped_way_length_sum_km": round(sum(line_length(s["coordinates"], lat_ref)
                                                for s in segments) / 1000, 3),
        "connected_component_count": len(components),
        "components": components,
        "limitations": [
            "Mapped way-length sum can include parallel carriageways and is not a single-route distance.",
            "The compact route input omits oneway, lanes, width, and highway tags; carriageways cannot be classified reliably.",
            "A disconnected component is an endpoint-topology finding, not proof of a physical road gap.",
            "This audit does not reorder or bridge geometry; missing links must be checked against full OSM data.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("route", type=Path, help="Compact N1 route JSON")
    parser.add_argument("--output", type=Path, help="Optional JSON report path")
    parser.add_argument("--tolerance-m", type=float, default=20.0)
    args = parser.parse_args()
    report = audit(json.loads(args.route.read_text(encoding="utf-8")), args.tolerance_m)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
