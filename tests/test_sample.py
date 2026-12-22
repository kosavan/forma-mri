"""Verify the public tutorial download using only the generated phantom."""
from io import BytesIO
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile

import numpy as np
from PIL import Image
from pydicom.uid import ExplicitVRLittleEndian, MRImageStorage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "skills" / "forma-mri" / "scripts"))
import make_sample
import study


class PublicSample(unittest.TestCase):
    def test_reproducible_archive(self):
        rebuilt = make_sample.build()
        self.assertEqual(rebuilt, make_sample.build())
        # Deflate encoders can vary by platform. Check the actual DICOM bytes
        # in the published file independently of the installed zlib version.
        with ZipFile(make_sample.SAMPLE) as shipped, ZipFile(BytesIO(rebuilt)) as fresh:
            names = [f"SERIES{s}/IM{i:06d}" for s in (1, 2) for i in range(1, 10)]
            self.assertEqual(shipped.namelist(), names)
            self.assertEqual(shipped.comment, b"")
            for entry in shipped.infolist():
                self.assertEqual(entry.date_time, (1980, 1, 1, 0, 0, 0))
                self.assertEqual(entry.comment + entry.extra, b"")
                self.assertEqual(shipped.read(entry), fresh.read(entry.filename))

    def test_import_and_tutorial_marker(self):
        groups, skipped = study.load(make_sample.SAMPLE, "en")
        self.assertEqual(skipped, 0)
        self.assertEqual(list(groups), ["1", "2"])
        for key, name, plane in [("1", "T2", "Axial"), ("2", "T1", "Coronal")]:
            meta, items = groups[key]
            self.assertEqual((meta["name"], meta["plane"]), (name, plane))
            self.assertTrue(meta["geometry"])
            self.assertEqual((meta["spacing"], meta["step"], meta["thick"]), ([1, 1], 4, 4))
            self.assertEqual([int(d.InstanceNumber) for d in items], list(range(1, 10)))
            pixels = study.decode(meta, items)
            self.assertEqual(pixels.shape, (9, 192, 192))
            self.assertEqual(len({p.tobytes() for p in pixels}), 9)
            for d in items:
                self.assertEqual(int(d.SeriesNumber), int(key))
                self.assertEqual(d.file_meta.TransferSyntaxUID, ExplicitVRLittleEndian)
                self.assertEqual(d.SOPClassUID, MRImageStorage)
                self.assertEqual(d.PhotometricInterpretation, "MONOCHROME2")
                self.assertEqual(d.SyntheticData, "YES")
                self.assertIn("SYNTHETIC", d.ImageType)
                self.assertEqual(d.BurnedInAnnotation, "NO")
                self.assertFalse(any(el.tag.is_private for el in d.iterall()))
                self.assertFalse(any(el.value for el in d if el.tag.group == 0x0010))
                self.assertFalse(d.Manufacturer or d.AccessionNumber or d.ReferringPhysicianName)
                self.assertNotIn("BodyPartExamined", d)
            if key == "1":
                with Image.open(make_sample.SAMPLE.with_suffix(".png")) as strip:
                    np.testing.assert_array_equal(np.asarray(strip), np.asarray(make_sample.preview()))
                    for j, ds in enumerate(items):
                        expected = np.rint(ds.pixel_array.astype(float) * (255 / 4095))
                        np.testing.assert_array_equal(np.asarray(strip)[:, j*192:(j+1)*192], expected)
                y, x = np.ogrid[:192, :192]
                target = (x - 96)**2 + (y - 96)**2 <= 18**2
                np.testing.assert_array_equal(pixels[4] == pixels.max(), target)


if __name__ == "__main__":
    unittest.main()
