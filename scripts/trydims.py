#!/usr/bin/env python3
"""Change the dimensions of a model one at a time, up and down, and report what breaks.

Usage:
    python3 <skill>/scripts/trydims.py model.FCStd [Object.Name ...] [--steps 5,30] [--jobs 4]

Without names it tries the dimensions a person can edit: named driving constraints outside the
virtual space, free VarSet parameters, plain lengths and radii of features. Name the ones an
edit touched (CaseLayout.Width Params.Wall Pad.Length) to keep it short: every dimension costs
two recomputes per step and direction. --steps are percentages (at least 0.05 mm).

Works on temporary copies of the folder, so links to other documents resolve and the model is
never written. For each change it reports recompute errors, sketches whose solution flipped or
became NaN, bodies with another number of solids or an invalid shape, and whether putting the
value back restores the bodies. Not every line is a defect: a step can ask for an impossible
shape, and a line may reverse for a good reason. It says nothing about a wrong but valid shape.
"""

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

FREECADCMD = os.environ.get("FREECADCMD", "/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd")


def worker(job):
    import FreeCAD as App
    dimensions = ("Distance", "DistanceX", "DistanceY", "Radius", "Diameter", "Angle")
    plain = {"PartDesign::Pad": "Length", "PartDesign::Pocket": "Length",
             "PartDesign::Fillet": "Radius", "PartDesign::Chamfer": "Size"}

    def load():
        for n in list(App.listDocuments()):
            App.closeDocument(n)
        d = App.openDocument(job["doc"])
        d.recompute()
        return d

    def is_sketch(o):
        return o.TypeId == "Sketcher::SketchObject"

    def editable(d):
        out = []
        for o in d.Objects:
            bound = [p.lstrip(".") for p, _ in o.ExpressionEngine]
            if is_sketch(o):
                out += [(o.Name, c.Name) for i, c in enumerate(o.Constraints)
                        if c.Name and c.Type in dimensions and c.Driving and not c.InVirtualSpace
                        and f"Constraints[{i}]" not in bound and f"Constraints.{c.Name}" not in bound]
            elif o.TypeId == "App::VarSet":
                out += [(o.Name, p) for p in o.PropertiesList
                        if o.getGroupOfProperty(p) not in ("", "Base") and p not in bound
                        and o.getTypeIdOfProperty(p) in ("App::PropertyLength", "App::PropertyDistance",
                                                         "App::PropertyAngle")]
            elif o.TypeId in plain and plain[o.TypeId] not in bound:
                if getattr(o, "Type", "Length") == "Length":
                    out.append((o.Name, plain[o.TypeId]))
        return out

    def get(d, n, p):
        o = d.getObject(n)
        return o.getDatum(p) if is_sketch(o) else getattr(o, p)

    def put(d, n, p, q):
        o = d.getObject(n)
        o.setDatum(p, q) if is_sketch(o) else setattr(o, p, q)

    def state(d):
        bodies = {b.Name: (len(b.Shape.Solids), b.Shape.Volume, b.Shape.isValid())
                  for b in d.findObjects("PartDesign::Body") if b.Shape.Solids}
        lines = {}
        for s in d.findObjects("Sketcher::SketchObject"):
            for i, g in enumerate(s.Geometry):
                if "Line" in g.TypeId and not s.getConstruction(i):
                    lines[s.Name, i] = g.EndPoint - g.StartPoint
        return bodies, lines

    def problems(d, ref):
        msg = [f"{o.Name}: {' '.join(o.getStatusString().split())}" for o in d.Objects
               if "Invalid" in o.State or "Error" in o.State]
        msg += [f"NaN in {s.Name}" for s in d.findObjects("Sketcher::SketchObject")
                if any(c.Value != c.Value for c in s.Constraints)]
        bodies, lines = state(d)
        for n, (solids, _, valid) in bodies.items():
            if n in ref[0] and solids != ref[0][n][0]:
                msg.append(f"{n}: solids {ref[0][n][0]} -> {solids}")
            if not valid:
                msg.append(f"{n}: invalid shape")
        flipped = sorted({k[0] for k, v in ref[1].items() if k in lines
                          and v.Length > 1e-3 and lines[k].Length > 1e-3 and v.dot(lines[k]) < 0})
        if flipped:
            msg.append("lines reversed in " + ", ".join(flipped))
        return msg, bodies

    d = load()
    ref = state(d)
    items = [tuple(n.split(".", 1)) for n in job["names"]] or editable(d)
    results = []
    for n, p in items[job["part"]::job["jobs"]]:
        rows = []
        try:
            q = get(d, n, p)
        except Exception as e:
            results.append((f"{n}.{p}", None, [f"not found: {e}"]))
            continue
        v, same = q.Value, True
        for percent in job["steps"]:
            for sign in (1, -1):
                new = v + sign * max(abs(v) * percent / 100, 0.05)
                if new <= 0 < v:
                    continue
                try:
                    put(d, n, p, App.Units.Quantity(new, q.Unit))
                    d.recompute()
                    msg, bodies = problems(d, ref)
                    same = same and all(abs(bodies[k][1] - ref[0][k][1]) < 1e-9 for k in ref[0] if k in bodies)
                except Exception as e:
                    msg = [f"refused: {e}"]
                try:
                    put(d, n, p, App.Units.Quantity(v, q.Unit))
                    d.recompute()
                    back, bodies = problems(d, ref)
                    back += [f"{k}: volume off by {bodies[k][1] - ref[0][k][1]:.2g}" for k in ref[0]
                             if k in bodies and abs(bodies[k][1] - ref[0][k][1]) > 1e-3]
                except Exception as e:
                    back = [f"refused: {e}"]
                if back:
                    msg.append("not restored: " + "; ".join(back))
                    d = load()
                if msg:
                    rows.append(f"{new:.4g}: " + "; ".join(msg))
        if same and not rows:
            rows.append("(volume of the bodies unchanged: it moves something, or does nothing)")
        results.append((f"{n}.{p}", v, rows))
    json.dump(results, open(job["out"], "w"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("doc")
    ap.add_argument("names", nargs="*")
    ap.add_argument("--steps", default="5,30")
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    doc = os.path.abspath(a.doc)
    jobs = max(1, min(a.jobs, len(a.names) or a.jobs))
    with tempfile.TemporaryDirectory() as tmp:
        running = []
        for i in range(jobs):
            folder = os.path.join(tmp, str(i))
            os.makedirs(folder)
            for f in glob.glob(os.path.join(os.path.dirname(doc), "*.FCStd")):
                shutil.copy2(f, folder)
            job = {"doc": os.path.join(folder, os.path.basename(doc)), "names": a.names, "part": i,
                   "jobs": jobs, "steps": [float(s) for s in a.steps.split(",")],
                   "out": os.path.join(folder, "out.json")}
            env = dict(os.environ, TRYDIMS_JOB=json.dumps(job), PYTHONUTF8="1")
            code = f"exec(compile(open({os.path.abspath(__file__)!r}).read(), 'trydims', 'exec'))"
            running.append((job, subprocess.Popen([FREECADCMD, "-c", code], env=env, text=True,
                                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT)))
        results = []
        for job, proc in running:
            log = proc.communicate()[0]
            if os.path.exists(job["out"]):
                results += json.load(open(job["out"]))
            else:
                sys.stderr.write(log[-3000:])
                print("one of the runs gave no result")
    quiet = [n for n, _, rows in results if not rows]
    for n, v, rows in results:
        if rows:
            print(f"{n}" + (f" = {v:.5g}" if v is not None else ""))
            for r in rows:
                print("    " + r)
    print(f"{len(results)} dimensions tried, {len(quiet)} without remarks")


if "TRYDIMS_JOB" in os.environ:
    worker(json.loads(os.environ["TRYDIMS_JOB"]))
elif __name__ == "__main__":
    main()
