"""Automatic positions for the dimension labels of a sketch (used by fclib.place_dimensions).

Estimates the size of each label at the zoom where the sketch fills the view, tries positions
around the feature it measures and keeps the combination with the fewest overlaps between
labels, dimension lines and geometry. Labels have a fixed size on screen: zoomed in they only
get further apart.
"""

import math
import random

DIMENSIONS = ("Distance", "DistanceX", "DistanceY", "Radius", "Diameter", "Angle")
VIEW_W, VIEW_H = 1888, 1622      # pixels of the 3D view the estimate refers to
CHAR_W, TEXT_H = 18.0, 40.0      # label text in that view
STEP = 45                        # distance between candidate positions, pixels


def _text(c, bound):
    value = math.degrees(c.Value) if c.Type == "Angle" else c.Value
    prefix = {"Radius": "R", "Diameter": "o"}.get(c.Type, "")
    return (f"{c.Name} = {prefix}{value:.6g}" + ("" if c.Type == "Angle" else " mm")
            + ("" if c.Driving else "()") + (" (fx)" if bound else ""))


class _Box:
    """Rectangle with centre, half sizes and rotation."""

    def __init__(self, cx, cy, w, h, angle=0.0):
        self.cx, self.cy, self.w, self.h = cx, cy, w, h
        self.c, self.s = math.cos(angle), math.sin(angle)
        self.corners = [(cx + x * self.c - y * self.s, cy + x * self.s + y * self.c)
                        for x, y in ((-w, -h), (w, -h), (w, h), (-w, h))]

    def hits_box(self, other):
        for p in (self.corners, other.corners):
            for i in (0, 1):
                nx, ny = p[i + 1][1] - p[i][1], p[i][0] - p[i + 1][0]
                a = [x * nx + y * ny for x, y in self.corners]
                b = [x * nx + y * ny for x, y in other.corners]
                if max(a) <= min(b) or max(b) <= min(a):
                    return False
        return True

    def hits_segment(self, seg):
        (x0, y0), (x1, y1) = [((x - self.cx) * self.c + (y - self.cy) * self.s,
                               (y - self.cy) * self.c - (x - self.cx) * self.s) for x, y in seg]
        t0, t1 = 0.0, 1.0
        for d, o, half in ((x1 - x0, x0, self.w), (y1 - y0, y0, self.h)):
            if abs(d) < 1e-12:
                if abs(o) > half:
                    return False
            else:
                a, b = sorted(((-half - o) / d, (half - o) / d))
                t0, t1 = max(t0, a), min(t1, b)
                if t0 > t1:
                    return False
        return True


def _outline(sketch):
    """Segments and points of the drawn geometry, then those of the external lines."""
    segments, points, ext = [], [], []
    for i, g in enumerate(sketch.Geometry):
        if g.TypeId == "Part::GeomPoint":
            points.append((g.X, g.Y))
        elif hasattr(g, "discretize"):
            p = [(q.x, q.y) for q in g.discretize(Number=2 if "Line" in g.TypeId else 13)]
            segments += zip(p, p[1:])
            points += p
    for g in sketch.ExternalGeo[2:]:
        if "Line" in g.TypeId:
            ext.append(((g.StartPoint.x, g.StartPoint.y), (g.EndPoint.x, g.EndPoint.y)))
    return segments, points, ext


