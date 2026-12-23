# Native tools by modelling problem

Names and options checked in FreeCAD 26.3. For known limits see
[pitfalls.md](pitfalls.md), especially for patterns, sketch text and binders.

## Sketches and layout

- Select individual closed regions of a layout sketch → `MakeInternals`
- Project an edge or intersect the sketch plane → `addExternal`, projection or intersection
- Use an external edge directly in the profile → defining external geometry
- Copy geometry and constraints from another sketch → `carbonCopy`
- Measure a solved distance for use elsewhere → reference dimension, `setDriving`
- Temporarily disable a constraint → `setActive`
- Move a sketch relative to its support → `AttachmentOffset`
- Keep lettering editable inside a sketch → Text constraint, `setTextAndFont` (experimental)

## Repeating features in a body

- Irregular positions from sketch vertices → `PointPattern.PointObject`
- Copies along a curve, optionally tangent → `PathPattern`, `Align`
- Leave space at either end of a path → `PathPattern.StartOffset`, `EndOffset`
- Single bolt circle or angular sector → `PolarPattern`
- Concentric rings of vents → `CircularPattern`, `RadialDistance`, `TangentialDistance`
- Rows and columns in one feature → `LinearPattern.Direction2`
- Unequal gaps along a row → `LinearPattern.Spacings`
- Omit grid cells by row and column index → `LinearPattern.SuppressedPositions`
- Combine a mirror and a pattern → `MultiTransform`
- Repeat the entire shape instead of selected features → `TransformMode` (Whole shape)

## Extrusions, holes and cuts

- Start a Pad, Pocket or Hole off the sketch plane → `StartType` with `StartOffset` or `StartReference`
- Different depths on either side → Pad or Pocket, `SideType` (Two sides), `Length2`
- End at a changing boundary → `UpToFirst`, `UpToFace` or `UpToShape`
- Extrude obliquely → `UseCustomVector`, `Direction`
- Taper walls as part of the extrusion → `TaperAngle`
- Keep only the overlap with a cutting tool → Pocket or Hole, `Operation` (Common)
- Recess a screw head → `Hole.HoleCutType` (Counterbore or Countersink)
- Account for the tip of a blind drill → `Hole.DrillPoint`, `DrillForDepth`
- Show a thread or generate its geometry → `Hole.CosmeticThread`, `ModelThread`

## Walls, edges and changing sections

- Hollow a solid inward → `Thickness`, `Reversed`
- Slope existing faces about a fixed plane → `Draft.NeutralPlane`
- Asymmetric bevel → `ChamferType` (Two distances or Distance and Angle)
- Remove unwanted detail parametrically → `PartDesign::Defeaturing`
- Transition between profiles → `AdditiveLoft` or `SubtractiveLoft`
- Sweep a ridge or groove along a path → `AdditivePipe` or `SubtractivePipe`
- Control sweep orientation with a second path → `AuxiliarySpine`
- Change section along a sweep → `Transformation` (Multisection), `Sections`
- Cut a helical groove → `SubtractiveHelix`

## Independent shapes and surfaces

- Parallel outline or strip around a contour → `Part::Offset2D`, `Fill`
- Find the intersection curves of two shapes → `Part::Section`
- Project geometry onto a curved face → `Part::ProjectOnSurface`
- Span two curves with a surface → `Part::RuledSurface`
- Scale differently along each axis → `Part::Scale`, disable `Uniform`
- Group shapes without fusing them → `Part::Compound`

## Parameters and expressions

- Signed adjustment shared across features → VarSet `App::PropertyDistance`
- Choose among named variants → VarSet `App::PropertyEnumeration`
- Drive a feature from a sketch dimension → named entry in `Sketch.Constraints`
- Count whole pitches that fit and find leftover space → `floor`, `mod`
- Bound a derived dimension → `min`, `max`
- Switch dimensions at a threshold → conditional expression `? :`
- Derive diagonal length and direction from offsets → `hypot`, `atan2`

## Reusing parts and references

- Place another instance of a component → `App::Link`, `LinkPlacement`
- Arrange linked components at points or along a path → `Part::LinkArrayPoint`, `Part::LinkArrayPath`
- Start several body variants from one solid → `Body.BaseFeature`
- Reference selected geometry from another body → `SubShapeBinder.Support`
- Add clearance around a referenced outline → `SubShapeBinder.Offset`
- Share dimensions or sketch geometry across files → cross-document expressions or binders, see [multi-document.md](multi-document.md)
