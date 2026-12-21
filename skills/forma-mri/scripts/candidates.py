"""Local, unvalidated knee MRI review cues. No diagnostic classifications.

The windows are approximate spatial priors for a centred, single-knee exam.
Bright signal includes normal joint fluid, vessels, partial volume, imperfect
fat suppression and other mimics. A paired cue can also be normal cartilage,
an open physis, a vascular channel, normal curvature or motion. Verify against
the native images. Neither a returned point nor an empty list is a finding.
"""
from collections import defaultdict

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree


# Desired screen right/down and stack normal, expressed as signed LPS axes.
_AXES = {"ax": (1, 2, 3), "cor": (1, -3, 2), "sag": (2, -3, 1)}


def _grid(s):
    """Canonical in-plane directions, original slice order. Reject poor geometry."""
    p = np.asarray(s["pixels"])
    a = np.asarray(s["affine"], dtype=float)
    if p.ndim != 3 or min(p.shape[1:]) < 32 or p.shape[0] < 2:
        return
    if a.shape != (4, 4) or not np.isfinite(a).all() or not np.allclose(a[3], [0, 0, 0, 1]):
        return
    spacing = np.linalg.norm(a[:3, :3], axis=0)
    if np.any(spacing < .05) or np.any(spacing > 10):
        return
    orient = a[:3, :3] / spacing
    if not np.allclose(orient.T @ orient, np.eye(3), atol=.02):
        return
    right, down, normal = _AXES[s["plane"]]
    if abs(orient[normal - 1, 2]) < .84:
        return
    transform = np.eye(4)
    transform[:2, :2] = 0
    for j, axis in enumerate((right, down)):
        coeff = orient[abs(axis) - 1, :2] * np.sign(axis)
        i = int(np.argmax(abs(coeff)))
        if abs(coeff[i]) < .8:
            return
        stride = max(1, round(.7 / spacing[i]))
        transform[i, j] = stride * np.sign(coeff[i])
        if coeff[i] < 0:
            transform[i, 3] = p.shape[-1 - i] - 1
    if abs(np.linalg.det(transform)) < 1:
        return
    arr = p if transform[0, 0] else p.transpose(0, 2, 1)
    sx, sy = transform[:2, :2].sum(axis=0).astype(int)
    raw = arr[:, ::sy, ::sx].astype(np.float32)
    if not np.isfinite(raw).all():
        return
    low, high = np.percentile(raw, [3, 95])
    if high <= low:
        return
    aff = a @ transform
    dx, dy, dz = np.linalg.norm(aff[:3, :3], axis=0)
    if min(dx * raw.shape[2], dy * raw.shape[1]) < 50 or max(dx, dy) > 2:
        return
    image = ndi.gaussian_filter(np.clip((raw - low) / (high - low), 0, 5).astype(np.float32),
                                (0, .7 / dy, .7 / dx))
    return dict(s=s, image=image, orig=transform, aff=aff, dx=dx, dy=dy, dz=dz)


def _compatible(g, h):
    s, t = g["s"], h["s"]
    if s["plane"] != t["plane"] or (s.get("side") and t.get("side") and s["side"] != t["side"]):
        return
    normal = lambda v: v["aff"][:3, 2] / v["dz"]
    if abs(normal(g) @ normal(h)) < .995:
        return
    mat = np.linalg.solve(h["aff"], g["aff"])
    bounds = np.array(g["image"].shape[::-1]) - 1
    sample = np.indices((5, 5, 7)).reshape(3, -1) / [[4], [4], [6]]
    coords = mat[:3, :3] @ (sample * bounds[:, None]) + mat[:3, 3:4]
    limit = np.array(h["image"].shape[::-1]) - 1
    inside = ((coords >= -.5) & (coords <= limit[:, None] + .5)).all(axis=0)
    if inside.mean() < .65:
        return
    residual = np.mean(abs(coords[2] - coords[2].round()))
    return inside.mean() - .3 * residual - .1 * abs(np.log(g["dz"] / h["dz"])), mat


