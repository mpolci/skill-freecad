---
name: freecad-parametric
description: Create, modify, check and export parametric FreeCAD models (.FCStd). Use it whenever the user works on a FreeCAD model or a 3D-printed part designed in FreeCAD, including enclosures and STL export for slicers.
---

# FreeCAD parametric workflow

The .FCStd belongs to the user as much as to you: they open it, move things, recolour bodies,
tweak parameters. Scripted changes have to start from the file as it is now and leave their work
in place. Everything else here is advice that worked, to be adapted to the project.

## What matters most

- **Modify the existing document, never regenerate it.** A script may create a file once; after
  that, change it where it stands, or the user's manual edits are lost.
- **Keep GUI styles.** `freecadcmd` saves without `GuiDocument.xml` and drops colours,
  transparency and visibility; apply headless edits through `scripts/fcedit.py`, which puts it
  back.
- **Ask the user to save and close the document in FreeCAD before an edit.** FreeCAD keeps no
  lock: a later save from their open copy would overwrite yours.
- **Read the current state first.** Parameters may have changed since your last edit; reason and
  report from what the file contains now.
- **Try non-trivial edits on a copy and measure before touching the real file.** Put the copy
  next to the original so relative links keep resolving.
- **Check the result and say what was not checked.** Scale the check to the change: a valid solid
  and the dimension you touched for a small tweak, interferences and assembly path when parts
  move.
- **Stay simple.** If an approach turns into reverse engineering, stop and offer the simple
  alternative.

## Tools

Find FreeCAD and its version (`/Applications/FreeCAD.app` on macOS:
`Contents/Resources/bin/freecadcmd` headless, `Contents/MacOS/FreeCAD` with GUI) and probe the
API before relying on property names; enumerations change between versions
(`references/pitfalls.md` has a probe snippet). Headless stdout is often lost: write results to a
file and read it.

The scripts in this skill's `scripts/` folder are meant to be used from here. They are tools to
pick from when they help, not steps to follow: a small edit may need only `fcedit.py`.

| Script | Role |
|---|---|
| `fcedit.py` | `python3 <skill>/scripts/fcedit.py [--dry-run] model.FCStd edit.py` runs `edit.py` in `freecadcmd` with `App`, `doc`, `Params` (the VarSet, if any) and `fclib` defined, refuses to save on new recompute errors, restores the GUI styles, gives new PartDesign features the style of their base feature, keeps a backup in `backup/` next to the document |
| `fcrun.py` | Runs inside `freecadcmd` for `fcedit.py` |
| `fclib.py` | Helpers: VarSet properties, sketches on origin planes with an expression offset, constrained circles / rectangles / rounded rectangles / slots with expression dimensions, centred sketch text, pad, pocket (taper, symmetric, through all), linear pattern in one or two directions, safe feature removal, rebinding a named constraint, refreshing a document that reads parameters from another one; external geometry picked by position, dimension labels placed automatically or by hand (`place_dimensions`, with `fclabels.py`); for checks: comparison of two shapes, shapes in global coordinates, section drawings as SVG, layer-grid check for FDM parts |
| `trydims.py` | `python3 <skill>/scripts/trydims.py model.FCStd [Sketch.Dimension ...]` changes dimensions up and down on temporary copies and reports errors, flipped sketches and bodies that break. Name the ones an edit touched to keep it short; without names it tries them all, minutes for a large model |
| `sketchshots.py` | `python3 <skill>/scripts/sketchshots.py model.FCStd Sketch ... --out DIR [--zoom]` saves pictures of sketches open for editing, with their dimensions; a FreeCAD window opens for a few seconds |

Copy them into the project only when they need project-specific changes. Write one-off scripts
in the scratchpad. When a script is meant to stay with the project (a custom `verify.py`, an
export or build script, a customised helper), ask the user whether they want it tracked in git.

## Modelling advice

When choosing how to model something, scan the relevant section of
[`references/capabilities.md`](references/capabilities.md) for native tools that could simplify
editing in the GUI. Skip this for routine edits. For unfamiliar features, explore locally with
`doc.supportedTypes()`, `PropertiesList` and `getDocumentationOfProperty(name)`. Vary a relevant
dimension on a copy and measure whether the result still meets the design intent. Look online
only for specific unresolved questions or when asked.

For a new model prefer the Part Design workbench (Body, sketches, pad / pocket / pattern
features): the feature history stays readable and editable by the user in the GUI. When
possible keep existing models in the workbench they were built with, but mix workbenches when it
makes the job simpler. These choices
kept models easy to change;
use them where they help:

