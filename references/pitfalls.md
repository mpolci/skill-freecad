# FreeCAD pitfalls met in practice

Verified on FreeCAD 26.3 (1.x API). Re-check enumerations on other versions with the probe below.

## Probe the API

```python
import FreeCAD as App
d = App.newDocument("probe")
b = d.addObject("PartDesign::Body", "Body")
for f in b.Origin.OriginFeatures:
    if f.TypeId == "App::Plane":
        print(f.Role, f.Placement.Rotation.multVec(App.Vector(0, 0, 1)))
for t in ("PartDesign::Pad", "PartDesign::Pocket", "PartDesign::LinearPattern"):
    o = b.newObject(t, "F")
    for p in ("Type", "Mode", "SideType"):
        if p in o.PropertiesList and o.getTypeIdOfProperty(p) == "App::PropertyEnumeration":
            print(t, p, o.getEnumerationsOfProperty(p))
```

## Saving and styles

- `freecadcmd` saves only `Document.xml` and shapes: **`GuiDocument.xml` is dropped**, with all
  colours, transparency, display modes, visibility and camera. Use `fcedit.py`.
- When re-injecting it, **archive order matters**. FreeCAD reads the zip sequentially in the
  order files are registered: App files, then `GuiDocument.xml`, then the GUI blobs
  (`ShapeAppearance*`, `LineColorArray*`...) in the order `GuiDocument.xml` references them.
  Writing entries alphabetically silently lost colours.
- Objects created headless have no view provider; on load FreeCAD gives defaults (grey). The GUI
  commands copy the base feature's style to a new feature: `fcedit.py` does the same by cloning
  the base feature's `<ViewProvider>` element (and its blobs under new names).
- Visibility lives in both files; the GUI one wins on load. Patch it in `GuiDocument.xml` for
  objects whose visibility the edit changed (old tip hidden, new tip shown).

## Running scripts

- `freecadcmd file.py` or `-c "exec(...)"`: stdout is frequently invisible; write to a file.
- GUI scripting (`FreeCAD script.py`) starts a separate instance even if FreeCAD is open; end
  with `os._exit(0)` inside `try/except` that prints the traceback, or the window stays open and
  the command hangs.
- `ImportGui.insert` keeps STEP colours; `Import.insert` (headless) does not.
- Screenshots: `Gui.activeDocument().activeView()` then `viewIsometric()` / `viewFront()`,
  `Gui.SendMsgToActiveView("ViewFit")`, `Gui.updateGui()`, `saveImage(path, w, h, "White")`.
  `getCameraNode()` fails without pivy.

## PartDesign behaviour

- Origin planes: **XY** normal +Z; **XZ** sketch x→X, y→Z, normal **−Y** (a positive attachment
  offset moves the sketch toward −Y); **YZ** sketch x→Y, y→Z, normal +X.
- A Pad extrudes along the sketch normal, a Pocket against it; `Reversed` flips both.
- `Midplane` is deprecated: use `SideType = "Symmetric"`.
- **Pocket `TaperAngle` negative narrows with depth** (chamfers, countersinks, drafted recesses).
  Always measure the result. A Pad follows the same sign: negative narrows along the extrusion.
- `body.newObject("PartDesign::LinearPattern")` **does not move the Tip**: set `body.Tip` yourself,
  or the pattern is silently left out of the body's shape. Pass all `Originals` at creation.
- A pattern in two directions (`Direction2`, `Mode2`, `Offset2`, `Occurrences2`) also needs
  **`Spacings2 = [-1.0] * (Occurrences2 - 1)`**: −1 means "use `Offset2`", while the default 0.0
  stacks the copies of the second direction on the first row. No error is raised: count the
  solids or measure the second row. `fclib.linear_pattern` sets it.
- A pattern based on a feature created in the same edit can fail the first recompute with
  "Cannot transform invalid support shape"; a second recompute fixes it (`fcrun.py` retries).
