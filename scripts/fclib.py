"""Helpers for building parametric PartDesign features.

SketchBuilder binds every dimension to an expression: use it where a sketch follows shared
values. Dimensions the user is meant to change belong in layout sketches as plain numbers
(references/layout-sketches.md). All helpers only add objects, except remove_feature.

Sketch planes (FreeCAD 1.x / 26.x origin): XY normal +Z; XZ maps sketch x->X, y->Z with
normal -Y; YZ maps sketch x->Y, y->Z with normal +X. Document the model's own coordinate
frame in the project (for example X/Y from a PCB corner, Z = 0 on the board top face).
"""

import FreeCAD as App
import Part
import Sketcher

V = App.Vector
ROOT = -1  # sketch root point (origin) geometry index


# --------------------------------------------------------------------------- params

def add_param(vs, name, ptype, group, value, doc, expr=None):
    """Add a property to the VarSet if missing; never touches an existing one."""
    if name in vs.PropertiesList:
        return False
    vs.addProperty(ptype, name, group, doc)
    if expr is None:
        setattr(vs, name, value)
    else:
        vs.setExpression(name, expr)
    return True


def ev(obj, expr):
    """Evaluate an expression in the context of obj, returning a float in mm."""
    q = obj.evalExpression(expr)
    return float(q.Value) if hasattr(q, "Value") else float(q)


# --------------------------------------------------------------------------- sketches

def new_sketch(body, name, plane, offset_expr="0 mm", label=None):
    """Sketch attached to an origin plane of the body, shifted along its normal.

    plane: 'XY' (x->X, y->Y, normal +Z), 'XZ' (x->X, y->Z, normal -Y),
           'YZ' (x->Y, y->Z, normal +X).
    """
    sk = body.newObject("Sketcher::SketchObject", name)
    sk.Label = label or name
    feat = {"XY": "XY_Plane", "XZ": "XZ_Plane", "YZ": "YZ_Plane"}[plane]
    origin_plane = [f for f in body.Origin.OriginFeatures if f.Role == feat][0]
    sk.AttachmentSupport = [(origin_plane, "")]
    sk.MapMode = "FlatFace"
    sk.setExpression(".AttachmentOffset.Base.z", offset_expr)
    return sk


