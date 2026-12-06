#!/usr/bin/env python3
"""Reconstruct one Dhaka-to-Chattogram N1 chain from a Bangladesh OSM PBF.

The route relation is the primary source, but its member list is not assumed to
be geographically ordered. Mapped highway ways tagged ref=N1 can repair route-
relation omissions. Oneway-compliant direction is strongly preferred and every
reverse-oneway exception, supplemental way, and short geometric connector is
recorded in the output with the original way tags and coordinates.
"""
from __future__ import annotations

import argparse
import heapq
import json
import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

import osmium

EARTH_M = 6_371_008.8
START_DHAKA = (90.4350, 23.7040)   # Jatrabari/N1 approach anchor, lon/lat
END_CHATTOGRAM = (91.8200, 22.3500)  # N1 in Chattogram city, lon/lat


def haversine(a: list[float] | tuple[float, float], b: list[float] | tuple[float, float]) -> float:
    lon1, lat1 = map(math.radians, a)
    lon2, lat2 = map(math.radians, b)
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_M * math.asin(math.sqrt(h))


def length(coords: list[list[float]]) -> float:
    return sum(haversine(a, b) for a, b in zip(coords, coords[1:]))


def numeric_width(tags: dict[str, str]) -> float | None:
    value = tags.get("width", "").strip().lower().replace(",", ".")
    match = re.search(r"(\d+(?:\.\d+)?)", value)
    if not match:
        return None
    width = float(match.group(1))
    if "ft" in value or "'" in value:
        width *= 0.3048
    return width if 1.5 <= width <= 60 else None


class RelationReader(osmium.SimpleHandler):
    def __init__(self) -> None:
        super().__init__()
        self.candidates: list[dict[str, Any]] = []

    def relation(self, relation: osmium.osm.Relation) -> None:
        tags = {tag.k: tag.v for tag in relation.tags}
        if tags.get("type") == "route" and tags.get("route") == "road" and tags.get("ref", "").strip().upper() == "N1":
            members = [member.ref for member in relation.members if member.type == "w"]
            self.candidates.append({"id": relation.id, "tags": tags, "members": members})


class MemberWays(osmium.SimpleHandler):
    def __init__(self, member_ids: set[int]) -> None:
        super().__init__()
        self.member_ids = member_ids
        self.ways: dict[int, dict[str, Any]] = {}

    def way(self, way: osmium.osm.Way) -> None:
        refs = {part.strip().upper() for part in way.tags.get("ref", "").split(";")}
        is_relation_member = way.id in self.member_ids
        if (not is_relation_member and "N1" not in refs) or not way.tags.get("highway"):
            return
        nodes = [(node.ref, [round(node.lon, 7), round(node.lat, 7)]) for node in way.nodes if node.location.valid()]
        if len(nodes) < 2:
            return
        tags = {tag.k: tag.v for tag in way.tags}
        self.ways[way.id] = {"id": way.id, "relation_member": is_relation_member, "tags": tags, "nodes": nodes}


def oneway_directions(tags: dict[str, str]) -> list[bool]:
    # Candidate paths are geometric; direction legality is preferred below,
    # but a large penalty allows the extractor to expose source-data conflicts.
    return [True, False]


def direction_penalty(tags: dict[str, str], forward: bool) -> float:
    value = tags.get("oneway", "").strip().lower()
    if value in {"yes", "1", "true"} and not forward:
        return 5000.0
    if value == "-1" and forward:
        return 5000.0
    return 0.0


def local_xy(point: list[float], lat_ref: float) -> tuple[float, float]:
    return (point[0] * 111_320.0 * math.cos(math.radians(lat_ref)), point[1] * 111_320.0)


