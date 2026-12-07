"""Basemap definitions used by the notebook map."""

from __future__ import annotations

from ipyleaflet import TileLayer

BASEMAPS: dict[str, dict[str, str]] = {
    "OPENSTREETMAP": {
        "url": "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
        "attribution": "© OpenStreetMap contributors",
    },
    "LIGHT": {
        "url": "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
        "attribution": "Tiles © Esri",
    },
    "DARK": {
        "url": "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
        "attribution": "Tiles © Esri",
    },
    "ROADMAP": {
        "url": "https://mt1.google.com/vt/lyrs=m&x={x}&y={y}&z={z}",
        "attribution": "Map data © Google",
    },
    "SATELLITE": {
        "url": "https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}",
        "attribution": "Imagery © Google",
    },
    "TERRAIN": {
        "url": "https://mt1.google.com/vt/lyrs=p&x={x}&y={y}&z={z}",
        "attribution": "Map data © Google",
    },
    "HYBRID": {
        "url": "https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}",
        "attribution": "Imagery © Google",
    },
}
"""List of supported basemap names of the built-in basemaps. Users can still add custom ones if needed."""


def make_basemap(name: str) -> TileLayer:
    """Create a tile layer for a named built-in basemap."""
    try:
        definition = BASEMAPS[name]
    except KeyError as error:
        choices = ", ".join(BASEMAPS)
        raise ValueError(f"Unknown basemap {name!r}. Choose from: {choices}") from error

    return TileLayer(
        url=definition["url"],
        attribution=definition["attribution"],
        name=name,
        base=True,
        max_zoom=22,
    )