class SketchBuilder:
    """Adds fully constrained geometry whose dimensions are expressions."""

    def __init__(self, sketch, ctx):
        self.sk = sketch
        self.ctx = ctx  # object used to evaluate expressions for initial geometry

    def v(self, expr):
        return ev(self.ctx, expr)

    def _con(self, c, expr=None, name=None):
        i = self.sk.addConstraint(c)
        if name:
            self.sk.renameConstraint(i, name)
        if expr is not None:
            self.sk.setExpression(f"Constraints[{i}]", expr)
        return i

    def _place_point(self, geo, pos, x_expr, y_expr, name=None):
        x, y = self.v(x_expr), self.v(y_expr)
        self._con(Sketcher.Constraint("DistanceX", ROOT, 1, geo, pos, x), x_expr,
                  f"{name}_x" if name else None)
        self._con(Sketcher.Constraint("DistanceY", ROOT, 1, geo, pos, y), y_expr,
                  f"{name}_y" if name else None)

    def circle(self, cx, cy, d, name=None):
        g = self.sk.addGeometry(Part.Circle(V(self.v(cx), self.v(cy), 0), V(0, 0, 1),
                                            self.v(d) / 2), False)
        self._place_point(g, 3, cx, cy, name)
        self._con(Sketcher.Constraint("Diameter", g, self.v(d)), d,
                  f"{name}_d" if name else None)
        return g

    def _size(self, x0, y0, x1, y1, w, h):
        """Width and height expressions: given directly (w, h) or from the opposite corner."""
        if (w is None) != (h is None) or (w is None) == (x1 is None or y1 is None):
            raise ValueError("give either the opposite corner (x1, y1) or the size (w, h)")
        if w is None:
            w, h = f"({x1}) - ({x0})", f"({y1}) - ({y0})"
        return w, h

    def rect(self, x0, y0, x1=None, y1=None, name=None, *, w=None, h=None):
        """Rectangle placed by its corner (x0, y0), sized by w and h (signed, sketch axes).

        Constraints as a designer dimensions it: H/V edges, the corner position
        (name_p0_x / name_p0_y) and the two edge lengths (name_w / name_h). Pass the size
        directly with w= / h= when it is a parameter; x1 / y1 (opposite corner) are kept for
        callers that think in corners and become the expressions x1 - x0, y1 - y0.
        """
        w, h = self._size(x0, y0, x1, y1, w, h)
        a, b, ww, hh = self.v(x0), self.v(y0), self.v(w), self.v(h)
        pts = [V(a, b, 0), V(a + ww, b, 0), V(a + ww, b + hh, 0), V(a, b + hh, 0)]
        g = [self.sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]), False)
             for i in range(4)]
        for i in range(4):
            self._con(Sketcher.Constraint("Coincident", g[i], 2, g[(i + 1) % 4], 1))
        self._con(Sketcher.Constraint("Horizontal", g[0]))
        self._con(Sketcher.Constraint("Horizontal", g[2]))
        self._con(Sketcher.Constraint("Vertical", g[1]))
        self._con(Sketcher.Constraint("Vertical", g[3]))
        self._place_point(g[0], 1, x0, y0, f"{name}_p0" if name else None)
        self._con(Sketcher.Constraint("DistanceX", g[0], 1, g[0], 2, ww), w,
                  f"{name}_w" if name else None)
        self._con(Sketcher.Constraint("DistanceY", g[1], 1, g[1], 2, hh), h,
                  f"{name}_h" if name else None)
        return g

    def rounded_rect(self, x0, y0, x1=None, y1=None, r=None, name=None, *, w=None, h=None):
        """Rounded rectangle placed by its bounding-box corner (x0, y0), sized by w and h.

        As rect: corner position (name_x0 / name_y0), outer size between opposite edges
        (name_w / name_h), equal corner radius (name_r).
        """
        if r is None:
            raise ValueError("rounded_rect needs r")
        w, h = self._size(x0, y0, x1, y1, w, h)
        a, b, rr = self.v(x0), self.v(y0), self.v(r)
        c, d = a + self.v(w), b + self.v(h)
        L = [
            Part.LineSegment(V(a + rr, b, 0), V(c - rr, b, 0)),  # bottom
            Part.LineSegment(V(c, b + rr, 0), V(c, d - rr, 0)),  # right
            Part.LineSegment(V(c - rr, d, 0), V(a + rr, d, 0)),  # top
            Part.LineSegment(V(a, d - rr, 0), V(a, b + rr, 0)),  # left
        ]
        import math
        A = [
            Part.ArcOfCircle(Part.Circle(V(c - rr, b + rr, 0), V(0, 0, 1), rr), -math.pi / 2, 0),
            Part.ArcOfCircle(Part.Circle(V(c - rr, d - rr, 0), V(0, 0, 1), rr), 0, math.pi / 2),
            Part.ArcOfCircle(Part.Circle(V(a + rr, d - rr, 0), V(0, 0, 1), rr), math.pi / 2, math.pi),
            Part.ArcOfCircle(Part.Circle(V(a + rr, b + rr, 0), V(0, 0, 1), rr), math.pi, 1.5 * math.pi),
        ]
        gl = [self.sk.addGeometry(x, False) for x in L]
        ga = [self.sk.addGeometry(x, False) for x in A]
        for i in range(4):
            self._con(Sketcher.Constraint("Tangent", gl[i], 2, ga[i], 1))
            self._con(Sketcher.Constraint("Tangent", ga[i], 2, gl[(i + 1) % 4], 1))
        self._con(Sketcher.Constraint("Horizontal", gl[0]))
        self._con(Sketcher.Constraint("Horizontal", gl[2]))
        self._con(Sketcher.Constraint("Vertical", gl[1]))
        self._con(Sketcher.Constraint("Vertical", gl[3]))
        for i in range(3):
            self._con(Sketcher.Constraint("Equal", ga[i], ga[i + 1]))
        self._con(Sketcher.Constraint("Radius", ga[0], rr), r, f"{name}_r" if name else None)
        n = (lambda s: f"{name}_{s}") if name else (lambda s: None)
        self._con(Sketcher.Constraint("DistanceX", ROOT, 1, gl[3], 1, a), x0, n("x0"))
        self._con(Sketcher.Constraint("DistanceY", ROOT, 1, gl[0], 1, b), y0, n("y0"))
        self._con(Sketcher.Constraint("DistanceX", gl[3], 1, gl[1], 1, c - a), w, n("w"))
        self._con(Sketcher.Constraint("DistanceY", gl[0], 1, gl[2], 1, d - b), h, n("h"))
        return gl + ga

    def slot_v(self, cx, y_top, y_bottom, w, name=None):
        """Vertical stadium: arc centres at (cx, y_top) and (cx, y_bottom), width w."""
        import math
        x, yt, yb, ww = (self.v(e) for e in (cx, y_top, y_bottom, w))
        r = ww / 2
        gr = self.sk.addGeometry(Part.LineSegment(V(x + r, yb, 0), V(x + r, yt, 0)), False)
        ga0 = self.sk.addGeometry(Part.ArcOfCircle(Part.Circle(V(x, yt, 0), V(0, 0, 1), r), 0, math.pi), False)
        gl = self.sk.addGeometry(Part.LineSegment(V(x - r, yt, 0), V(x - r, yb, 0)), False)
        ga1 = self.sk.addGeometry(Part.ArcOfCircle(Part.Circle(V(x, yb, 0), V(0, 0, 1), r), math.pi, 2 * math.pi), False)
        self._con(Sketcher.Constraint("Tangent", gr, 2, ga0, 1))
        self._con(Sketcher.Constraint("Tangent", ga0, 2, gl, 1))
        self._con(Sketcher.Constraint("Tangent", gl, 2, ga1, 1))
        self._con(Sketcher.Constraint("Tangent", ga1, 2, gr, 1))
        self._con(Sketcher.Constraint("Vertical", gr))
        self._con(Sketcher.Constraint("Equal", ga0, ga1))
        self._con(Sketcher.Constraint("Diameter", ga0, ww), w, f"{name}_w" if name else None)
        self._place_point(ga0, 3, cx, y_top, f"{name}_top" if name else None)
        self._con(Sketcher.Constraint("DistanceY", ga1, 3, ga0, 3, yt - yb),
                  f"({y_top}) - ({y_bottom})", f"{name}_len" if name else None)
        return [gr, ga0, gl, ga1]

    def text(self, string, font, size, cx, cy, name="label"):
        """Text centred on (cx, cy) with cap height `size` (FreeCAD 26.3 and later).

        `font` is the full path of the font file. The handle is a construction line on the
        left edge of the text, from the baseline to the cap height. Sketch text has no
        justification: the handle sits half the text width to the left of cx, using the
        width / height ratio measured for this string, which is returned. Changing the
        string later needs a new ratio in the '<name>_left' constraint.
        """
        if not hasattr(self.sk, "setTextAndFont"):
            raise RuntimeError("sketch text needs FreeCAD 26.3 or later")
        h, x, y = self.v(size), self.v(cx), self.v(cy)
        first = self.sk.GeometryCount
        g = self.sk.addGeometry(Part.LineSegment(V(x, y - h / 2, 0), V(x, y + h / 2, 0)), True)
        i = self.sk.addConstraint(Sketcher.Constraint("Text", [g, 0], string, font, True))
        self.sk.setTextAndFont(i, string, font, True, False)  # this call creates the glyphs
        self.sk.recompute()
        glyphs = [geo.toShape().BoundBox for n, geo in enumerate(self.sk.Geometry)
                  if n > first and not self.sk.getConstruction(n)]
        if not glyphs:
            raise RuntimeError(f"no geometry generated for the text {string!r}")
        ratio = round((max(b.XMax for b in glyphs) - min(b.XMin for b in glyphs)) / h, 4)
        # Named constraints go after setTextAndFont, which reorders the constraint list.
        self._con(Sketcher.Constraint("Vertical", g), None, f"{name}_vertical")
        self._con(Sketcher.Constraint("DistanceY", g, 1, g, 2, h), size, f"{name}_height")
        self._con(Sketcher.Constraint("DistanceX", ROOT, 1, g, 1, x - ratio * h / 2),
                  f"({cx}) - {ratio} * ({size}) / 2", f"{name}_left")
        self._con(Sketcher.Constraint("DistanceY", ROOT, 1, g, 1, y - h / 2),
                  f"({cy}) - ({size}) / 2", f"{name}_baseline")
        return ratio