def _body(a, dy, dx):
    # Smoothed foreground footprint and physical depth from visible skin.
    # Avoid padding the image with a false skin surface at cropped borders.
    mask = ndi.gaussian_filter(a, (0, 2 / dy, 2 / dx)) > .2
    depth = np.zeros_like(a)
    for z, m in enumerate(mask):
        labels, n = ndi.label(ndi.binary_fill_holes(m))
        if not n:
            continue
        m = labels == 1 + np.argmax(np.bincount(labels.ravel())[1:])
        if .06 < np.mean(m) < .99:
            depth[z] = ndi.distance_transform_edt(m, sampling=(dy, dx))
    return depth


def _joint_features(f, t, depth, dx, dy):
    """Look along the superior-inferior direction for two opposing dark rims.

    The centre is estimated by looking for a dark interval with T1-bright
    material above and below. Distances into either side are measured along
    columns, not surface normals. Offset is local curvature, not defect size.
    """
    _, height, width = t.shape
    x = np.arange(width)[None, None, :]
    y = np.arange(height)[None, :, None]
    valid = (t >= 0) & (depth > 10) & (abs(x / width - .5) < .35)
    bright = ((t > .58) & (f < .93) & valid).astype(np.float32)
    broad = ndi.uniform_filter(bright, (1, max(1, round(10 / dy)), max(1, round(5 / dx))))
    step = round(14 / dy)
    if 2 * step + 3 >= height:
        return
    core = np.zeros_like(t)
    core[:, step:-step] = np.minimum(broad[:, :-2*step], broad[:, 2*step:])
    dark = np.clip(.7 - t, 0, .7)
    score = core * dark * valid * (abs(y / height - .5) < .25)
    vote = ndi.gaussian_filter1d(score.sum(axis=(0, 2)), 3 / dy)
    if vote.max() < 1:
        return
    mid = int(vote.argmax())
    near = score * np.exp(-.5 * ((y - mid) * dy / 6) ** 2)
    best = near.argmax(axis=1)
    best = np.where(near.max(axis=1) > .05, best, mid)
    centre = ndi.median_filter(best, (1, 2 * round(5 / dx) + 1))
    support = ndi.uniform_filter1d((near.max(axis=1) > .05).astype(float), max(1, round(16 / dx)), axis=1)
    inside = np.zeros_like(valid)
    offset = np.zeros_like(valid)
    for direction in (-1, 1):
        delta = (y - centre[:, None, :]) * (direction * dy)
        # Candidate facing interface: a dark band next to a brighter interior.
        contrast = dark + np.clip(.55 - f, 0, .55)
        rim_score = contrast * np.roll(broad, -direction * step, axis=1)
        rim_score *= (delta >= 1) & (delta <= 11) & valid
        rim = rim_score.argmax(axis=1)
        ok = (rim_score.max(axis=1) > .13) & (support > .16)
        rim = np.where(ok, rim, centre + direction * round(4 / dy))
        rim = ndi.median_filter(rim, (1, 2 * round(1.3 / dx) + 1))
        dist = (y - rim[:, None, :]) * (direction * dy)
        inside |= (dist >= 1.5) & (dist <= 17) & (support[:, None, :] > .16)
        span = max(1, round(6 / dx))
        left, right = np.roll(rim, span, 1), np.roll(rim, -span, 1)
        deviation = direction * (rim - (left + right) / 2) * dy
        trusted = ok & np.roll(ok, span, 1) & np.roll(ok, -span, 1)
        offset |= (trusted & (deviation > 1.6))[:, None, :] & (abs(dist) <= 1.4)
    background = ndi.gaussian_filter(bright, (0, 6 / dy, 6 / dx))
    # Guard against ordinary soft tissue *outside* a curved articular margin.
    # Demand bright marrow-like context on opposite sides in at least one
    # direction. This will miss some large or very peripheral changes.
    flanked = np.zeros_like(valid)
    for axis, scale in ((1, dy), (2, dx)):
        for radius in (6, 11):
            step = round(radius / scale)
            both = (np.roll(broad, step, axis) > .42) & (np.roll(broad, -step, axis) > .42)
            pos, extent = (y, height) if axis == 1 else (x, width)
            flanked |= both & (pos >= step) & (pos < extent - step)
    interior = valid & inside & (background > .30) & flanked
    paired = interior & (f > .84) & (t < .61)
    yield "paired_articular_signal", paired, f * (1 - t)
    # Require nearby paired contrast, avoiding an unconstrained dark-line scan.
    neighbour = ndi.maximum_filter(paired, (1, 2 * round(4 / dy) + 1, 2 * round(4 / dx) + 1))
    local = ndi.gaussian_filter(t + f, (0, 2.8 / dy, 1.5 / dx))
    dip = local - (t + f)
    dark_pair = ((f < .48) & (dip > .25)) | ((f < .7) & (dip > .55))
    line = interior & neighbour & (t < .43) & dark_pair
    yield "paired_dark_band", line, dip
    yield "paired_contour_offset", valid & offset & neighbour & (t < .51), 1 - t


