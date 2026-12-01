"""Geometry and matching for face sign-in (pure functions, tested directly).

Landmarks are YuNet's 5 points in the raw camera image: [eye, eye, nose tip,
mouth corner, mouth corner]. Face signatures are SFace's 128 numbers.
"""

import math

# A flat picture keeps the nose where the eyes and mouth corners predict it;
# a real face turning sideways moves the nose out of that plane (parallax).
PARALLAX_MIN = 0.05
FRONT_YAW_MAX = 0.10
TURN_YAW_MIN = 0.16


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def pose(points):
    """Same as static/face/engine.js pose(): yaw > 0 when the person turns to
    their own left in the raw (unmirrored) camera image."""
    e1, e2, nose, m1, m2 = points
    ex, ey = (e1[0] + e2[0]) / 2, (e1[1] + e2[1]) / 2
    roll = math.atan2(e2[1] - e1[1], e2[0] - e1[0])
    cos, sin = math.cos(-roll), math.sin(-roll)

    def level(p):
        x, y = p[0] - ex, p[1] - ey
        return x * cos - y * sin, x * sin + y * cos

    n = level(nose)
    mouth = level(((m1[0] + m2[0]) / 2, (m1[1] + m2[1]) / 2))
    iod = _dist(e1, e2) or 1.0
    return {"yaw": n[0] / iod, "pitch": n[1] / mouth[1] if mouth[1] else 0.0}


def frozen(point_sets):
    """A still picture fed as video gives exactly the same landmarks in every
    frame; a live camera always moves them a little."""
    first = point_sets[0]
    moved = max(
        _dist(p, q)
        for points in point_sets[1:]
        for p, q in zip(points, first, strict=True)
    )
    return moved < 0.05


def _solve(a, b):
    """Gaussian elimination with partial pivoting (8x8)."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[pivot][col]) < 1e-12:
            raise ValueError("degenerate points")
        m[col], m[pivot] = m[pivot], m[col]
        for r in range(n):
            if r != col:
                f = m[r][col] / m[col][col]
                for c in range(col, n + 1):
                    m[r][c] -= f * m[col][c]
    return [m[i][n] / m[i][i] for i in range(n)]


def homography(src, dst):
    a, b = [], []
    for (x, y), (u, v) in zip(src, dst, strict=True):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        b.append(u)
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        b.append(v)
    h = _solve(a, b)
    return [h[0:3], h[3:6], h[6:8] + [1.0]]


def parallax(front, turned):
    """Nose distance from where a flat picture would put it, in eye spacings."""
    planar = [0, 1, 3, 4]
    h = homography([front[i] for i in planar], [turned[i] for i in planar])
    x, y = front[2]
    w = h[2][0] * x + h[2][1] * y + h[2][2]
    px = (h[0][0] * x + h[0][1] * y + h[0][2]) / w
    py = (h[1][0] * x + h[1][1] * y + h[1][2]) / w
    return _dist((px, py), turned[2]) / (_dist(turned[0], turned[1]) or 1.0)


def unit(vector):
    norm = math.sqrt(sum(x * x for x in vector)) or 1.0
    return [x / norm for x in vector]


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def mean_vector(vectors):
    return unit([sum(column) / len(vectors) for column in zip(*vectors, strict=True)])


def best(probe, templates):
    return max(cosine(probe, t) for t in templates)


def median(values):
    ordered = sorted(values)
    mid = len(ordered) // 2
    return ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2


def flash_sequence(frames):
    """Screen colours in the order they were shown (repeats merged)."""
    order = []
    for frame in sorted(frames, key=lambda f: f["t"]):
        colour = frame.get("f")
        if colour and (not order or order[-1] != colour):
            order.append(colour)
    return order


def flash_response(frames, expected):
    """How the face colour followed the random screen colours.

    Returns (amplitude, matched, total). Each flash should push the face colour
    toward the flashed channel compared with the white baseline frames.
    """
    channel = {"r": 0, "g": 1, "b": 2}
    base = [f["c"] for f in frames if f.get("f") == "w" and _rgb(f.get("c"))]
    if not base:
        return 0.0, 0, len(expected)

    def chroma(c):
        total = sum(c) or 1.0
        return [v / total for v in c]

    base_chroma = [sum(ch) / len(base) for ch in zip(*map(chroma, base), strict=True)]
    shifts, matched = [], 0
    for colour in expected:
        shown = [f["c"] for f in frames if f.get("f") == colour and _rgb(f.get("c"))]
        if not shown:
            continue
        avg = [sum(ch) / len(shown) for ch in zip(*map(chroma, shown), strict=True)]
        delta = [avg[i] - base_chroma[i] for i in range(3)]
        shifts.append(max(abs(d) for d in delta))
        if max(range(3), key=lambda i: delta[i]) == channel[colour]:
            matched += 1
    amplitude = median(shifts) if shifts else 0.0
    return amplitude, matched, len(expected)


def _rgb(value):
    return (
        isinstance(value, list)
        and len(value) == 3
        and all(isinstance(v, int | float) and 0 <= v <= 255 for v in value)
    )
