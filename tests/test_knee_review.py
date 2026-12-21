"""Synthetic-only tests for single-knee slice selection and private export."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

import numpy as np

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "forma-mri" / "scripts"
sys.path.insert(0, str(SCRIPTS))
from candidates import detect
from knee import select
from review_page import render


def phantom(single=False):
    z, y, x = np.ogrid[:7, :144, :152]
    foreground = ((x-75)/69)**2 + ((y-72)/66)**2 < 1
    selected = (z == 3) if single else ((z >= 2) & (z <= 4))
    patch = ((x-105)**2+(y-104)**2 < 6**2) & selected
    a = np.broadcast_to(np.where(foreground, 100, 0), (7, 144, 152)).copy()
    a[patch] = 220
    return a


def records(a, desc="R KNEE", modality="PD FS", ref="SYNTHETIC"):
    meta = dict(geometry=True, name=modality, spacing=[1., 1.])
    items = [SimpleNamespace(SeriesDescription=modality, StudyDescription=desc, FrameOfReferenceUID=ref,
                             PhotometricInterpretation="MONOCHROME2", ImageOrientationPatient=[1, 0, 0, 0, 1, 0],
                             ImagePositionPatient=[0, 0, 3*j]) for j in range(len(a))]
    return meta, items


class Review(unittest.TestCase):
    def test_route_and_neighbours(self):
        a = phantom()
        arrays = {"1": a}
        groups = {"1": records(a)}
        res = select(groups, arrays)
        self.assertEqual(res["side"], "R")
        self.assertEqual(res["status"], "ok")
        points = [p for p in res["candidates"] if p["reason"] == "posterior_bright_cluster"]
        self.assertTrue(any(abs(p["x"]-105) < 6 and abs(p["y"]-104) < 6 for p in points))
        for p in points:
            self.assertEqual(abs(p["frame"]-p["support_frame"]), 1)
        for blank in (phantom(single=True), a*0):
            self.assertFalse(select(groups, {"1": blank})["candidates"])
        self.assertIsNone(select(groups, arrays, mode="off"))
        self.assertIsNone(select({"1": records(a, "BRAIN")}, arrays))
        self.assertEqual(select(groups, arrays, side="L")["status"], "unsupported")
        self.assertEqual(select({"1": records(a, "BILATERAL KNEE")}, arrays)["status"], "unsupported")
        self.assertEqual(select({"1": records(a, "КОЛЕНО ЛЕВОЕ")}, arrays)["side"], "L")
        groups["1"][0]["geometry"] = False
        self.assertEqual(select(groups, arrays)["status"], "unsupported")

    def test_bilateral_exams(self):
        a = phantom()
        for desc in ("MRI BOTH KNEES", "KNEES", "МРТ ОБОИХ КОЛЕННЫХ СУСТАВОВ", "KNEE R/L", "BILATERAL"):
            groups = {"1": records(a, desc)}
            groups["1"][1][0].BodyPartExamined = "KNEE"
            for mode in ("on", "auto"):
                review = select(groups, {"1": a}, mode=mode)
                self.assertEqual(review["limitation"], "laterality_conflict")
                self.assertFalse(review["candidates"])

    def test_preserve_coordinates(self):
        a = phantom()
        affine = np.diag([1., 1., 3., 1.])
        for reverse in (False, True):
            raw = a[:, :, ::-1] if reverse else a
            b = affine.copy()
            if reverse:
                b[0, 0], b[0, 3] = -1, a.shape[-1]-1
            points = detect([dict(series=3, plane="ax", kind="fs", side="R", affine=b, pixels=raw)])
            self.assertTrue(points)
            for p in points:
                self.assertGreater(raw[p["frame"]-1, p["y"], p["x"]], 100)

    def test_review_privacy(self):
        a = phantom()
        data = {"1": a}
        res = select({"1": records(a, "KNEE CANARY R", ref="CANARY")}, data)
        self.assertNotIn("CANARY", json.dumps(res))
        with tempfile.TemporaryDirectory() as tmp:
            for lang in ["ru", "en"]:
                render(Path(tmp), res, data, lang)
                page = (Path(tmp)/"review.html").read_text("utf-8")
                self.assertNotIn("CANARY", page)
                self.assertNotIn('src="http', page)
                self.assertEqual(page.count("<article>"), len(res["candidates"]))
                self.assertIn("data:image/png;base64,", page)

    def test_paired_mapping(self):
        # A bright-in-FS, dark-in-T1 patch just above a simulated joint gap.
        z, y, x = np.ogrid[:7, :160, :160]
        body = (x-80)**2 + (y-80)**2 < 74**2
        marrow = (abs(y-80) >= 5) & (abs(y-80) < 56) & (abs(x-80) < 49)
        defect = ((x-59)**2 + (y-68)**2 <= 5**2) & (z >= 2) & (z <= 4)
        f = np.where(defect, 160, np.where(marrow, 42, np.where(body, 95, 0)))
        t = np.where(defect, 30, np.where(marrow, 140, np.where(body, 35, 0)))
        groups = {"1": records(f), "2": records(t, modality="T1")}
        for k, (_, items) in groups.items():
            for j, ds in enumerate(items):
                ds.ImageOrientationPatient = [1, 0, 0, 0, 0, -1]
                ds.ImagePositionPatient = [0 if k=="1" else -7, 3*j, 0]
        arrays = {"1": f, "2": np.roll(t, 7, axis=2)}
        points = select(groups, arrays)["candidates"]
        paired = [p for p in points if p["reason"] == "paired_articular_signal"]
        self.assertTrue(paired)
        self.assertTrue(any(abs(p["x"]-59)<6 and abs(p["y"]-68)<6 for p in paired))
        for p in paired:
            self.assertEqual(p["paired_x"], p["x"] + 7)
        for ref in ("", "DIFFERENT"):
            for ds in groups["2"][1]:
                ds.FrameOfReferenceUID = ref
            self.assertFalse(any("paired_series" in p for p in select(groups, arrays)["candidates"]))


if __name__ == "__main__":
    unittest.main()
