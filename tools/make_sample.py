"""Rebuild the public two-series demo from geometry alone. No input files."""
from io import BytesIO
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import numpy as np
from PIL import Image
from pydicom.dataset import FileDataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian, MRImageStorage


SAMPLE = Path(__file__).resolve().parents[1] / "docs" / "assets" / "forma-sample.zip"
SIZE = 192
CENTER = SIZE // 2
STEP = 4


def uid(label):
    """Namespaced, stable UIDs for the synthetic objects only."""
    return f"2.25.{uuid5(NAMESPACE_URL, 'urn:forma-mri:geometric-phantom:v1:' + label).int}"


def phantom(series, depth):
    """Integer millimetre grid with a spherical target and calibration inserts."""
    y, x = np.ogrid[-CENTER:CENTER, -CENTER:CENTER]
    d2 = x*x + y*y + depth*depth
    image = np.zeros((SIZE, SIZE), dtype="<u2")
    image[d2 <= 85**2] = 2700
    image[d2 <= 82**2] = 120
    image[d2 <= 78**2] = 640 if series == 1 else 1200
    image[d2 <= 25**2] = 1950
    image[d2 <= 23**2] = 100
    # Series 1, frame 5 has an exact 18 px disk at native (96, 96).
    image[d2 <= 18**2] = 4000 if series == 1 else 450

    # Eight radial inserts. Reverse the intensity ramp between the two views.
    inserts = [(24, -58), (58, -24), (58, 24), (24, 58),
               (-24, 58), (-58, 24), (-58, -24), (-24, -58)]
    for i, (cx, cy) in enumerate(inserts):
        rod = (x-cx)**2 + (y-cy)**2
        image[rod <= 10**2] = 130
        image[rod <= 8**2] = 470 + 430 * (i if series == 1 else 7-i)

    # Four resolution bars and a moving index on the lower scale.
    for width, x0, y0 in [(1, -33, -33), (2, 33, -33), (3, 33, 33), (4, -33, 33)]:
        inside = (abs(x-x0) <= 10) & (abs(y-y0) <= 9)
        axis = x-x0 if series == 1 else y-y0
        image[inside] = 180
        image[inside & ((axis + 10) % (2*width) < width)] = 3100
    image[(abs(x) <= 18) & (abs(y-48) <= 1)] = 200
    image[(abs(x-depth) <= 1) & (abs(y-48) <= 5)] = 3500
    return image


def frame(series, number):
    depth = STEP * (number - 5)
    meta = FileMetaDataset()
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    meta.MediaStorageSOPClassUID = MRImageStorage
    meta.MediaStorageSOPInstanceUID = uid(f"image:{series}:{number}")
    meta.ImplementationClassUID = uid("writer")
    meta.ImplementationVersionName = "FORMA_PHANTOM_1"
    ds = FileDataset("", {}, file_meta=meta, preamble=bytes(128))
    ds.SOPClassUID = meta.MediaStorageSOPClassUID
    ds.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
    ds.StudyInstanceUID = uid("study")
    ds.SeriesInstanceUID = uid(f"series:{series}")
    ds.FrameOfReferenceUID = uid("grid")
    ds.Modality = "MR"
    ds.SyntheticData = "YES"
    ds.ImageType = ["DERIVED", "SECONDARY", "SYNTHETIC"]
    ds.StudyDescription = "SYNTHETIC GEOMETRIC PHANTOM"
    ds.SeriesDescription = "SYNTHETIC AXIAL T2" if series == 1 else "SYNTHETIC CORONAL T1"
    ds.PatientName = ds.PatientID = ds.PatientBirthDate = ds.PatientSex = ""
    ds.StudyDate = ds.StudyTime = ds.StudyID = ds.AccessionNumber = ""
    ds.ReferringPhysicianName = ds.Manufacturer = ds.PositionReferenceIndicator = ""
    ds.BurnedInAnnotation = "NO"
    ds.SeriesNumber = series
    ds.InstanceNumber = number
    ds.Rows = ds.Columns = SIZE
    ds.PixelSpacing = [1, 1]
    ds.SliceThickness = ds.SpacingBetweenSlices = STEP
    if series == 1:
        ds.ImageOrientationPatient = [1, 0, 0, 0, 1, 0]
        ds.ImagePositionPatient = [-CENTER, -CENTER, depth]
    else:
        ds.ImageOrientationPatient = [1, 0, 0, 0, 0, -1]
        ds.ImagePositionPatient = [-CENTER, depth, CENTER]
    ds.SamplesPerPixel = 1
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.BitsAllocated = 16
    ds.BitsStored = 12
    ds.HighBit = 11
    ds.PixelRepresentation = 0
    ds.WindowCenter = 2048
    ds.WindowWidth = 4096
    ds.PixelData = phantom(series, depth).tobytes()
    stream = BytesIO()
    ds.save_as(stream, enforce_file_format=True)
    return stream.getvalue()


def build():
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        for series in (1, 2):
            for number in range(1, 10):
                entry = ZipInfo(f"SERIES{series}/IM{number:06d}", (1980, 1, 1, 0, 0, 0))
                entry.create_system = 0
                entry.external_attr = 0x20
                archive.writestr(entry, frame(series, number), ZIP_DEFLATED, compresslevel=9)
    return stream.getvalue()


def preview():
    """Nine synthetic T2 slices at their 12-bit display window, left to right."""
    data = np.hstack([phantom(1, STEP * (i - 5)) for i in range(1, 10)])
    return Image.fromarray(np.rint(data.astype(float) * (255 / 4095)).astype("uint8"))


if __name__ == "__main__":
    SAMPLE.write_bytes(build())
    preview().save(SAMPLE.with_suffix(".png"), optimize=True)