- **`ThroughAll` pockets cut every feature in their path**, including internal bosses and
  standoffs that later come into range when a parameter changes. Prefer one pocket per wall,
  `Length = wall + margin`, symmetric about the wall mid-plane, and check feature integrity.
- **Fillets and chamfers lose their edges** ("Invalid edge link") when a change alters the topology
  around them, typically when a cut ends exactly on a vertex and then no longer does. More robust:
  make the fillet before the cuts that disturb it, or select faces instead of edges.
- `body.removeObject(f)` relinks the next feature's `BaseFeature`; then `doc.removeObject`.
  Removing and recreating keeps the name free for reuse within the same edit.
- **Parametric copies of a body with variations**: a new Body with `BaseFeature = other_body`
  starts from that body's shape and follows it. The shape is taken in the source body's local
  coordinates and then moved by the new body's `Placement`, which accepts expressions
  (`body.setExpression(".Placement.Base.x", "...")`). Model the common part once on the origin,
  hide it, and give each copy its own features (a label pocket, a different hole).

## Sketches and expressions

- Bind constraint values with `sketch.setExpression(f"Constraints[{i}]", expr)`; name
  constraints (`renameConstraint`) so later edits can find them by name.
- `DistanceX` / `DistanceY` from the root point (`-1, 1`) accept signed values: negative
  coordinates are fine.
- Rounded rectangle fully constrained: 4 lines + 4 arcs, endpoint-to-endpoint `Tangent` (3
  equations each), 2 Horizontal, 2 Vertical, 3 Equal, 1 Radius, 4 distances = 36 DOF.
- Rectilinear polygon by lengths: n lines, n `Coincident`, alternating `Horizontal` /
  `Vertical` leave n DOF (one coordinate per edge). Fill them with segment lengths
  (`Sketcher.Constraint("Distance", line, value)`), two anchor coordinates
  (`DistanceX(-1, 1, line, pos, x)`, `DistanceY(line, pos, -1, 1, y)` for a point at -y) and
  a position only where a length would need the same arithmetic. After the anchor, a closed
  outline takes the lengths of all its edges but one per direction: the last horizontal and
  the last vertical edge follow, and dimensioning them too is redundant.
- `fclib.SketchBuilder.rect` / `rounded_rect` follow this: corner position plus width and height
  (`name_w`, `name_h`), given with `w=` / `h=` or derived from the opposite corner. Sketches
  made by the earlier helpers used two corner positions (`name_p1_x`, `name_x1`...): read the
  constraint names of an existing sketch before rebinding them.
- Mirrored copy: a construction line (`addGeometry(line, True)`), `Vertical`, start point
  `PointOnObject` on the X axis (`-1`), `DistanceX` to the mirror plane and a fixed length (3
  DOF); then one `Sketcher.Constraint("Symmetric", g_left, pos, g_right, pos, axis)` (2
  equations) for every other vertex of the rectilinear copy: with its H/V constraints that fixes
  it. The copy follows every parameter of the original.
- Re-constraining an existing sketch: keep the geometry and its indices (delete constraints
  and their expressions, add the new ones, append construction lines at the end). The profile
  is then identical, and sketches attached to faces of later features keep their face names.
  Check: vertices before and after, symmetric difference of the body volume, and the same
  vertices as the old sketch after changing each parameter it uses.
- **Sketch edges are numbered by wire, not by geometry index**: `Edge20` is not the twentieth
  geometry. Pick edges by position (`fclib.edge_by_geometry`). Once stored, the reference follows
  its edge when other geometry is added to the sketch.
- **Plain `Distance` has no side**: a point 1 mm from an external line ends up on the other side when
  the line moves by more than that. Use `DistanceX` / `DistanceY` between points
  (`layout-sketches.md`).
- **An expression that gives NaN is silent** (the square root of a negative number, after some other
  value changed): the sketch keeps its old geometry and looks up to date. `c.Value != c.Value` on
  the constraints finds it; worth a look when something does not follow a change.
- `addConstraint` may move the geometry at once: read the distances you need before adding
  constraints that displace it.
