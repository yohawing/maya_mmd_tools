"""Per-material transparency classification by sampling texture alpha inside the
material's *used* UV region.

MMD models routinely share one atlas texture across many materials and save it as
32-bit RGBA even when opaque, so neither the file extension nor a whole-texture
alpha scan can tell whether a given material is actually transparent (a mostly
transparent atlas may only expose an opaque sub-region to a material, and vice
versa). This module rasterizes each material's UV triangles and samples the
texture alpha only at the texels the material covers, then classifies it.

Ported from the three-mmd-loader reference implementation
(``src/three/textures.ts`` :: ``evaluateMmdTextureAlphaGeometry`` /
``evaluateAlphaStats``). Pure Python so it works under every supported Maya
(Maya 2024's mayapy has no numpy).
"""

import math
import os

# Classification results (mapped to mesh_converter technique modes by the caller).
#   reference "opaque"    -> opaque
#   reference "alphaTest" -> cutout (hard-edged, depth-write ON + clip)
#   reference "alphaBlend"-> blend  (soft translucent, depth-write OFF)
MODE_OPAQUE = "opaque"
MODE_CUTOUT = "cutout"
MODE_BLEND = "blend"

# Classification thresholds (spec §8.2 (C)).
# NOTE: the opaque cutoff is 255, NOT three.js/babylon's 195. Real MMD (and the
# faithful saba) has no opaque alpha cutoff -- it always multiplies diffuse alpha
# and alpha-blends. The old 195 absorbed the 195-254 soft band and painted soft
# hair tips (~213/255) fully opaque, diverging from the golden. Raising it to 255
# forces "any sub-255 soft mask -> alphaBlend". (alphaBlendThreshold=100 and
# partial-ratio=0.25 match the reference loaders.)
TEXTURE_OPAQUE_ALPHA_THRESHOLD = 255
TEXTURE_ALPHA_BLEND_THRESHOLD = 100
PARTIAL_ALPHA_RATIO_THRESHOLD = 0.25

# UV triangles are rasterized into a fixed grid (clamped to texture size) to
# sample the used texels (spec §8.2 (B)).
_SCAN_RESOLUTION = 512
# Stride for the whole-texture material fallback (spec §8.2 (B) step 5).
_WHOLE_SCAN_STRIDE = 4
# These limits are part of the cross-runtime classifier contract.  The C++
# implementation mirrors them so malformed UVs cannot turn classification into
# an unbounded raster job.
_MAX_TILE_SPAN = 64
_MAX_UV_MAGNITUDE = 1_000_000.0
_MAX_RASTER_SAMPLES = _SCAN_RESOLUTION * _SCAN_RESOLUTION

# Texture v axis: MMD/PMX uv origin is top-left; MImage rows are bottom-up, so the
# v coordinate is flipped when indexing the alpha plane. Validated against YYB
# Miku (body/q3 used regions -> opaque, hair -> cutout).
_FLIP_V = True


class _AlphaStats:
    __slots__ = ("min_alpha", "max_alpha", "middle_total", "middle_count", "sample_count")

    def __init__(self, samples):
        self.min_alpha = min(samples)
        self.max_alpha = max(samples)
        self.sample_count = len(samples)
        opaque = samples.count(255)
        self.middle_count = len(samples) - opaque - samples.count(0)
        self.middle_total = sum(samples) - 255 * opaque


def _evaluate(stats, opaque_threshold=TEXTURE_OPAQUE_ALPHA_THRESHOLD) -> str:
    if stats.sample_count == 0 or stats.min_alpha >= opaque_threshold:
        return MODE_OPAQUE
    if stats.middle_count / stats.sample_count >= PARTIAL_ALPHA_RATIO_THRESHOLD:
        return MODE_BLEND
    average_middle = stats.middle_total / stats.middle_count if stats.middle_count else 0
    return MODE_CUTOUT if average_middle + TEXTURE_ALPHA_BLEND_THRESHOLD < stats.max_alpha else MODE_BLEND


def _round_half_away_from_zero(value):
    # C++ std::llround rounds half away from zero; Python round() uses bankers'
    # rounding, which differs at texel boundaries (notably for wrapped UVs).
    magnitude = math.floor(abs(value) + 0.5)
    return -magnitude if value < 0.0 else magnitude


def _sample_alpha(alpha, width, height, u, v):
    x = _round_half_away_from_zero(u * width) % width
    y = _round_half_away_from_zero(v * height) % height
    if x < 0:
        x += width
    if y < 0:
        y += height
    return alpha[y * width + x]


