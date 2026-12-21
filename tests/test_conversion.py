"""All inputs are generated locally. Never use a real study in a test fixture."""
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

import numpy as np
from pydicom.dataset import FileDataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian, MRImageStorage, generate_uid

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "forma-mri" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import study
from forma import read_notes
from verify import verify


def frame(series, uid, n, burned="NO"):
    filemeta = FileMetaDataset()
    filemeta.TransferSyntaxUID = ExplicitVRLittleEndian
    filemeta.MediaStorageSOPClassUID = MRImageStorage
    filemeta.MediaStorageSOPInstanceUID = generate_uid()
    ds = FileDataset("", {}, file_meta=filemeta, preamble=bytes(128))
    ds.SOPClassUID = MRImageStorage
    ds.SOPInstanceUID = filemeta.MediaStorageSOPInstanceUID
    ds.PatientName = "PATIENT_CANARY"
    ds.PatientID = "PRIVATE_CANARY"
    ds.SeriesDescription = "AX T2 FS SITE_CANARY"
    ds.StudyInstanceUID = uid
    ds.SeriesInstanceUID = series
    ds.SeriesNumber = 20
    ds.InstanceNumber = 10 - n
    ds.Modality = "MR"
    ds.BurnedInAnnotation = burned
    ds.PhotometricInterpretation = "MONOCHROME1"
    ds.PixelSpacing = [.5, .7]
    ds.ImageOrientationPatient = [1, 0, 0, 0, 1, 0]
    ds.ImagePositionPatient = [0, 0, 2 * n]
    ds.SliceThickness = 1.8
    ds.Rows, ds.Columns = 96, 128
    ds.BitsStored = ds.BitsAllocated = 16
    ds.HighBit = 15
    ds.PixelRepresentation = 1
    ds.SamplesPerPixel = 1
    ds.WindowWidth = 100 if n == 1 else 1400
    ds.WindowCenter = 0
    ds.RescaleIntercept = -10
    ds.RescaleSlope = 1
    values = np.linspace(-500, 500, ds.Rows * ds.Columns) + n
    ds.PixelData = values.astype("<i2").tobytes()
    stream = BytesIO()
    ds.save_as(stream, enforce_file_format=True)
    return stream.getvalue()


class Conversion(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.uid, self.series = generate_uid(), generate_uid()
        self.src = self.root / "study.zip"
        with ZipFile(self.src, "w") as archive:
            for n in (3, 5, 1, 4, 2):
                archive.writestr(f"PATH_CANARY/{n}", frame(self.series, self.uid, n))
            archive.writestr("ignore.txt", b"unrelated")

    def test_order_and_window(self):
        groups, ignored = study.load(self.src, "en")
        self.assertEqual(ignored, 1)
        meta, images = groups["1"]
        self.assertEqual(meta["plane"], "Axial")
        self.assertTrue(meta["geometry"])
        self.assertEqual(meta["spacing"], [.5, .7])
        self.assertEqual(meta["name"], "T2 FS")
        self.assertEqual([i.InstanceNumber for i in images], [9, 8, 7, 6, 5])
        pixels = study.decode(meta, images)
        self.assertAlmostEqual(meta["ww"] - 1, 1399 * 65535 / 1004)
        self.assertGreater(pixels[0, 0, 0], pixels[0, -1, -1])

    def test_export_and_privacy(self):
        notes = self.root / "notes.json"
        notes.write_text(json.dumps([dict(title="Срез", text="</script><b>Test</b>",
                                          series=1, frame=3)]))
        out = self.root / "result"
        cmd = [sys.executable, str(SCRIPTS / "forma.py"), str(self.src),
               "--lang", "ru", "--out", str(out), "--notes", str(notes)]
        result = subprocess.run(cmd, check=True, capture_output=True)
        self.assertEqual(verify(out), (1, 5))
        html = (out / "index.html").read_bytes()
        pdf = (out / "Forma-MRI.pdf").read_bytes()
        for content in [html, pdf, result.stdout, result.stderr]:
            for forbidden in [b"CANARY", self.uid.encode(), self.series.encode(), b"</script><b>Test"]:
                self.assertNotIn(forbidden, content)
        self.assertIn(b"connect-src 'none'", html)
        self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
        self.assertEqual(pdf, (out / "Forma-MRI.pdf").read_bytes())

    def test_reject_mixed_and_flagged(self):
        folder = self.root / "folder"
        folder.mkdir()
        (folder / "a").write_bytes(frame(self.series, self.uid, 1))
        (folder / "b").write_bytes(frame(generate_uid(), generate_uid(), 2))
        with self.assertRaisesRegex(study.InvalidStudy, "Multiple studies"):
            study.load(folder, "en")
        (folder / "b").write_bytes(frame(self.series, self.uid, 2, "YES"))
        with self.assertRaisesRegex(study.InvalidStudy, "Burned-in"):
            study.load(folder, "en")

    def test_reject_invalid_reference(self):
        notes = self.root / "bad.json"
        notes.write_text('[{"title":"Test","text":"Test","series":1,"frame":77}]')
        with self.assertRaises(study.InvalidStudy):
            read_notes(notes, {"1": {"count": 2}})


if __name__ == "__main__":
    unittest.main()
