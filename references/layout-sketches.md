# Layout sketches: a model the user can change by hand

A model can be fully parametric and still impossible to edit: one enclosure had 83 free
parameters, 41 of them used once or twice, and sketches with 36-43 expressions that placed every
point from the origin. Rebuilt as below, with identical geometry, it had 12 parameters and no
sketch feature with more than five visible dimensions of its own.

## Structure

- **Layout sketches at the document root** (in an `App::DocumentObjectGroup`), drawn like a
  technical drawing, with plain numbers as dimensions: double click and change. One per topic
  (case and board, keypad, display): a single sketch with 25 dimensions was unreadable, 10-15 is
  a practical limit.
- **A section sketch for the thicknesses**, standing beside the model, schematic in width. Depths
  that follow from others are reference dimensions (`setDriving(i, False)`): visible, and readable
  by expressions like the driving ones.
- **Bodies take shapes from the layouts** through a `SubShapeBinder`: directly as a profile when
  the contour is the same, or as external geometry of a body sketch that adds its own few
  dimensions (a clearance, a wall).
- **Where a number lives:** used by one sketch or feature, there, as a named dimension or plain
  property; shape and position shared by several parts, in a layout; a depth, in the section;
  fits and walls retouched after a print, in the VarSet, which stays around 10-15 entries.
- Anchor things to what they depend on. Plungers belong to the switches of the board, not to the
  size of the key caps; a rib near a screw belongs to the screw, not to a corner radius.

## Constraining as a person would

- Dimension one item and make the others `Equal`; centre with `Symmetric` (about an axis line, or
  two opposite corners about a point); align with `Horizontal` / `Vertical` between points.
- A parallel contour with rounded corners: two opposite corner arcs `Coincident` with the centres
  of the reference arcs, plus one distance.
- An L or a relief: coincident with the geometry it continues, plus its own one or two sizes.
- Offsets from external geometry: use signed `DistanceX` / `DistanceY` between points. Plain
  `Distance` and `Equal` on a short segment have no side: when the reference moved past the
  point, the sketch flipped without an error.
- Dimension from a point that stays still, and prefer long distances: a short `Distance` between
  two points that both move can change side. For a part centred in a pocket, make both symmetric
  about the same centre and dimension their full widths.
- Tangent chains can also flip when what they follow moves far. Where that matters, place the
  centres of the fillets with signed distances.
- The same gap on several sides: one visible dimension, the others bound to it with the
  expression `.Constraints.Name`.

## Legibility

Overlapping labels make a correct sketch useless. `sketchshots.py` shows a sketch as the user
sees it.

- Place each label (`setLabelDistance`, `setLabelPosition`), short names, small dimensions with
  the text shifted off the line.
- Move unnamed constraints to the virtual space (`setVirtualSpace(i, True)`), so that only the
  dimensions show. Tell the user: the sketcher button that switches the virtual space shows them.
- `fclib.place_dimensions(sketch)` does both, choosing the positions by itself and returning the
  labels that still overlap; pass `places` to set them by hand.
- The view of an open sketch includes its origin: a section drawn far from it looks tiny. Bring the
  origin near with an expression on `AttachmentOffset.Base.x` / `.y`; the same trick puts a sketch
  axis on a face such as the PCB back, so that dimensions start from there.

## Converting an existing model without changing the geometry

1. Work on a copy; keep the original as the reference for comparison.
2. Create the layouts with the current values. Bind the old parameters to them
   (`Params.setExpression("Width", "CaseLayout.Constraints.Width")`): sketches not converted yet
   keep working, and there is never a second source.
3. Convert one group at a time. Re-constrain sketches in place where possible, so later features
   keep their references; `fclib.same_shape` on every body after each group.
4. Replace references to numbered faces and edges of features with sketches on origin planes that
   use external geometry from other sketches.
5. Remove the parameters no expression reads any more.
6. Change every visible dimension up, down and by a large step, look for errors and wrong solid
   counts, put it back and compare with the original. Where the old model has the same parameter,
   compare the two after the same change: differences are either intended or a flipped sketch.
   Reopen both files for each case: a model broken by one change may not recover.