def _alpha_rows(alpha, width, height, resolution):
    """Map grid centers to wrapped texels, building only the rows used."""
    centers = [(i + 0.5) / resolution for i in range(resolution)]
    columns = [_round_half_away_from_zero(u * width) % width for u in centers]
    offsets = [(_round_half_away_from_zero(v * height) % height) * width for v in centers]
    rows = {}

    def row(y):
        start = offsets[y]
        if start not in rows:
            rows[start] = bytes(map(alpha[start:start + width].__getitem__, columns))
        return rows[start]

    return row


def _record_triangle_tile(samples, row, ax, ay, bx, by, cx, cy, resolution):
    """Append the grid centers inside one triangle, a row span at a time."""
    points = [(ax * resolution, ay * resolution), (bx * resolution, by * resolution),
              (cx * resolution, cy * resolution)]
    (rax, ray), (rbx, rby), (rcx, rcy) = points
    denominator = (rby - rcy) * (rax - rcx) + (rcx - rbx) * (ray - rcy)
    if abs(denominator) < 1e-9:
        return
    if denominator < 0:
        points.reverse()
    lefts, rights = [], []
    for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]):
        dy = y2 - y1
        # The row range already bounds the triangle along horizontal edges.
        if abs(dy) > 1e-12:
            (rights if dy > 0 else lefts).append((x1 - 0.5, y1 - 0.5, (x2 - x1) / dy))
    first_y = max(0, math.ceil(min(ray, rby, rcy) - 0.5))
    last_y = min(resolution - 1, math.floor(max(ray, rby, rcy) - 0.5))
    for y in range(first_y, last_y + 1):
        left = max(0, math.ceil(max(x + (y - y1) * slope for x, y1, slope in lefts)))
        right = min(resolution - 1, math.floor(min(x + (y - y1) * slope for x, y1, slope in rights)))
        if left <= right:
            samples.extend(row(y)[left:right + 1])
            if len(samples) >= _MAX_RASTER_SAMPLES:
                del samples[_MAX_RASTER_SAMPLES:]
                return


def _record_triangle(samples, row, alpha, width, height, ax, ay, bx, by, cx, cy, resolution):
    # Tiling: replicate triangles whose UVs fall outside [0, 1] so wrapped texels
    # are sampled (matches the reference's shift loop).
    before = len(samples)
    min_u = min(ax, bx, cx)
    max_u = max(ax, bx, cx)
    min_v = min(ay, by, cy)
    max_v = max(ay, by, cy)
    first_u = math.ceil(-max_u)
    last_u = math.floor(1 - min_u)
    first_v = math.ceil(-max_v)
    last_v = math.floor(1 - min_v)
    # Match the native bounded-runtime contract: very large wrap spans skip
    # tiled rasterization and use the vertex fallback below.
    if last_u - first_u <= _MAX_TILE_SPAN and last_v - first_v <= _MAX_TILE_SPAN:
        for shift_u in range(first_u, last_u + 1):
            for shift_v in range(first_v, last_v + 1):
                _record_triangle_tile(
                    samples,
                    row,
                    ax + shift_u,
                    ay + shift_v,
                    bx + shift_u,
                    by + shift_v,
                    cx + shift_u,
                    cy + shift_v,
                    resolution,
                )
                if len(samples) >= _MAX_RASTER_SAMPLES:
                    return
    # Triangle fallback (spec §8.2 (B) step 4): a degenerate / sub-texel triangle
    # may cover no grid cell; sample its three vertices so it still contributes.
    if len(samples) == before:
        for u, v in ((ax, ay), (bx, by), (cx, cy)):
            samples.append(_sample_alpha(alpha, width, height, u, v))
            if len(samples) >= _MAX_RASTER_SAMPLES:
                return


def load_texture_alpha(path):
    """Read a texture's alpha plane via Maya's MImage.

    Returns ``(alpha, width, height)`` where ``alpha`` is a row-major ``bytes`` of
    length ``width * height``, or ``None`` if the file cannot be read.
    """
    try:
        import ctypes

        import maya.api.OpenMaya as om

        image = om.MImage()
        image.readFromFile(path)
        width, height = image.getSize()
        if width <= 0 or height <= 0:
            return None
        count = width * height * 4
        buffer = (ctypes.c_ubyte * count).from_address(image.pixels())
        # Slice bytes, not the ctypes array, to avoid a Python list per image.
        alpha = bytes(buffer)[3::4]
        return alpha, width, height
    except Exception:
        return None


