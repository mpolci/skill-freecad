#!/usr/bin/env python3
"""Save a picture of sketches open for editing, as the user sees them with their dimensions.

Usage:
    python3 <skill>/scripts/sketchshots.py model.FCStd Sketch [Sketch ...] --out DIR [--zoom]

Opens a FreeCAD window for a few seconds, on a temporary copy of the folder. By default the view
fits the sketch, its origin and its external geometry, as when it is opened; --zoom frames its
own geometry. Links to other documents are hidden.
"""

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

FREECAD = os.environ.get("FREECAD", "/Applications/FreeCAD.app/Contents/MacOS/FreeCAD")


def worker(job):
    import re
    import traceback
    import FreeCAD as App
    import FreeCADGui as Gui
    from PySide import QtCore, QtWidgets

    def settle(n=25):
        for _ in range(n):
            Gui.updateGui()
            QtWidgets.QApplication.processEvents()
            QtCore.QThread.msleep(10)

    log = []
    try:
        window = Gui.getMainWindow()
        window.resize(1500, 950)
        window.show()
        settle()
        d = App.openDocument(job["doc"])
        App.setActiveDocument(d.Name)
        Gui.activateWorkbench("SketcherWorkbench")
        settle()
        gui = Gui.getDocument(d.Name)
        for o in d.Objects:
            if o.TypeId == "App::Link":
                o.ViewObject.Visibility = False
        for name in job["names"]:
            sk = d.getObject(name)
            if sk is None:
                log.append(f"{name}: not found")
                continue
            # Containers from the sketch up: opened without them, a sketch in a moved or rotated
            # App::Part is drawn in the wrong place and seen from the wrong side.
            chain = [sk]
            while True:
                up = [p for p in chain[-1].InList if chain[-1] in getattr(p, "Group", [])]
                if not up:
                    break
                chain.append(up[0])
            while len(chain) > 1 and chain[-1].TypeId == "App::DocumentObjectGroup":
                chain.pop()
            top, sub = chain[-1], ".".join(o.Name for o in reversed(chain[:-1]))
            sub = sub + "." if sub else ""
            gui.setEdit(top, 0, sub)
            settle()
            view = gui.activeView()
            Gui.Selection.clearSelection()
            Gui.Selection.addSelection(d.Name, top.Name, sub)
            Gui.SendMsgToActiveView("ViewSelection")
            settle()
            Gui.Selection.clearSelection()
            w, h = view.getSize()
            if job["zoom"]:
                place, rot = sk.getGlobalPlacement(), view.getCameraOrientation()
                pts = [place.multVec(p) for i, g in enumerate(sk.Geometry)
                       if not sk.getConstruction(i) and hasattr(g, "discretize")
                       for p in g.discretize(Number=9)]
                flat = [rot.inverted().multVec(p) for p in pts]
                box = [(min(c), max(c)) for c in zip(*[(p.x, p.y, p.z) for p in flat])]
                size = max(box[1][1] - box[1][0], (box[0][1] - box[0][0]) * h / w)
                depth = 100 + 10 * size
                eye = rot.multVec(App.Vector(sum(box[0]) / 2, sum(box[1]) / 2, box[2][1] + depth))
                cam = re.sub(r"height\s+\S+", f"height {2.5 * size}", view.getCamera())
                cam = re.sub(r"position\s+\S+\s+\S+\s+\S+", f"position {eye.x} {eye.y} {eye.z}", cam)
                cam = re.sub(r"focalDistance\s+\S+", f"focalDistance {depth}", cam)
                view.setCamera(re.sub(r"(near|far)Distance\s+\S+\n?", "", cam))
            else:
                view.zoomOut()
                view.zoomOut()
            settle()
            path = os.path.join(job["out"], f"{name}.png")
            view.saveImage(path, w, h, "Current")
            log.append(path)
            gui.resetEdit()
            settle()
    except Exception:
        log.append(traceback.format_exc())
    with open(job["log"], "w") as f:
        f.write("\n".join(log))
    os._exit(0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("doc")
    ap.add_argument("names", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--zoom", action="store_true")
    a = ap.parse_args()
    doc = os.path.abspath(a.doc)
    os.makedirs(a.out, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for f in glob.glob(os.path.join(os.path.dirname(doc), "*.FCStd")):
            shutil.copy2(f, tmp)
        job = {"doc": os.path.join(tmp, os.path.basename(doc)), "names": a.names, "zoom": a.zoom,
               "out": os.path.abspath(a.out), "log": os.path.join(tmp, "log.txt")}
        script = os.path.join(tmp, "shots.py")
        shutil.copy2(os.path.abspath(__file__), script)
        env = dict(os.environ, SKETCHSHOTS_JOB=json.dumps(job), PYTHONUTF8="1")
        try:
            subprocess.run([FREECAD, script], env=env, capture_output=True, timeout=60 + 30 * len(a.names))
        except subprocess.TimeoutExpired:
            print("FreeCAD did not finish in time")
        print(open(job["log"]).read() if os.path.exists(job["log"]) else "no result from FreeCAD")


if "SKETCHSHOTS_JOB" in os.environ:
    worker(json.loads(os.environ["SKETCHSHOTS_JOB"]))
elif __name__ == "__main__":
    sys.exit(main())