# --------------------------------------------------------------------------- layout sketches

DIMENSIONS = ("Distance", "DistanceX", "DistanceY", "Radius", "Diameter", "Angle")


def edge_by_geometry(obj, spec, tol=1e-4):
    """Name of the edge of obj at a given position, e.g. 'Edge12'.

    spec: (x1, y1, x2, y2) for a line, (cx, cy, r) for a circle or an arc, in the XY plane.
    Sketch edges are numbered by wire, not by geometry index, so positions are the safe way.
    """
    hits = []
    for n, e in enumerate(obj.Shape.Edges, 1):
        centre = getattr(e.Curve, "Center", None)
        if len(spec) == 3 and centre is not None:
            d = abs(centre.x - spec[0]) + abs(centre.y - spec[1]) + abs(e.Curve.Radius - spec[2])
        elif len(spec) == 4 and centre is None:
            p, q = e.Vertexes[0].Point, e.Vertexes[-1].Point
            d = min(abs(a.x - spec[0]) + abs(a.y - spec[1]) + abs(b.x - spec[2]) + abs(b.y - spec[3])
                    for a, b in ((p, q), (q, p)))
        else:
            continue
        if d < tol:
            hits.append(f"Edge{n}")
    if len(hits) != 1:
        raise RuntimeError(f"{obj.Name}: {len(hits)} edges at {spec}")
    return hits[0]