def auto_places(sketch, names, inside=False, tries=6):
    """Label positions for the named constraints, in the form place_dimensions takes.

    inside: let labels sit among the geometry, next to what they measure; better for a section
    made of many thin blocks. By default they go around the drawing.
    Returns ({name: (a, b)}, [pairs of names that still overlap]).
    """
    rnd = random.Random(1)
    segments, points, ext = _outline(sketch)
    if not points:
        return {}, []
    x0, x1 = min(p[0] for p in points), max(p[0] for p in points)
    y0, y1 = min(p[1] for p in points), max(p[1] for p in points)
    # Opening the sketch shows its origin and the external geometry too, unless the drawing is
    # a small detail far from them: then the user zooms on it.
    every = points + [(0.0, 0.0)] + [p for s in ext for p in s]
    wx0, wx1 = min(p[0] for p in every), max(p[0] for p in every)
    wy0, wy1 = min(p[1] for p in every), max(p[1] for p in every)
    def span(a, b, c, d):
        return max((b - a) / VIEW_W, (d - c) / VIEW_H, 1e-6)
    if len(names) > 1 and span(x0, x1, y0, y1) < 0.5 * span(wx0, wx1, wy0, wy1):
        wx0, wx1, wy0, wy1 = x0, x1, y0, y1
        px = 0.4 / span(x0, x1, y0, y1)
    else:
        px = 0.5 / span(wx0, wx1, wy0, wy1)
    u = 1 / px                                                   # mm per pixel
    vx, vy = (wx0 + wx1) / 2, (wy0 + wy1) / 2
    hw, hh = 0.455 * VIEW_W * u, 0.44 * VIEW_H * u
    obstacles = segments + ext
    bound = [p for p, _ in sketch.ExpressionEngine]
    labels = []

    for i, c in enumerate(sketch.Constraints):
        if c.Name not in names or c.Type not in DIMENSIONS:
            continue
        has_expr = any(p.endswith(f"Constraints[{i}]") or p.endswith(f"Constraints.{c.Name}")
                       for p in bound)
        w, h = len(_text(c, has_expr)) * CHAR_W * u / 2, TEXT_H * u / 2
        options = []

        def add(key, box, lines, cost):
            cost += 9 * sum(box.hits_segment(s) for s in obstacles)
            if any(abs(x - vx) > hw or abs(y - vy) > hh for x, y in box.corners):
                cost += 150                       # worse than crossing lines, better than an overlap
            options.append((key, box, lines, cost))

        def shifts(length):
            """0 when the text fits between the arrows, then positions beyond them."""
            out = [0] if length > 2 * w + 60 * u else []
            return out + [side * (length / 2 + w + e * u) for side in (1, -1) for e in (45, 90, 150)]

        if c.Type in ("DistanceX", "DistanceY", "Distance"):
            if c.SecondPos:
                p, q = sketch.getPoint(c.First, c.FirstPos), sketch.getPoint(c.Second, c.SecondPos)
            elif c.FirstPos == 0:
                p, q = sketch.getPoint(c.First, 1), sketch.getPoint(c.First, 2)
            else:
                continue
        if c.Type in ("DistanceX", "DistanceY"):
            flat = c.Type == "DistanceX"
            (a0, o0), (a1, o1) = [(s.x, s.y) if flat else (s.y, s.x) for s in (p, q)]
            lo, hi = min(a0, a1), max(a0, a1)
            low, high = (y0, y1) if flat else (x0, x1)
            lines_at = [(o0 + o1) / 2]
            for k in range(1, 9):
                d = STEP * k * u
                lines_at += [min(o0, o1) - d, max(o0, o1) + d, low - d, high + d]
            for o in lines_at:
                for b in shifts(hi - lo):
                    at = (lo + hi) / 2 + b
                    box = _Box(at, o, w, h) if flat else _Box(o, at, w, h, math.pi / 2)
                    ends = (min(lo, at - w) if b else lo, max(hi, at + w) if b else hi)
                    ln = [((ends[0], o), (ends[1], o)), ((a0, o0), (a0, o)), ((a1, o1), (a1, o))]
                    if not flat:
                        ln = [((y, x), (t, s)) for (x, y), (s, t) in ln]
                    outside = o <= low or o >= high
                    add((o, b), box, ln, 0.004 * px * (abs(o - o0) + abs(o - o1) + abs(b))
                        + (0 if outside else 1 if inside else 5))
        elif c.Type == "Distance":
            n = math.hypot(q.x - p.x, q.y - p.y)
            if n < 1e-9:
                continue
            tx, ty = (q.x - p.x) / n, (q.y - p.y) / n
            mx, my = (p.x + q.x) / 2, (p.y + q.y) / 2
            for k in [k for k in range(-14, 15) if k]:
                a = STEP * k * u
                ox, oy = mx - ty * a, my + tx * a
                for b in shifts(n):
                    e0, e1 = min(-n / 2, b - w), max(n / 2, b + w)
                    ln = [((ox + tx * e0, oy + ty * e0), (ox + tx * e1, oy + ty * e1)),
                          ((p.x, p.y), (p.x - ty * a, p.y + tx * a)),
                          ((q.x, q.y), (q.x - ty * a, q.y + tx * a))]
                    add((a, b), _Box(ox + tx * b, oy + ty * b, w, h, math.atan2(ty, tx)), ln,
                        px * (0.008 * abs(a) + 0.004 * abs(b)))
        elif c.Type in ("Radius", "Diameter") and c.First >= 0:
            g = sketch.Geometry[c.First]
            cx, cy, r = g.Center.x, g.Center.y, g.Radius
            arc = g.TypeId == "Part::GeomArcOfCircle"
            for k in range(36):
                t = math.radians(10 * k + 5)
                if arc and not any(g.FirstParameter <= t + 2 * math.pi * n <= g.LastParameter
                                   for n in (-1, 0, 1)):
                    continue
                for e in (30, 80, 150, 240):
                    d = w + e * u
                    far = r + d + w
                    add((math.degrees(t), d),
                        _Box(cx + (r + d) * math.cos(t), cy + (r + d) * math.sin(t), w, h, t),
                        [((cx, cy), (cx + far * math.cos(t), cy + far * math.sin(t)))],
                        0.004 * d * px + 0.2 * abs(math.sin(2 * t)))
        elif c.Type == "Angle" and c.First >= 0 and c.Second >= 0 and c.FirstPos:
            v = sketch.getPoint(c.First, c.FirstPos)
            d1, d2 = [sketch.Geometry[g].EndPoint - sketch.Geometry[g].StartPoint
                      for g in (c.First, c.Second)]
            half = (math.atan2(d1.y, d1.x) + math.atan2(d2.y, d2.x)) / 2
            for k in range(2, 14):
                r = STEP * k * u                      # FreeCAD draws the text at twice the distance
                add((r / 2, 0), _Box(v.x + r * math.cos(half), v.y + r * math.sin(half), w, h),
                    [], 0.004 * r * px)
        if options:
            labels.append((c.Name, sorted(options, key=lambda t: t[3])))

    def clash(s, t):
        return (200 * s[1].hits_box(t[1]) + 12 * sum(t[1].hits_segment(ln) for ln in s[2])
                + 12 * sum(s[1].hits_segment(ln) for ln in t[2]))

    best = None
    for trial in range(tries if labels else 0):
        chosen = [min(o, key=lambda t: t[3] + rnd.random() * 3 * trial) for _, o in labels]
        for _ in range(6):
            moved = False
            for i in rnd.sample(range(len(labels)), len(labels)):
                others = [t for j, t in enumerate(chosen) if j != i]
                pick, cost = None, None
                for option in labels[i][1]:
                    if cost is not None and option[3] >= cost:
                        break
                    total = option[3]
                    for t in others:
                        total += clash(option, t)
                        if cost is not None and total >= cost:
                            break
                    if cost is None or total < cost:
                        pick, cost = option, total
                if pick is not chosen[i]:
                    chosen[i], moved = pick, True
            if not moved:
                break
        total = sum(t[3] for t in chosen) + sum(clash(chosen[i], chosen[j])
                                                for i in range(len(chosen)) for j in range(i))
        if best is None or total < best[0]:
            best = (total, chosen)
    if best is None:
        return {}, []
    chosen = best[1]
    left = [(labels[i][0], labels[j][0]) for i in range(len(labels)) for j in range(i)
            if chosen[i][1].hits_box(chosen[j][1])]
    return {name: t[0] for (name, _), t in zip(labels, chosen)}, left
