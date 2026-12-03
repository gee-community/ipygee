"""Map extent and zoom calculations."""

from __future__ import annotations

import math
from collections.abc import Sequence

from pyproj import Transformer

_EARTH_CIRCUMFERENCE = 2 * math.pi * 6_378_137
_TILE_SIZE = 256


def compute_center(bounds: Sequence[Sequence[float]]) -> tuple[float, float]:
    """Return the latitude and longitude center of Leaflet bounds."""
    (south, west), (north, east) = bounds
    return (south + north) / 2, (west + east) / 2


def compute_zoom_for_bounds(
    bounds: Sequence[Sequence[float]],
    map_width_px: int = 1024,
    map_height_px: int = 576,
    min_zoom: int | None = 0,
    max_zoom: int | None = 24,
) -> int:
    """Return the largest Web Mercator zoom that fits bounds in a viewport."""
    (south, west), (north, east) = bounds
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
    min_x, min_y = transformer.transform(west, south)
    max_x, max_y = transformer.transform(east, north)
    span_x = abs(max_x - min_x)
    span_y = abs(max_y - min_y)

    if span_x == 0 and span_y == 0:
        return max_zoom if max_zoom is not None else 24

    resolution = max(span_x / max(map_width_px, 1), span_y / max(map_height_px, 1))
    zoom = math.floor(math.log2(_EARTH_CIRCUMFERENCE / (_TILE_SIZE * resolution)))
    if min_zoom is not None:
        zoom = max(zoom, min_zoom)
    if max_zoom is not None:
        zoom = min(zoom, max_zoom)
    return zoom
