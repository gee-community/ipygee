"""Tests for the notebook-facing map integration."""

from __future__ import annotations

import ee
import ipyleaflet as ipl
import pytest

from ipygee import Map
from ipygee.map import BASEMAPS, compute_zoom_for_bounds, make_basemap


def test_map_import_and_construction():
    """The public map can be constructed in an authenticated notebook."""
    map_widget = Map(gee=False)

    assert isinstance(map_widget, ipl.Map)
    assert len(map_widget.layers) == 1
    assert map_widget.layers[0].name == "OpenStreetMap"
    assert len(map_widget.controls) >= 3


def test_custom_basemaps_and_invalid_name():
    """Built-in basemaps produce tile layers and reject unknown names."""
    assert set(BASEMAPS) >= {"OpenStreetMap", "LIGHT", "DARK", "HYBRID"}
    assert isinstance(make_basemap("HYBRID"), ipl.TileLayer)
    with pytest.raises(ValueError, match="Unknown basemap"):
        make_basemap("not-a-basemap")


def test_fit_bounds_uses_map_center_and_zoom():
    """Bounds fitting sets a valid center and calculated zoom without JS calls."""
    map_widget = Map(gee=False)
    map_widget.fit_bounds(((10, 20), (30, 40)))

    assert tuple(map_widget.center) == (20, 30)
    assert map_widget.min_zoom <= map_widget.zoom <= map_widget.max_zoom
    assert compute_zoom_for_bounds(((10, 20), (30, 40))) > 0


def test_add_and_remove_layer_by_key():
    """Overlay layers can be replaced and removed through stable keys."""
    map_widget = Map(gee=False)
    layer = ipl.TileLayer(url="https://example.test/{z}/{x}/{y}.png", name="overlay")
    map_widget.add_layer(layer, key="overlay")

    assert map_widget.find_layer("overlay") is layer
    map_widget.remove_layer("overlay")
    assert map_widget.find_layer("overlay", none_ok=True) is None


def test_add_ee_layer_uses_earth_engine_tile_url():
    """A real Earth Engine image is attached as a native tile layer."""
    map_widget = Map()
    image = ee.Image.constant(1)
    layer = map_widget.add_ee_layer(image, {"min": 0, "max": 1}, name="test image")

    assert isinstance(layer, ipl.TileLayer)
    assert "earthengine.googleapis.com" in layer.url
    assert map_widget.find_layer("test image") is layer


def test_disabled_earth_engine_raises_before_request():
    """The gee constructor flag blocks EE operations without authentication."""
    map_widget = Map(gee=False)

    with pytest.raises(RuntimeError, match="disabled"):
        map_widget.add_ee_layer(None)