- Reference dimensions (`setDriving(i, False)`) can be read by expressions and stay up to date.
- A constraint can follow another one of the same sketch: expression `.Constraints.Name`.
- Attachment offset by expression: `sk.setExpression(".AttachmentOffset.Base.z", expr)`.
- `obj.evalExpression("Params.X + 2 mm")` returns a Quantity: handy for initial geometry.

## SubShapeBinder

- It can be moved along Z with an expression on `Placement.Base.z` and used as a Pad or Pocket
  profile: a layout contour at any height without a tracing sketch.
- With `MakeFace`, contours inside another one are filled, not cut: bind outline and holes
  separately. For a binder used only as external geometry set `MakeFace = False`.
- A feature whose profile is replaced by a binder gets new edge names: pick again the edges of the
  chamfers and fillets built on it.

## Sketch text (26.3+)

Text inside a sketch keeps labels in Part Design, without Draft ShapeString objects.
`fclib.SketchBuilder.text` wraps the sequence below.

- Create it in two steps: a construction line as handle, then
  `i = sk.addConstraint(Sketcher.Constraint("Text", [line, 0], text, font_path, True))` and
  `sk.setTextAndFont(i, text, font_path, True, False)`. Without the second call the constraint
  exists but no geometry is generated. The form `Constraint("Text", line, ...)` is rejected.
- `font_path` is the full path of the font file. Check `hasattr(sk, "setTextAndFont")` and fall
  back to a Draft ShapeString on older versions.
- With `isHeight=True` the handle is the **left edge** of the text, from the baseline to the cap
  height: its length is the text height and the text runs to its right. Constrain the handle
  (Vertical, length, start point) and the text follows. With `isHeight=False` the handle is the
  baseline and its length is the text width.
- There is no justification. To centre a label, measure the text width per unit of height once
  and bind the handle start to `centre - ratio * size / 2`. The ratio belongs to that string and
  font: changing the text needs a new ratio.
- Calling `setTextAndFont` again moves the Text constraint to the end of the list: add the other
  constraints afterwards and find them by name, never by index.
- Pocket and Pad accept the sketch directly and keep letter counters open. A Pad gives one solid
  per glyph (multi-solid body).
- A SubShapeBinder of a text sketch in another body: reference it through its body,
  `Support = [(body, ("Sketch.",))]`, or the body placement is ignored; set `MakeFace = False`,
  or the counters come back as faces and a Pad fills them. Check that the padded volume equals
  the pocketed one.

## VarSet

- `vs.addProperty(type, name, group, doc)`; change doc later with `setDocumentationOfProperty`.
- **Never name a parameter like a unit** (`W`, `V`, `A`, `N`, `J`, `K`, `h`, `s`, `m`, `mm`...):
  the expression parser reads `Params.W` as a quantity in watts and fails. Use descriptive names
  (`Width`, `WallThickness`).
- Expression-bound properties are read-only in the GUI: good for derived values.
- Read back from `ExpressionEngine`, expressions inside the VarSet name siblings **without** the
  `Params.` prefix; regexes must accept both forms (`\b((?:Params\.)?)Name\b`).
- Remove a property only after every expression using it has been rebound or deleted.

## Links between documents

- `App::Link` to another document requires the owner document to be saved first ("Owner
  document not saved"): `saveAs`, then add the link, then save.
- The link path is stored relative: run edits on a copy in the same folder, not in /tmp.
- Expressions that read another document (`<<Label>>#Params.X`) load it partially, do not notice
  when it changes and stay silent when it is missing: see `multi-document.md`.

## Measuring

- Wall thickness, opening widths: `Part.makeLine(a, b).common(shape).Edges` and read the edge
  bounding boxes along the line.
- Sections: `shape.section(Part.makePlane(...))`.
- Clearances: `shape.distToShape(other)[0]`; overlaps: `a.common(b).Volume`.
- Global placement of imported STEP children: `s = o.Shape.copy(); s.Placement = o.getGlobalPlacement()`.
