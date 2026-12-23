# Projects split over several documents

When a part gets its own document (a keypad next to its enclosure), some parameters belong to
both: the stack heights, a pitch, the outline they share. Decide who owns them and in which
direction the documents depend on each other before writing the first expression. Behaviour
below verified on FreeCAD 26.3.

## Choosing

Discuss the choice with the user: it shapes how they open and edit the project.

1. **One-way dependency** — the usual choice. One document owns the interface parameters (the
   master: normally the enclosure, or whatever the other parts are built around). The others
   read them with cross-document expressions. The master never links a body of a dependent and
   never reads its parameters. The view of everything together goes in a separate assembly
   document that links bodies from all of them; opened alone, it loads the others by itself.
2. **Duplicated parameters** — for a handful of stable values (about ten), or when a document
   must open on its own (sent to someone, archived alone). Copy them into a VarSet group named
   after the source ("Case interface"), say in each description which parameter of which
   document it mirrors, and compare the two sets in the verification step.
3. **Shared parameter document** — for many values that change often, or three or more
   documents with no natural owner. A document holding only a VarSet, read by all the others,
   which can then link each other in one direction. Put only real interface dimensions in it,
   or every local change touches the common file.

Do not let two documents depend on each other (A reads B's parameters while B links a body of
A). The objects still recompute and both files save, which hides the problem, but
`Document.getDependentDocuments()` raises "The graph must be a DAG" in both documents.

## Writing the references

- Syntax: `<<Label>>#Params.Depth`, where the label is the file name without extension, or
  `Name#Params.Depth` with the internal name (the file name with every character that is not a
  letter, digit or underscore turned into `_`). The `Name` form needs the reading document to
  be saved first ("Owner document not saved"), and a document created in the session keeps its
  temporary name until it is reopened: build with the `<<Label>>` form.
- An expression can read a sketch dimension or a feature property as well as a parameter:
  `<<Label>>#CaseLayout.Constraints.Width`, `<<Label>>#Pilots.Length`.
- Keep every cross-document expression in one place: a group of the dependent's own VarSet,
  each property bound to the master's. The features use the local `Params.X` only. There is
  then one object to touch after a change, the dependence is visible in one list, and going
  back to duplicated values means removing those expressions.
- FreeCAD finds the other document through its file name **relative to the reading document's
  folder**, not through its name. Keep the documents of a project in one folder.

### Using the sketches of another document

A `SubShapeBinder` with a sketch of the master as `Support` (`Relative = False`,
`MakeFace = False`) gives its lines as external geometry: a battery tray is then dimensioned from
the battery drawn in the case, with no numbers to copy. Expressions remain useful for depths.

The binder notices that the master changed when it loads it, but **not if the master is already
open**. An expression that reads the local VarSet, for example the height of the board on
`Placement.Base.z`, makes it follow whenever `Params` is touched (`fclib.refresh_external`).

## What opening and saving do

- Opening a dependent loads its master automatically, but **partially**: only the objects it
  reads. A partially loaded document cannot be saved ("Partial loaded document ... cannot be
  saved", on the console only). To change a master parameter, open the master first.
- **A dependent does not notice that its master changed.** Saved before the change, it opens
  with the old values, every object "Up-to-date", and `recompute()` does nothing, forced or
  not. Touch the object holding the expressions, recompute, save:
  `fclib.refresh_external(doc)`.
- **A missing master is silent.** If it was renamed, moved, or the dependent was copied alone,
  the dependent opens with its stored values and no error state; only the console says the
  file does not exist. `fclib.external_readers(doc)` shows an empty list for the objects left
  without their document and `refresh_external` raises. After renaming a master, rewrite the
  expressions.
- Changing a parameter while both documents are open: recomputing the reading document updates
  it, and recomputing a document that links a body of another recomputes that body too.

## Working on copies

- Copy the whole folder: the copies read each other, not the originals.
- A trial copy of one dependent goes next to the original, under another name: it reads the real
  master. `fcedit.py` works this way and leaves the master file untouched.
- A dependent copied alone to another folder is orphaned (see above).

## After changing an interface parameter

Save the master; then, for each dependent: open the master, open the dependent,
`fclib.refresh_external`, run the checks that the parameter affects, save. Tell the user which
documents were refreshed and which were not.