def classify_uv_triangles(
    alpha, width, height, uv_triangles, resolution=_SCAN_RESOLUTION,
    opaque_threshold=TEXTURE_OPAQUE_ALPHA_THRESHOLD,
) -> str:
    """Classify transparency from alpha sampled within the given UV triangles.

    ``uv_triangles`` is an iterable of ``(ax, ay, bx, by, cx, cy)`` tuples.

    The native classifier shares this behavioral contract: malformed,
    non-finite, or over-magnitude UV triangles are ignored; wrapped tiling is
    limited to a 64-tile span and then falls back to the three vertices;
    no-coverage falls back to every fourth texel; and raster work is capped at
    ``512 * 512`` samples.  Invalid dimensions or alpha buffers classify as
    opaque (fail closed).
    """
    try:
        requested_resolution = int(resolution)
    except (TypeError, ValueError, OverflowError):
        return MODE_OPAQUE
    if (
        alpha is None
        or width <= 0
        or height <= 0
        or len(alpha) != width * height
        or requested_resolution <= 0
    ):
        return MODE_OPAQUE
    scan_resolution = min(requested_resolution, max(width, height), _SCAN_RESOLUTION)
    samples = bytearray()
    row = _alpha_rows(alpha, width, height, scan_resolution)
    try:
        triangles = iter(uv_triangles)
    except TypeError:
        triangles = iter(())
    for triangle in triangles:
        try:
            ax, ay, bx, by, cx, cy = (float(value) for value in triangle)
        except (TypeError, ValueError):
            continue
        if _FLIP_V:
            ay = 1.0 - ay
            by = 1.0 - by
            cy = 1.0 - cy
        if not all(
            math.isfinite(value)
            and abs(value) <= _MAX_UV_MAGNITUDE
            for value in (ax, ay, bx, by, cx, cy)
        ):
            continue
        _record_triangle(samples, row, alpha, width, height, ax, ay, bx, by, cx, cy, scan_resolution)
        if len(samples) >= _MAX_RASTER_SAMPLES:
            break
    if not samples:
        samples = alpha[:_MAX_RASTER_SAMPLES * _WHOLE_SCAN_STRIDE:_WHOLE_SCAN_STRIDE]
    return _evaluate(_AlphaStats(samples), opaque_threshold=opaque_threshold)


_ALPHA_CAPABLE_EXTENSIONS = {".png", ".tga", ".tif", ".tiff", ".dds"}


def classify_material(
    resolved_texture_path, uv_triangles, alpha_cache=None, resolution=_SCAN_RESOLUTION,
    opaque_threshold=TEXTURE_OPAQUE_ALPHA_THRESHOLD,
):
    """Classify one material from its resolved texture path and used UV triangles.

    Returns one of ``MODE_OPAQUE`` / ``MODE_CUTOUT`` / ``MODE_BLEND``. Materials
    without an alpha-capable texture (or unreadable ones) resolve to opaque.
    ``alpha_cache`` (optional dict) memoizes decoded textures across materials.
    """
    if not resolved_texture_path:
        return MODE_OPAQUE
    if os.path.splitext(resolved_texture_path)[1].lower() not in _ALPHA_CAPABLE_EXTENSIONS:
        return MODE_OPAQUE
    if not os.path.isfile(resolved_texture_path):
        return MODE_OPAQUE

    loaded = None
    if alpha_cache is not None and resolved_texture_path in alpha_cache:
        loaded = alpha_cache[resolved_texture_path]
    else:
        loaded = load_texture_alpha(resolved_texture_path)
        if alpha_cache is not None:
            alpha_cache[resolved_texture_path] = loaded
    if not loaded:
        return MODE_OPAQUE

    alpha, width, height = loaded
    if alpha is None or width <= 0 or height <= 0 or len(alpha) != width * height:
        return MODE_OPAQUE
    # Fast path: a fully opaque texture (every texel >= threshold) is opaque
    # regardless of UV coverage.
    if isinstance(alpha, bytes) and opaque_threshold == 255:
        opaque = alpha.count(255) == len(alpha)
    else:
        opaque = min(alpha) >= opaque_threshold
    if opaque:
        return MODE_OPAQUE
    return classify_uv_triangles(
        alpha, width, height, uv_triangles, resolution=resolution, opaque_threshold=opaque_threshold
    )
