"""MarwanaOS Whiteboard — Geometry Dependency Graph & Solver Engine.

Manages relationships between geometric primitives (points, lines, segments, circles,
midpoints, perpendiculars, parallels, bisectors). Ensures topological update ordering,
cycle detection, and graceful handling of deleted source objects.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any

from core.geometry_engine import (
    EPSILON,
    Point as GeoPoint,
    angle_degrees,
    distance,
    line_intersection,
    midpoint,
    parallel_through,
    perpendicular_through,
)
from core.whiteboard.models.geometry import GeometryObject, PointObject


class GeometryDependencyGraph:
    """Directed Acyclic Graph (DAG) for dynamic geometric dependencies."""

    def __init__(self) -> None:
        # parent_id -> set of child_ids that depend on it
        self._children: dict[str, set[str]] = {}
        # child_id -> set of parent_ids it depends on
        self._parents: dict[str, set[str]] = {}

    def clear(self) -> None:
        self._children.clear()
        self._parents.clear()

    def register_dependency(self, child_id: str, parent_ids: list[str]) -> bool:
        """Register that child_id depends on parent_ids. Returns False if cycle detected."""
        for p_id in parent_ids:
            if p_id == child_id or self._reaches(child_id, p_id):
                # Cycle detected
                return False

        if child_id not in self._parents:
            self._parents[child_id] = set()

        for p_id in parent_ids:
            self._parents[child_id].add(p_id)
            if p_id not in self._children:
                self._children[p_id] = set()
            self._children[p_id].add(child_id)

        return True

    def unregister(self, obj_id: str) -> None:
        """Remove an object from the graph."""
        # Remove from parents of its children
        for child_id in self._children.get(obj_id, set()):
            if child_id in self._parents:
                self._parents[child_id].discard(obj_id)
        self._children.pop(obj_id, None)

        # Remove from children of its parents
        for parent_id in self._parents.get(obj_id, set()):
            if parent_id in self._children:
                self._children[parent_id].discard(obj_id)
        self._parents.pop(obj_id, None)

    def _reaches(self, from_id: str, to_id: str) -> bool:
        """Depth-first search to check if to_id is reachable from from_id."""
        visited: set[str] = set()
        queue = [from_id]
        while queue:
            curr = queue.pop()
            if curr == to_id:
                return True
            if curr in visited:
                continue
            visited.add(curr)
            queue.extend(self._children.get(curr, set()))
        return False

    def get_dependents_topological(self, root_ids: list[str]) -> list[str]:
        """Return all dependent object IDs in topological calculation order."""
        visited: set[str] = set()
        in_degree: dict[str, int] = {}
        all_nodes: set[str] = set()

        # Gather all nodes reachable from root_ids
        queue = list(root_ids)
        while queue:
            curr = queue.pop()
            for child in self._children.get(curr, set()):
                if child not in all_nodes:
                    all_nodes.add(child)
                    queue.append(child)

        # Calculate in-degree within the reachable subgraph
        for node in all_nodes:
            in_deg = 0
            for p in self._parents.get(node, set()):
                if p in all_nodes:
                    in_deg += 1
            in_degree[node] = in_deg

        ready = [n for n in all_nodes if in_degree.get(n, 0) == 0]
        order: list[str] = []

        while ready:
            curr = ready.pop(0)
            order.append(curr)
            for child in self._children.get(curr, set()):
                if child in in_degree:
                    in_degree[child] -= 1
                    if in_degree[child] == 0:
                        ready.append(child)

        return order


class GeometrySolver:
    """Evaluates and solves mathematical geometric constructions."""

    @staticmethod
    def solve_object(
        geo_obj: GeometryObject | PointObject,
        lookup: dict[str, Any],
    ) -> bool:
        """Update geo_obj coordinates based on its anchor objects in lookup dict."""
        if isinstance(geo_obj, PointObject):
            return True

        g_type = geo_obj.geo_type
        anchors = [lookup[a_id] for a_id in geo_obj.anchor_ids if a_id in lookup]

        if g_type == "segment" and len(anchors) >= 2:
            p1, p2 = anchors[0], anchors[1]
            geo_obj.coords = [p1.x, p1.y, p2.x, p2.y]
            geo_obj.measurement_value = round(math.hypot(p2.x - p1.x, p2.y - p1.y), 2)
            return True

        elif g_type == "line" and len(anchors) >= 2:
            # Infinite line through p1 and p2 (rendered extending across viewport)
            p1, p2 = anchors[0], anchors[1]
            geo_obj.coords = [p1.x, p1.y, p2.x, p2.y]
            return True

        elif g_type == "ray" and len(anchors) >= 2:
            # Ray originating at p1 through p2
            p1, p2 = anchors[0], anchors[1]
            geo_obj.coords = [p1.x, p1.y, p2.x, p2.y]
            return True

        elif g_type == "midpoint" and len(anchors) >= 2:
            p1, p2 = anchors[0], anchors[1]
            mx = (p1.x + p2.x) / 2.0
            my = (p1.y + p2.y) / 2.0
            geo_obj.coords = [mx, my]
            return True

        elif g_type == "circle" and len(anchors) >= 1:
            center = anchors[0]
            if len(anchors) >= 2:
                p2 = anchors[1]
                radius = math.hypot(p2.x - center.x, p2.y - center.y)
            elif len(geo_obj.coords) >= 3:
                radius = float(geo_obj.coords[2])
            else:
                radius = 50.0
            geo_obj.coords = [center.x, center.y, radius]
            geo_obj.measurement_value = round(radius, 2)
            return True

        elif g_type == "perpendicular_line" and len(anchors) >= 2:
            # Perpendicular to line (p1, p2) passing through point p3 (or midpoint if only 2 points)
            p1, p2 = anchors[0], anchors[1]
            ref_pt = anchors[2] if len(anchors) >= 3 else PointObject(x=(p1.x + p2.x) / 2.0, y=(p1.y + p2.y) / 2.0)
            res = perpendicular_through(GeoPoint(p1.x, p1.y), GeoPoint(p2.x, p2.y), GeoPoint(ref_pt.x, ref_pt.y))
            if res:
                geo_obj.coords = [res[0].x, res[0].y, res[1].x, res[1].y]
                return True

        elif g_type == "parallel_line" and len(anchors) >= 3:
            # Parallel to line (p1, p2) through point p3
            p1, p2, p3 = anchors[0], anchors[1], anchors[2]
            res = parallel_through(GeoPoint(p1.x, p1.y), GeoPoint(p2.x, p2.y), GeoPoint(p3.x, p3.y))
            if res:
                geo_obj.coords = [res[0].x, res[0].y, res[1].x, res[1].y]
                return True

        elif g_type == "perpendicular_bisector" and len(anchors) >= 2:
            # Perpendicular bisector of segment (p1, p2)
            p1, p2 = anchors[0], anchors[1]
            mid_pt = GeoPoint((p1.x + p2.x) / 2.0, (p1.y + p2.y) / 2.0)
            res = perpendicular_through(GeoPoint(p1.x, p1.y), GeoPoint(p2.x, p2.y), mid_pt)
            if res:
                geo_obj.coords = [res[0].x, res[0].y, res[1].x, res[1].y]
                return True

        elif g_type == "angle_bisector" and len(anchors) >= 3:
            # Bisector of angle formed by A, Vertex B, C
            a, b, c = anchors[0], anchors[1], anchors[2]
            ang = angle_degrees(GeoPoint(a.x, a.y), GeoPoint(b.x, b.y), GeoPoint(c.x, c.y))
            if ang is not None:
                geo_obj.measurement_value = round(ang, 1)
                # Calculate direction of bisector
                v1x, v1y = a.x - b.x, a.y - b.y
                v2x, v2y = c.x - b.x, c.y - b.y
                l1, l2 = math.hypot(v1x, v1y), math.hypot(v2x, v2y)
                if l1 > EPSILON and l2 > EPSILON:
                    u1x, u1y = v1x / l1, v1y / l1
                    u2x, u2y = v2x / l2, v2y / l2
                    bx, by = u1x + u2x, u1y + u2y
                    bl = math.hypot(bx, by)
                    if bl > EPSILON:
                        bx, by = bx / bl, by / bl
                        geo_obj.coords = [b.x, b.y, b.x + bx * 1000.0, b.y + by * 1000.0]
                        return True

        elif g_type == "angle" and len(anchors) >= 3:
            # Angle measurement ABC
            a, b, c = anchors[0], anchors[1], anchors[2]
            ang = angle_degrees(GeoPoint(a.x, a.y), GeoPoint(b.x, b.y), GeoPoint(c.x, c.y))
            if ang is not None:
                geo_obj.coords = [a.x, a.y, b.x, b.y, c.x, c.y]
                geo_obj.measurement_value = round(ang, 1)
                return True

        return False