- Built for a person to change: they open a sketch and need to see how big things are. A few
  layout sketches with plain-number dimensions, a section sketch for the thicknesses, and bodies
  that take their shapes from them (`references/layout-sketches.md`).
- A small VarSet (`Params`), only for values shared by several features that the user retouches,
  such as fits and wall thicknesses. A value used in one place stays there, as a named dimension
  of its sketch or a property of its feature: a table of 80 parameters is as hard to edit as no
  parameters. Documented properties, `PropertyDistance` for signed values, descriptive names
  (never a unit symbol such as `W` or `V`).
- Sketches constrained the way a designer dimensions them: sizes, gaps, equality, symmetry,
  alignment and one anchor that carries the design intent. Not a position from the origin for
  every point, which solves just as well but hides the intent and repeats the same arithmetic in
  many expressions. Named dimensions, labels that do not overlap.
- Sketches attached to origin planes, not to faces of features; one Body per printed part or
  material.
- A coordinate frame that makes parameters readable.
- Reference geometry (a PCB, purchased parts) in its own document, linked with `App::Link`.
- A project split over several documents: one document owns the shared parameters and the
  others read them, never both ways; agree the layout with the user
  (`references/multi-document.md`).
- A first build run in GUI mode, so default colours are stored with the file.
- Labels as text inside a sketch (FreeCAD 26.3 and later) rather than Draft ShapeString objects,
  so the model stays in Part Design.
- Several parts that differ in a detail (keys with different labels): one common body modelled
  on the origin, and one Body per part with `BaseFeature` set to it, a `Placement` bound to
  expressions and its own features.

Read `references/pitfalls.md` before writing a non-trivial edit: plane normals, taper sign,
pattern tips and spacings, through-all pockets, edge numbering, sketch text and recompute order all
caused real failures.

## Learning from projects

Preserve manual edits even when they look like shortcuts. Judge manual and scripted approaches
alike by how clearly they express intent, how easily the user can edit them and how well they
survive expected changes.

Only suggest a skill change when a real project demonstrates a benefit likely to carry over to
others. In the final report, briefly give the improvement, what you verified, relevant limits
and where it belongs. Consider simplifying or retiring outdated advice. Wait for the user's
approval before changing the skill. Leave speculative ideas out of the report and the skill.

When asked to update the skill for a new FreeCAD version, review the
[release notes](https://www.freecad.org/releases/) since the version in the index. Check
relevant changes locally and flag obsolete workarounds. Update the version in the index and
keep each entry to one problem and its verified native tools. Reserve recommendations for
techniques proven in real projects.

## Documenting a model

The model is the documentation of its dimensions. Put what explains one parameter (meaning,
origin of the value, limits) in its VarSet description, or in the description (`Label2`) of the
sketch or feature that holds it, and update it when the value changes.

A README next to the model is for someone who has to print, assemble or change the part, and says
what they cannot see by opening it:

- what the parts are, with a picture, which bodies to print and what to buy;
- print settings and orientation, where they matter;
- assembly order and the steps that can go wrong;
- constraints from outside the model: antenna keepout, fragile parts, match with the PCB;
- why it is built this way: one line per design choice or lesson from a print;
- what is still to be verified.

Leave out coordinates, formulas, sketch and feature names, and any dimension that can be read in
the model: they repeat it in prose, go stale at the first edit and bury the rest. A number belongs
there when the reader needs it without the model (a screw to buy, the angle for inserting a glass)
or when it is the limit to respect.

After an edit, update the README only if one of those points changed. Rewrite the passage instead
of adding to it: drop superseded values and closed items, and keep from an earlier version only the
lesson. Do not log the edit there; the numbers of a check go in the report to the user. If it grows
past two or three pages, it is probably describing the model again.

## References

- `references/layout-sketches.md` — structuring a model so that the user can edit it by hand, and
  converting an existing one without changing its geometry.
- `references/pitfalls.md` — FreeCAD behaviours that broke edits, with fixes.
- `references/verification.md` — checks and measuring tricks (interference, assembly path,
  feature integrity, clearances, rendered views, section drawings).
- `references/multi-document.md` — parameters shared between documents: who owns them,
  cross-document expressions, what goes stale or missing without a warning.
- `references/kicad.md` — PCB reference from a KiCad STEP, placeholders, reading the board.
- `references/printing.md` — STL export for printing, the layer-grid criterion for parts
  declared as FDM printed, Bambu Studio notes.
- `references/enclosure-design.md` — examples of choices from a printed PCB enclosure, starting
  points rather than rules.