def add_external(sketch, source, specs):
    """Add edges of source (a sketch or binder of the same body) as external geometry.

    specs: {key: spec of edge_by_geometry}. Returns {key: geometry id for constraints}.
    """
    ids = {}
    for key, spec in specs.items():
        ids[key] = -(len(sketch.ExternalGeo) + 1)
        sketch.addExternal(source.Name, edge_by_geometry(source, spec))
    return ids


def place_dimensions(sketch, places=None, hide=(), inside=False):
    """Lay out the dimension labels and hide the other constraints in the virtual space.

    Without places every named dimension gets a position chosen to avoid overlaps
    (fclabels.auto_places; inside=True keeps the labels next to what they measure, for a
    section made of many thin blocks). Returns the pairs of labels that still overlap.

    places: {constraint name: (a, b)} to set them by hand; hide: named dimensions to leave in
    the virtual space. DistanceX: a = y of the dimension line, b = shift of the text along it;
    DistanceY: a = x of the line, b = shift; Distance: a = offset from the points, b = shift;
    Radius and Diameter: a = angle in degrees, b = distance of the text from the arc.
    """
    import math
    overlaps = []
    if places is None:
        import fclabels
        names = [c.Name for c in sketch.Constraints
                 if c.Name and c.Type in DIMENSIONS and c.Name not in hide]
        places, overlaps = fclabels.auto_places(sketch, names, inside)
    for i, c in enumerate(sketch.Constraints):
        if c.Name not in places:
            if c.Name and c.Type in DIMENSIONS and c.Name not in hide:
                raise ValueError(f"{sketch.Name}: no place for the dimension {c.Name}")
            sketch.setVirtualSpace(i, True)
            continue
        sketch.setVirtualSpace(i, False)
        a, b = places[c.Name]
        if c.Type in ("Radius", "Diameter"):
            sketch.setLabelPosition(i, math.radians(a))
            sketch.setLabelDistance(i, b)
            continue
        if c.SecondPos:
            end = sketch.getPoint(c.Second, c.SecondPos)
            a = {"DistanceX": a - end.y, "DistanceY": end.x - a}.get(c.Type, a)
        if c.Type in ("DistanceX", "DistanceY") and c.Value < 0:
            a, b = -a, -b                      # FreeCAD draws negative dimensions the other way round
        sketch.setLabelDistance(i, a)
        sketch.setLabelPosition(i, b)
    return overlaps


def require_constrained(*sketches):
    """Raise unless every sketch solves, is fully constrained and has no redundant constraint."""
    for s in sketches:
        status = s.solve()
        if status or not s.FullyConstrained or s.RedundantConstraints or s.ConflictingConstraints:
            raise RuntimeError(f"{s.Name}: solve {status}, fully constrained {s.FullyConstrained}, "
                               f"redundant {s.RedundantConstraints}, conflicting {s.ConflictingConstraints}")


# --------------------------------------------------------------------------- features

def pad(body, name, sketch, length_expr, reversed_=False, midplane=False, label=None):
    f = body.newObject("PartDesign::Pad", name)
    f.Label = label or name
    f.Profile = sketch
    f.Type = "Length"
    f.setExpression("Length", length_expr)
    f.Reversed = reversed_
    if midplane:
        f.SideType = "Symmetric"
    f.Refine = True
    return f


def pocket(body, name, sketch, length_expr=None, reversed_=False, midplane=False,
           through_all=False, taper_expr=None, label=None):
    f = body.newObject("PartDesign::Pocket", name)
    f.Label = label or name
    f.Profile = sketch
    if through_all:
        f.Type = "ThroughAll"
    else:
        f.Type = "Length"
        f.setExpression("Length", length_expr)
    f.Reversed = reversed_
    if midplane:
        f.SideType = "Symmetric"
    if taper_expr is not None:
        f.setExpression("TaperAngle", taper_expr)
    f.Refine = True
    return f


