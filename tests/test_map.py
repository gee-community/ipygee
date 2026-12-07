"""Tests for the notebook-facing map integration."""

from __future__ import annotations

import ee
import ipyleaflet as ipl
import pytest

from ipygee import Map
from ipygee.map import BASEMAPS, make_basemap


def test_map_import_and_construction():
    """The public map can be constructed in an authenticated notebook."""
    map_widget = Map()

    assert isinstance(map_widget, ipl.Map)
    assert len(map_widget.layers) == 1
    assert map_widget.layers[0].name == "OPENSTREETMAP"
    assert any(isinstance(control, ipl.LayersControl) for control in map_widget.controls)
    assert any(isinstance(control, ipl.ScaleControl) for control in map_widget.controls)


def test_custom_basemaps_and_invalid_name():
    """Built-in basemaps produce tile layers and reject unknown names."""
    assert set(BASEMAPS) >= {"OPENSTREETMAP", "LIGHT", "DARK", "HYBRID"}
    assert isinstance(make_basemap("HYBRID"), ipl.TileLayer)
    with pytest.raises(ValueError, match="Unknown basemap"):
        make_basemap("not-a-basemap")


def test_fit_bounds_uses_map_center_and_zoom():
    """Bounds fitting sets a valid center and calculated zoom without JS calls."""
    map_widget = Map()
    map_widget.fit_bounds(((10, 20), (30, 40)))

    assert tuple(map_widget.center) == (20, 30)
    assert map_widget.min_zoom <= map_widget.zoom <= map_widget.max_zoom


def test_add_and_remove_layer_by_key():
    """Earth Engine layers can be replaced and removed through stable keys."""
    map_widget = Map()
    image = ee.Image.constant(1)
    params = {"bands": ["constant"], "min": 0, "max": 1}
    original = map_widget.add_ee_layer(image, params, name="original", key="overlay")
    layer = map_widget.add_ee_layer(image, params, name="replacement", key="overlay")

    assert map_widget.find_layer("overlay") is layer
    assert original not in map_widget.layers
    assert len(map_widget.layers) == 2
    map_widget.remove_layer("overlay")
    assert map_widget.find_layer("overlay", none_ok=True) is None
    assert layer not in map_widget.layers


def test_add_ee_layer_uses_earth_engine_tile_url():
    """A real Earth Engine image is attached as a native tile layer."""
    map_widget = Map()
    image = ee.Image.constant(1)
    layer = map_widget.add_ee_layer(image, {"min": 0, "max": 1}, name="test image")

    assert isinstance(layer, ipl.TileLayer)
    assert "earthengine.googleapis.com" in layer.url
    assert map_widget.find_layer("test image") is layer


def test_add_ee_layer_rejects_invalid_object():
    """Unsupported objects are rejected before requesting map tiles."""
    map_widget = Map()

    with pytest.raises(TypeError, match="ee_object must be"):
        map_widget.add_ee_layer(None)
