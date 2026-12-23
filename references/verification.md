# Verification

Pick the checks that fit the change: a small tweak needs a valid solid and a measurement of
what changed; moving or reshaping parts calls for the interference and assembly-path checks too.
Report numbers, not impressions. Headless checks should write their report to a file
(`freecadcmd` stdout is unreliable). If the checks grow into a reusable `verify.py` for the
project, ask the user whether to track it in git.

## 1. Bodies

For each printed body: `shape.isValid()`, number of solids (1, or the expected count for
multi-island bodies such as separate light pipes), volume, bounding box. A volume that does not
change after an edit that should change it means the feature is not in the body (check `Tip`).

## 2. Printed parts against each other

`a.common(b).Volume < 1e-3` for every pair. Parts printed together in two materials must touch
without overlapping.

## 3. Interference with reference parts

Load the reference document (or follow the `App::Link`), take every `Part::Feature` with its
global placement plus the link placement, skip pairs whose bounding boxes do not intersect,
report `common().Volume` above tolerance with the part label.

## 4. Assembly path

State how each part goes in (for example the PCB enters the upturned lid along Z). Then:
- inside the inserted part's outline, no material of the receiving part may sit on its path:
  intersect the receiving part with a prism of the **real outline** (with its corner radii;
  a plain bounding box gave false positives in tight corners) extended along the path;
- parts that stick out of the outline (connector sleeves through slots) are swept along the path
  in small steps (0.5 mm) and intersected at each step.

## 5. Feature integrity

Cuts added later can reach features that were fine before. For bosses, standoffs and columns
compute the expected volume (cylinder minus pilot hole) and compare with
`Part.makeCylinder(...).common(body).Volume`; flag "DAMAGED" on mismatch.

## 6. Clearances

For each printed body, the five closest reference parts with `distToShape`; compare with the
intended gaps (button caps, LEDs, connector sleeves). Contacts at 0 must be intentional
(clamping columns, standoffs).

## Changing dimensions

When a model is meant to be changed by hand, or an edit touched constraints that others depend on,
`trydims.py` changes dimensions and puts them back. After a partial edit the dimensions involved
are enough. Large steps show what small ones miss: a sketch flips only when a reference moves
further than the gap it is dimensioned with. A failure may be a real limit of the shape: note it in
the description of the sketch if the user could run into it.

It does not see a wrong shape that is still valid. When something moved, measure that it went where
it should; with an earlier version at hand, the same change in both and `fclib.same_shape` tell.

## Visual check

Render a few views from the GUI (isometric, front, rear, a part alone) with `saveImage` and look
at them before reporting: they catch wrong directions and missing features that numbers miss.

### Sections from the real geometry

A dimensioned section shows fits, gaps and wall thicknesses at a glance, and it needs no GUI.
`fclib.section_svg({label: shape, ...}, "Y", 18.0, path, scale=60, window=(...))` cuts the
shapes with a plane, draws the outlines on a 1 mm grid with a legend and returns how many
outlines each shape gave (0 means the plane misses it). Pass shapes in the same coordinates:
`fclib.global_shape(obj)` for bodies inside an `App::Part` or placed bodies.

- Cut through the feature in question (a key centre, a screw axis) and zoom with `window`.
- Convert to PNG to look at it: `qlmanage -t -s 1600 -o <dir> file.svg` on macOS (writes
  `file.svg.png`), `rsvg-convert` elsewhere.
- Read the drawing against the intended dimensions, then confirm the ones that matter with a
  measurement (`Part.makeLine(...).common(shape)`): the drawing finds the surprises, the numbers
  go in the report.
- The same drawing is a good way to show the user a design before they open the file.

## Dimension checks for a specific edit

Measure the thing the edit was about on the test copy: a chamfer's diameter at several depths, a
wall thickness behind a recess, the number of slots on each wall (count gaps along a line), the
position of a moved part. Only then apply the edit to the real file.