def origin_axis(body, role):
    """Origin axis of a body ('X_Axis', 'Y_Axis' or 'Z_Axis') as a pattern direction."""
    return ([f for f in body.Origin.OriginFeatures if f.Role == role][0], [""])


def linear_pattern(body, name, original, direction, offset_expr, count_expr, label=None,
                   direction2=None, offset2_expr=None, count2=1):
    """Linear pattern; pass direction2, offset2_expr and count2 (an int) for a grid."""
    f = body.newObject("PartDesign::LinearPattern", name)
    f.Label = label or name
    f.Originals = list(original) if isinstance(original, (list, tuple)) else [original]
    f.Direction = direction
    f.Mode = "Spacing"
    f.setExpression("Offset", offset_expr)
    f.setExpression("Occurrences", count_expr)
    if direction2 is not None:
        f.Direction2 = direction2
        f.Mode2 = "Spacing"
        f.setExpression("Offset2", offset2_expr)
        f.Occurrences2 = count2
        # -1 = use Offset2. The default 0.0 stacks the second-direction copies on the first
        # row without raising any error.
        f.Spacings2 = [-1.0] * (count2 - 1)
    f.Refine = True
    body.Tip = f  # newObject does not move the tip to transformed features
    return f


def show_only_tips(doc):
    """Body features hidden except the tip, sketches hidden (as the GUI does)."""
    for body in doc.findObjects("PartDesign::Body"):
        for o in body.Group:
            if o.isDerivedFrom("PartDesign::Feature") or o.isDerivedFrom("Sketcher::SketchObject"):
                o.Visibility = (o == body.Tip)


def remove_feature(doc, name):
    """Remove a body feature or sketch, relinking the next feature to its base."""
    o = doc.getObject(name)
    if o is None:
        return False
    body = o.getParentGeoFeatureGroup()
    if body is not None and body.isDerivedFrom("PartDesign::Body"):
        body.removeObject(o)
    doc.removeObject(name)
    return True


def set_constraint_expr(sketch, constraint_name, expr):
    """Rebind a named sketch constraint to a new expression."""
    names = [c.Name for c in sketch.Constraints]
    sketch.setExpression(f"Constraints[{names.index(constraint_name)}]", expr)


# --------------------------------------------------------------------------- documents

def external_readers(doc):
    """Objects of doc whose expressions read another document ('Doc#Object.Property').

    Returns {object name: sorted names of the other documents it is bound to}. An empty list
    means the expression is there but the document it reads is not loaded (file moved,
    renamed, or this document copied alone): FreeCAD then keeps the stored values and
    reports no error on the object.
    """
    readers = {}
    for o in doc.Objects:
        if any("#" in expr for _, expr in o.ExpressionEngine):
            readers[o.Name] = sorted({x.Document.Name for x in o.OutList
                                      if x.Document.Name != doc.Name})
    return readers


def refresh_external(doc):
    """Bring a document up to date with the documents its expressions read.

    A document saved before its master changed opens with the old values, looks up to date
    and ignores recompute(), forced or not: its reading objects have to be touched. Raises
    if a document it reads is not loaded. Returns the names of the objects touched.
    """
    readers = external_readers(doc)
    orphans = [name for name, docs in readers.items() if not docs]
    if orphans:
        raise RuntimeError(f"{doc.Name}: the document read by {', '.join(orphans)} is not loaded")
    for name in readers:
        doc.getObject(name).touch()
    doc.recompute()
    doc.recompute()
    return sorted(readers)


# --------------------------------------------------------------------------- checking

def global_shape(obj):
    """Copy of an object's shape in global coordinates (bodies inside an App::Part, links)."""
    s = obj.Shape.copy()
    s.Placement = obj.getGlobalPlacement()
    return s


def same_shape(old, new, tol=1e-6):
    """Compare two shapes: (True or False, text with the volumes added and removed)."""
    added, removed = new.cut(old).Volume, old.cut(new).Volume
    counts = [(len(x.Solids), len(x.Faces)) for x in (old, new)]
    same = new.isValid() and added < tol and removed < tol and counts[0] == counts[1]
    return same, (f"added {added:.3g} removed {removed:.3g} mm3, "
                  f"solids and faces {counts[0]} -> {counts[1]}")