def reconstruct(relation: dict[str, Any], ways: dict[int, dict[str, Any]], start: tuple[float, float], end: tuple[float, float]) -> dict[str, Any]:
    adjacency: dict[int, list[tuple[int, float, int, bool, dict[str, Any] | None]]] = defaultdict(list)
    node_coords: dict[int, list[float]] = {}
    directed_arcs: list[dict[str, Any]] = []
    for way_id, way in ways.items():
        nodes = way["nodes"]
        first_id, last_id = nodes[0][0], nodes[-1][0]
        coords = [node[1] for node in nodes]
        edge_length = length(coords)
        node_coords[first_id], node_coords[last_id] = coords[0], coords[-1]
        for forward in oneway_directions(way["tags"]):
            oriented = nodes if forward else list(reversed(nodes))
            from_node, to_node = oriented[0][0], oriented[-1][0]
            oriented_coords = [item[1] for item in oriented]
            arc = {"from": from_node, "to": to_node, "way_id": way_id, "forward": forward,
                   "coords": oriented_coords, "tags": way["tags"], "length": edge_length}
            directed_arcs.append(arc)
            adjacency[from_node].append((to_node, edge_length + direction_penalty(way["tags"], forward), way_id, forward, None))

    # The OSM relation's member list is unordered in this dataset and some
    # adjacent route ways have separate endpoints a few metres apart. Join only
    # short, same-layer endpoints with a forward tangent match and record every
    # explicit connector in the output for later review.
    lat_ref = sum(point[1] for point in node_coords.values()) / max(1, len(node_coords))
    cell_size = 275.0
    outgoing_grid: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    for arc in directed_arcs:
        x, y = local_xy(arc["coords"][0], lat_ref)
        outgoing_grid[(math.floor(x / cell_size), math.floor(y / cell_size))].append(arc)
    for incoming in directed_arcs:
        end_point = incoming["coords"][-1]
        ex, ey = local_xy(end_point, lat_ref)
        previous = local_xy(incoming["coords"][-2], lat_ref)
        in_vector = (ex - previous[0], ey - previous[1])
        in_length = math.hypot(*in_vector)
        if in_length == 0:
            continue
        cell = (math.floor(ex / cell_size), math.floor(ey / cell_size))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for outgoing in outgoing_grid.get((cell[0] + dx, cell[1] + dy), []):
                    if incoming["to"] == outgoing["from"] or incoming["way_id"] == outgoing["way_id"]:
                        continue
                    if incoming["tags"].get("layer", "0") != outgoing["tags"].get("layer", "0"):
                        continue
                    gap_m = haversine(end_point, outgoing["coords"][0])
                    if gap_m <= 0.25 or gap_m > 250.0:
                        continue
                    following = local_xy(outgoing["coords"][1], lat_ref)
                    out_vector = (following[0] - ex, following[1] - ey)
                    out_length = math.hypot(*out_vector)
                    if out_length == 0 or (in_vector[0] * out_vector[0] + in_vector[1] * out_vector[1]) / (in_length * out_length) < 0.35:
                        continue
                    gap = {"from_way": f"way/{incoming['way_id']}", "to_way": f"way/{outgoing['way_id']}",
                           "distance_m": round(gap_m, 2), "from": end_point, "to": outgoing["coords"][0],
                           "method": "straight connector between endpoints within 250 m; same layer and forward alignment"}
                    adjacency[incoming["to"]].append((outgoing["from"], gap_m, 0, True, gap))

    starts = sorted((haversine(coord, start), node_id) for node_id, coord in node_coords.items())
    targets = sorted((haversine(coord, end), node_id) for node_id, coord in node_coords.items())
    # Keep candidates close to the requested endpoints; the anchor distance is
    # included so the closest network node is used without inventing a connector.
    start_candidates = [(d, n) for d, n in starts if d <= 5000]
    target_candidates = {n: d for d, n in targets if d <= 500}
    if not start_candidates or not target_candidates:
        raise RuntimeError("No N1 relation member endpoint was found near the specified Dhaka or Chattogram anchor.")

    queue: list[tuple[float, int]] = []
    costs: dict[int, float] = {}
    previous: dict[int, tuple[int, int, bool, dict[str, Any] | None]] = {}
    for initial_cost, node_id in start_candidates:
        if initial_cost < costs.get(node_id, math.inf):
            costs[node_id] = initial_cost
            heapq.heappush(queue, (initial_cost, node_id))
    best_end: int | None = None
    best_total = math.inf
    while queue:
        cost, node = heapq.heappop(queue)
        if cost != costs[node] or cost >= best_total:
            continue
        if node in target_candidates and cost + target_candidates[node] < best_total:
            best_total, best_end = cost + target_candidates[node], node
        for next_node, edge_cost, way_id, forward, gap in adjacency.get(node, []):
            new_cost = cost + edge_cost
            if new_cost < costs.get(next_node, math.inf):
                costs[next_node] = new_cost
                previous[next_node] = (node, way_id, forward, gap)
                heapq.heappush(queue, (new_cost, next_node))
    if best_end is None:
        undirected: dict[int, set[int]] = defaultdict(set)
        for from_node, edges in adjacency.items():
            for to_node, *_rest in edges:
                undirected[from_node].add(to_node)
                undirected[to_node].add(from_node)
        component: dict[int, int] = {}
        component_nodes: dict[int, list[int]] = defaultdict(list)
        component_id = 0
        for seed in node_coords:
            if seed in component:
                continue
            component_id += 1
            stack = [seed]
            component[seed] = component_id
            while stack:
                current = stack.pop()
                component_nodes[component_id].append(current)
                for neighbor in undirected.get(current, ()):
                    if neighbor not in component:
                        component[neighbor] = component_id
                        stack.append(neighbor)
        start_components = {component[node] for _, node in start_candidates}
        target_components = {component[node] for node in target_candidates}
        candidates = []
        for sc in start_components:
            for tc in target_components:
                if sc == tc:
                    continue
                for a in component_nodes[sc]:
                    for b in component_nodes[tc]:
                        distance = haversine(node_coords[a], node_coords[b])
                        candidates.append((distance, a, b))
        closest = sorted(candidates)[:3]
        raise RuntimeError(f"No directed path between Dhaka/Chattogram anchors. relation_components={component_id}; "
                           f"start_components={len(start_components)}; target_components={len(target_components)}; "
                           f"closest_endpoint_pairs={[(round(d, 1), node_coords[a], node_coords[b]) for d, a, b in closest]}")

    path_edges: list[tuple[int, bool, dict[str, Any] | None]] = []
    cursor = best_end
    start_node = cursor
    while cursor in previous:
        parent, way_id, forward, gap = previous[cursor]
        path_edges.append((way_id, forward, gap))
        start_node = parent
        cursor = parent
    path_edges.reverse()
    if not path_edges:
        raise RuntimeError("The selected N1 path contains no road ways.")

    route_segments: list[dict[str, Any]] = []
    coordinates: list[list[float]] = []
    gaps: list[dict[str, Any]] = []
    for way_id, forward, gap in path_edges:
        if gap is not None:
            gaps.append(gap)
            if not coordinates or haversine(coordinates[-1], gap["from"]) > 0.01:
                coordinates.append(gap["from"])
            coordinates.append(gap["to"])
            continue
        way = ways[way_id]
        nodes = way["nodes"] if forward else list(reversed(way["nodes"]))
        way_coords = [item[1] for item in nodes]
        if coordinates and coordinates[-1] == way_coords[0]:
            coordinates.extend(way_coords[1:])
        else:
            coordinates.extend(way_coords)
        route_segments.append({
            "osm_way_id": f"way/{way_id}",
            "relation_member": way["relation_member"],
            "direction": "forward" if forward else "reverse",
            "oneway_agrees": direction_penalty(way["tags"], forward) == 0.0,
            "tags": way["tags"],
            "width_m": numeric_width(way["tags"]),
            "coordinates": way_coords,
        })
    route_length = sum(length(segment["coordinates"]) for segment in route_segments) + sum(gap["distance_m"] for gap in gaps)
    widths = [segment["width_m"] for segment in route_segments if segment["width_m"] is not None]
    lanes = [int(m.group(0)) for segment in route_segments if (m := re.search(r"\d+", segment["tags"].get("lanes", "")))]
    oneway_conflicts = sum(1 for segment in route_segments if not segment["oneway_agrees"])
    return {
        "source": "OpenStreetMap Geofabrik Bangladesh PBF",
        "source_date": "2026-12-05",
        "relation": {"osm_relation_id": f"relation/{relation['id']}", "tags": relation["tags"], "member_way_count": len(relation["members"])},
        "direction": "Dhaka to Chattogram; one geometric N1 chain; legal oneway directions are strongly preferred",
        "member_order_note": "The N1 relation member sequence is not geographically ordered in this extract; the selected way chain is reconstructed from endpoint connectivity and oneway tags.",
        "gap_repair_note": "The relation omits some mapped N1 ways. Non-member highway ways tagged ref=N1 in the same PBF are eligible as repair candidates and explicitly marked relation_member=false.",
        "start_anchor_lonlat": list(start),
        "end_anchor_lonlat": list(end),
        "selected_start_node": start_node,
        "selected_end_node": best_end,
        "start_snap_distance_m": round(haversine(node_coords[start_node], start), 1),
        "end_snap_distance_m": round(haversine(node_coords[best_end], end), 1),
        "length_m": round(route_length, 1),
        "road_width_m": round(sorted(widths)[len(widths) // 2], 1) if widths else 7.0,
        "road_width_fallback_m": 7.0 if not widths else None,
        "lane_count_observed": max(lanes) if lanes else None,
        "oneway_direction_conflicts": oneway_conflicts,
        "coordinates": coordinates,
        "segments": route_segments,
        "gaps": gaps,
        "gap_note": "Same-layer, forward-aligned endpoint gaps up to 250 m are bridged by straight connectors; every bridge is listed with coordinates and length. These are inferred geometry, not mapped road surfaces.",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("pbf", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--start", nargs=2, type=float, default=START_DHAKA, metavar=("LON", "LAT"))
    parser.add_argument("--end", nargs=2, type=float, default=END_CHATTOGRAM, metavar=("LON", "LAT"))
    args = parser.parse_args()
    relations = RelationReader()
    relations.apply_file(str(args.pbf), locations=False)
    if not relations.candidates:
        raise SystemExit("No type=route, route=road, ref=N1 relation found in PBF.")
    relation = max(relations.candidates, key=lambda item: len(item["members"]))
    member_ids = set(relation["members"])
    members = MemberWays(member_ids)
    members.apply_file(str(args.pbf), locations=True, idx="flex_mem")
    result = reconstruct(relation, members.ways, tuple(args.start), tuple(args.end))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("relation", "direction", "length_m", "road_width_m", "lane_count_observed", "oneway_direction_conflicts", "start_snap_distance_m", "end_snap_distance_m")}, ensure_ascii=False, indent=2))
    print(f"selected_ways={len(result['segments'])} relation_member_ways={sum(1 for s in result['segments'] if s['relation_member'])} supplemental_ref_N1_ways={sum(1 for s in result['segments'] if not s['relation_member'])} geometry_points={len(result['coordinates'])}")


if __name__ == "__main__":
    main()
