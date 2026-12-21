"""Check every exported frame and the embedded PDF without displaying patient data."""
import argparse
import base64
import json
from pathlib import Path
import re
import sys
import zlib


def verify(folder):
    pdf = (folder / "Forma-MRI.pdf").read_bytes()
    if not (pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF")):
        raise ValueError("Malformed PDF")
    count = 0
    data = None
    matched = False
    expected = set()
    with (folder / "index.html").open("rb") as html:
        for line in html:
            if line.startswith(b'<script type="application/json" id="data">'):
                data = json.loads(line.split(b">", 1)[1].split(b"<", 1)[0])
                for k, s in data["series"].items():
                    expected.update((k, i) for i in range(1, s["count"] + 1))
            elif line.startswith(b'<script type="application/octet-stream"'):
                m = re.fullmatch(rb'<script type="application/octet-stream" id="s(\d+)-(\d+)">([^<]+)</script>', line.strip())
                k, i = m[1].decode(), int(m[2])
                meta = data["series"][k]
                expected.remove((k, i))
                pixels = zlib.decompress(base64.b64decode(m[3], validate=True))
                if len(pixels) != 2 * meta["rows"] * meta["cols"]:
                    raise ValueError("Bad pixel size")
                count += 1
            elif line.startswith(b'<script type="application/pdf" id="documentPDF">'):
                matched = base64.b64decode(line.split(b">", 1)[1].split(b"<", 1)[0], validate=True) == pdf
    if not count or expected or not matched:
        raise ValueError("Missing frames or PDF mismatch")
    review = folder / "review.json"
    page = folder / "review.html"
    if review.exists() or page.exists():
        info = json.loads(review.read_text("utf-8"))
        points = info["candidates"]
        if (info["status"] not in ("ok", "unsupported", "unavailable", "no_candidates")
                or (info["status"] == "ok") != bool(points)
                or page.read_bytes().count(b"<article>") != len(points)):
            raise ValueError("Review status or page mismatch")
        for p in points:
            for prefix in (["", "paired_"] if "paired_series" in p else [""]):
                m = data["series"][str(p[prefix + "series"])]
                if not (1 <= p[prefix+"frame"] <= m["count"] and 0 <= p[prefix+"x"] < m["cols"]
                        and 0 <= p[prefix+"y"] < m["rows"]):
                    raise ValueError("Invalid review location")
            if (abs(p["support_frame"] - p["frame"]) != 1
                    or not 1 <= p["support_frame"] <= data["series"][str(p["series"])]["count"]
                    or p["r"] <= 0):
                raise ValueError("Invalid adjacent frame")
    return len(data["series"]), count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    try:
        series, frames = verify(parser.parse_args().folder)
    except Exception:
        sys.exit("Verification failed. Check output files, frame data and embedded PDF.")
    print(f"Verified {series} series, {frames} frames and identical PDF.")