SECTION_COLOURS = ("#d04010", "#5040c0", "#208040", "#707070", "#b08000", "#a02080", "#2080b0")


def section_svg(shapes, axis, offset, path, scale=30, window=None):
    """Draw the section of several shapes by the plane `axis` = `offset` as an SVG file.

    shapes: {label: shape}, all in the same coordinates (see global_shape). axis: 'X', 'Y'
    or 'Z'. The drawing shows the other two axes (X: Y right, Z up; Y: X right, Z up;
    Z: X right, Y up) on a 1 mm grid labelled every 5 mm, one colour per shape, with a
    legend. window: (hmin, hmax, vmin, vmax) in mm; default: the extent of the sections.
    Works headless. Returns {label: number of outlines drawn}.
    """
    import math
    normal, i, j = {"X": (V(1, 0, 0), 1, 2), "Y": (V(0, 1, 0), 0, 2),
                    "Z": (V(0, 0, 1), 0, 1)}[axis.upper()]
    outlines = {}
    for label, shape in shapes.items():
        outlines[label] = [[(p[i], p[j]) for p in w.discretize(Deflection=0.02)]
                           for w in shape.slice(normal, offset)]
    pts = [p for ws in outlines.values() for w in ws for p in w]
    if window is None:
        if not pts:
            raise ValueError("the plane cuts none of the shapes")
        window = (min(p[0] for p in pts) - 1, max(p[0] for p in pts) + 1,
                  min(p[1] for p in pts) - 1, max(p[1] for p in pts) + 1)
    h0, h1, v0, v1 = window
    top = 18 * (len(shapes) + 1)  # room for the legend
    width, height = (h1 - h0) * scale, (v1 - v0) * scale + top
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height:.0f}" '
           f'style="background:#fff" font-family="sans-serif" font-size="11">']
    for k in range(math.ceil(h0), math.floor(h1) + 1):
        x = (k - h0) * scale
        out.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{height:.0f}" stroke="#999" '
                   f'stroke-width="{0.8 if k % 5 == 0 else 0.25}"/>')
        if k % 5 == 0:
            out.append(f'<text x="{x + 2:.1f}" y="{top + 11}" fill="#555">{k}</text>')
    for k in range(math.ceil(v0), math.floor(v1) + 1):
        y = height - (k - v0) * scale
        out.append(f'<line x1="0" y1="{y:.1f}" x2="{width:.0f}" y2="{y:.1f}" stroke="#999" '
                   f'stroke-width="{0.8 if k % 5 == 0 else 0.25}"/>')
        if k % 5 == 0:
            out.append(f'<text x="2" y="{y - 2:.1f}" fill="#555">{k}</text>')
    for n, (label, wires) in enumerate(outlines.items()):
        c = SECTION_COLOURS[n % len(SECTION_COLOURS)]
        for w in wires:
            poly = " ".join(f"{(a - h0) * scale:.1f},{height - (b - v0) * scale:.1f}"
                            for a, b in w)
            out.append(f'<polygon points="{poly}" fill="{c}" fill-opacity="0.3" stroke="{c}" '
                       f'stroke-width="1.2"/>')
        out.append(f'<rect x="4" y="{4 + 18 * n}" width="12" height="12" fill="{c}" '
                   f'fill-opacity="0.5" stroke="{c}"/>')
        out.append(f'<text x="22" y="{14 + 18 * n}" fill="#222">{label}</text>')
    out.append(f'<text x="22" y="{14 + 18 * len(shapes)}" fill="#555">section {axis.upper()} = '
               f'{offset:g} mm, grid 1 mm</text>')
    out.append("</svg>")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    return {label: len(wires) for label, wires in outlines.items()}


def off_layer_levels(shape, bed_z, layer_height, tolerance=1e-3):
    """Horizontal faces of an FDM part that do not fall on a layer boundary.

    Only for a part the project declares as FDM printed, with a stated layer height and bed
    face. The shape must have its print axis along Z, with the bed face at Z = bed_z
    (printing toward +Z or -Z). Returns the heights above the bed face, in mm, that are not
    multiples of layer_height: the slicer rounds those by up to half a layer.
    """
    levels = sorted({round(abs(f.BoundBox.ZMin - bed_z), 4) for f in shape.Faces
                     if f.BoundBox.ZLength < 1e-6})
    return [h for h in levels
            if abs(h / layer_height - round(h / layer_height)) * layer_height > tolerance]