def _windows(g, depth):
    s, a = g["s"], g["image"]
    # Approximate regions within the foreground envelope. No named structure
    # is inferred. A central bright tube posteriorly can simply be a vessel.
    z, y, x = np.ogrid[tuple(slice(n) for n in a.shape)]
    mask = depth > 0
    def relative(axis, grid):
        extent = np.flatnonzero(mask.any(axis=tuple(i for i in range(3) if i != axis)))
        return (grid - extent[0]) / max(1, extent[-1] - extent[0])
    if not mask.any():
        return
    plane = s["plane"]
    along = relative(0, z)
    if g["aff"][abs(_AXES[plane][-1])-1, 2] < 0:
        along = 1 - along
    ap = {"ax": relative(1, y), "cor": along, "sag": relative(2, x)}[plane]
    sup = along if plane == "ax" else 1 - relative(1, y)
    bright = (a > max(1.12, np.percentile(a[mask], 96))) & (depth > 1.5)
    deep = bright & (depth > 9)
    yield "superficial_bright_cluster", bright & ~deep, a
    yield "posterior_bright_cluster", deep & (ap >= .64), a
    yield "anterior_superior_bright_cluster", deep & (ap < .37) & (sup >= .5), a
    # Coarse axial medial peripatellar window only if laterality is known.
    if plane == "ax" and s.get("side") in ("R", "L"):
        medial = relative(2, x)
        if s["side"] == "L":
            medial = 1 - medial
        window = (medial > .55) & (medial < .9) & (ap < .32) & (sup > .28)
        # Favour the superficial soft tissues over a deep, very bright recess.
        yield "axial_anteromedial_signal", window & (depth > 3) & (depth < 14) & (a > .88) & (a < 1.55), a
    yield "other_bright_cluster", deep & (ap < .64) & ((ap >= .37) | (sup < .5)), a


def _points(g, reason, mask, score, paired=None):
    dx, dy, a = g["dx"], g["dy"], g["image"]
    min_area = 2 if reason in ("paired_dark_band", "paired_contour_offset") else 5
    if not mask.any():
        return
    # Require a nontrivial patch in an adjacent acquired frame. Never bridge
    # missing slices or count interpolation as independent support.
    for k, m in enumerate(mask):
        labels, n = ndi.label(m, np.ones((3, 3)))
        area = np.bincount(labels.ravel()) * dx * dy
        area[0] = 0
        mask[k] = area[labels] >= min_area
    nearby = ndi.maximum_filter(mask, (1, 2 * round(3 / dy) + 1, 2 * round(3 / dx) + 1))
    for k, m in enumerate(mask):
        labels, _ = ndi.label(m, np.ones((3, 3)))
        for i, box in enumerate(ndi.find_objects(labels), 1):
            part = labels[box] == i
            area = float(part.sum() * dx * dy)
            if area > 550:
                continue
            if reason == "paired_dark_band":
                # Discard short round dark spots. Elongation alone cannot
                # distinguish a vascular channel from an internal dark band.
                coords = np.column_stack(np.nonzero(part)) * [dy, dx]
                if len(coords) < 3:
                    continue
                length, width = np.linalg.svd(coords - coords.mean(axis=0), compute_uv=False)
                if length < 2 * width or length / np.sqrt(len(coords)) < 1:
                    continue
            best = None
            for other in (k - 1, k + 1):
                if 0 <= other < len(mask):
                    shared = part & nearby[other][box]
                    n = int(shared.sum())
                    if n and paired is not None:
                        # Do not count the same underlying T1 slice twice
                        # when FS slices are closer together than T1 slices.
                        _, mat = paired
                        ys, xs = np.nonzero(shared)
                        pos = (mat[2, 0] * (xs + box[1].start) +
                               mat[2, 1] * (ys + box[0].start) + mat[2, 3])
                        distinct = np.rint(pos + mat[2, 2] * k) != np.rint(pos + mat[2, 2] * other)
                        shared[ys, xs] = distinct
                        n = int(distinct.sum())
                    if n >= .15 * part.sum() and (best is None or n > best[0]):
                        best = n, other, shared
            if best is None:
                continue
            _, other, shared = best
            yy, xx = np.nonzero(shared)
            yy += box[0].start
            xx += box[1].start
            val = score[k, yy, xx]
            merit = val / max(.01, float(val.max()))
            d2 = ((yy - yy.mean()) * dy) ** 2 + ((xx - xx.mean()) * dx) ** 2
            pick = np.argmax(merit + np.exp(-d2 / max(4, area / np.pi)))
            pos = np.array([xx[pick], yy[pick], k, 1.])
            px, py = (g["orig"] @ pos)[:2]
            radius = np.clip(np.sqrt(area / np.pi) + 2, 3, 13)
            sx = np.linalg.norm(np.asarray(g["s"]["affine"])[:3, 0])
            point = dict(series=int(g["s"]["series"]), frame=k+1, x=int(px), y=int(py),
                         r=round(float(radius / sx)), reason=reason, support_frame=other+1,
                         signal_ratio=round(float(a[k, yy[pick], xx[pick]]), 3),
                         area_mm2=round(area, 1))
            if paired is not None:
                h, mat = paired
                tx, ty, tz = np.rint(h["orig"] @ mat @ pos).astype(int)[:3]
                if not all(0 <= u < n for u, n in zip((tz, ty, tx), h["s"]["pixels"].shape)):
                    continue
                point.update(paired_series=int(h["s"]["series"]), paired_frame=int(tz + 1),
                             paired_x=int(tx), paired_y=int(ty))
            rank = float(val.mean()) * np.log1p(area)
            yield rank, (g["aff"] @ pos)[:3], point


def detect(stacks):
    """Return bounded review points. Frame numbers are 1-based, x/y 0-based.

    'area_mm2' is thresholded in-plane patch area, not pathology size. Radius r
    is for display, in native x pixels. signal_ratio uses background-subtracted
    signal and the series 95th percentile. Geometry alignment is not registration.
    """
    grids = [_grid(s) for s in stacks if s.get("plane") in _AXES and s.get("kind") in ("t1", "fs")]
    groups = defaultdict(list)
    for g in grids:
        if not g or g["s"]["kind"] != "fs":
            continue
        a = g["image"]
        depth = _body(a, g["dy"], g["dx"])
        for code, mask, score in _windows(g, depth):
            groups[code].extend(_points(g, code, mask, score))
        if g["s"]["plane"] == "ax":
            continue
        pairs = []
        for h in grids:
            if h and h["s"]["kind"] == "t1":
                match = _compatible(g, h)
                if match is not None:
                    pairs.append((*match, h))
        if pairs:
            _, mat, h = max(pairs, key=lambda p: p[0])
            order = [2, 1, 0, 3]
            transform = mat[np.ix_(order, order)]
            t = ndi.affine_transform(h["image"], transform, output_shape=a.shape, order=1, cval=-1)
            for code, mask, score in _joint_features(a, t, depth, g["dx"], g["dy"]):
                groups[code].extend(_points(g, code, mask, score, (h, mat)))
    # A bright patch near the field edge is often failed fat suppression.
    # Ranking never uses a report, absolute pixel position or a fixed side.
    planes = {int(s["series"]): s["plane"] for s in stacks}
    for code, rows in groups.items():
        if not code.endswith("_bright_cluster"):
            continue
        shape = {int(s["series"]): s["pixels"].shape[1:] for s in stacks}
        def in_view(point):
            h, w = shape[point["series"]]
            return min(point["x"]/w, point["y"]/h, 1-point["x"]/w, 1-point["y"]/h) > .10
        groups[code] = [row for row in rows if in_view(row[2])]
    # In a known single knee, favour the posteromedial interval for the
    # axial comparison. Central vessels are common bright posterior mimics.
    by_id = {int(g["s"]["series"]): g for g in grids if g}
    # Nearby support across distinct planes counts more than repeats in one
    # acquisition. Distances are in the common DICOM frame (mm). A band or
    # local curvature next to a paired signal is useful for focused review.
    loc = defaultdict(list)
    for reason, rows in groups.items():
        for _, xyz, p in rows:
            loc[reason, planes[p["series"]]].append(xyz)
    trees = {k: cKDTree(v) for k, v in loc.items()}
    for code, rows in groups.items():
        for j, (rank, xyz, p) in enumerate(rows):
            plane = planes[p["series"]]
            def weight(reason, same=False):
                dist = min((tree.query(xyz)[0] for (key, view), tree in trees.items()
                            if reason == key and (view == plane) == same), default=np.inf)
                return float(np.exp(-(dist / 10) ** 2))
            rank *= 1 + 2 * weight(code)
            if code == "posterior_bright_cluster" and plane == "ax":
                g = by_id[p["series"]]
                side = g["s"].get("side")
                if side in ("R", "L"):
                    px = np.linalg.solve(g["aff"], [*xyz, 1])[0] / (g["image"].shape[2] - 1)
                    if side == "L":
                        px = 1 - px
                    if .60 < px < .85:
                        rank *= 2
            if code in ("paired_contour_offset", "paired_dark_band"):
                # This helps a reviewer decide where to look for impaction,
                # never a likelihood or a statement that a fracture exists.
                p["near_paired_signal"] = bool(max(weight("paired_articular_signal", True),
                                                   weight("paired_articular_signal")) >= np.exp(-1))
            if code.startswith("paired_"):
                adjacent = "paired_contour_offset" if code == "paired_articular_signal" else "paired_articular_signal"
                rank *= 1 + weight(adjacent, True) + weight(adjacent)
                if code == "paired_articular_signal":
                    # Limit dominance by fluid-like extreme intensities.
                    rank *= min(1., (1.25 / max(.01, p["signal_ratio"]))**2)
            groups[code][j] = rank, xyz, p
    output = []
    bright_points = []
    for code in sorted(groups, key=lambda c: (not c.startswith("paired"), c)):
        selected = []
        ranked = sorted(groups[code], key=lambda row: -row[0])
        if code in ("posterior_bright_cluster", "anterior_superior_bright_cluster"):
            # Prefer a set of complementary views over repeated peaks from
            # one series. The posterior recess is often easier to trace axially.
            preferred = ("ax", "sag", "cor") if code.startswith("posterior") else ("sag", "cor", "ax")
            first = [next((r for r in ranked if planes[r[2]["series"]] == view), None)
                     for view in preferred]
            ranked = [r for r in first if r is not None] + ranked
        for _, xyz, point in ranked:
            if any(np.linalg.norm(xyz - q) < 14 for q in selected):
                continue
            # A patch can straddle two coarse region boundaries.
            if code.endswith("_bright_cluster"):
                if any(np.linalg.norm(xyz - q) < 8 for q in bright_points):
                    continue
                bright_points.append(xyz)
            selected.append(xyz)
            output.append(point)
            if len(selected) == 3:
                break
    return output
