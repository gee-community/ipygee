"""Test the Bokeh map plotting accessors."""

from __future__ import annotations

import ee
import numpy as np
import xarray as xr
from bokeh.models import MultiPolygons
from bokeh.models.glyphs import Image as ImageGlyph
from bokeh.plotting import figure

import ipygee  # noqa: F401
from ipygee.ee_feature_collection import FeatureCollectionAccessor
from ipygee.ee_image import ImageAccessor

FEATURE_COLLECTION = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "properties": {"value": 1},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[-1, 0], [0, 0], [0, 1], [-1, 0]]],
            },
        },
        {
            "type": "Feature",
            "properties": {"value": 2},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]],
            },
        },
    ],
}


class _Info:
    """Minimal Earth Engine object returning client-side data."""

    def __init__(self, value):
        self.value = value

    def getInfo(self):
        """Return the configured value."""
        return self.value


class _Region:
    """Minimal region with deterministic bounds."""

    def bounds(self):
        """Return the region bounds as GeoJSON."""
        return _Info(
            {
                "type": "Polygon",
                "coordinates": [[[-1, 0], [1, 0], [1, 1], [-1, 0]]],
            }
        )


class _Image:
    """Minimal Earth Engine image used to observe map rendering inputs."""

    def select(self, bands):
        """Validate and return the selected image."""
        assert bands == ["value"]
        return self

    def visualize(self, **kwargs):
        """Validate the visualisation parameters and return the image."""
        assert kwargs["bands"] == ["value"]
        assert kwargs["min"] == -1
        assert kwargs["max"] == 1
        assert kwargs["palette"]
        return self

    def getThumbURL(self, parameters):
        """Validate the thumbnail parameters and return a stable test URL."""
        assert parameters["format"] == "png"
        return "https://example.test/thumb.png"

    def getMapId(self, visualisation):
        """Return a stable Earth Engine mapid dictionary."""
        assert visualisation["bands"] == ["value"]

        class _TileFetcher:
            url_format = "https://earthengine.googleapis.com/v1/projects/test/maps/abc/tiles/{z}/{x}/{y}"

        return {"mapid": "abc", "token": "", "tile_fetcher": _TileFetcher()}


class _FeatureCollection:
    """Minimal feature collection used as an image overlay."""

    def getInfo(self):
        """Return the overlay features."""
        return FEATURE_COLLECTION


def test_feature_collection_plot_uses_multi_polygon_glyph():
    """FeatureCollection maps use nested polygon coordinates and Bokeh glyphs."""
    chart = FeatureCollectionAccessor(_FeatureCollection()).plot(figure=figure(), property="value")

    renderer = chart.renderers[0]
    assert isinstance(renderer.glyph, MultiPolygons)
    assert renderer.data_source.data["xs"][0][0][0] == [-1, 0, 0, -1]
    assert chart.right[0].title == "value"


def test_feature_collection_plot_projects_boundaries():
    """FeatureCollection boundaries are projected before Bokeh renders them."""
    chart = FeatureCollectionAccessor(_FeatureCollection()).plot(
        figure=figure(), boundaries=True, crs="EPSG:3857"
    )

    renderer = chart.renderers[0]
    source = renderer.data_source
    assert renderer.glyph.fill_alpha == 0
    assert chart.xaxis.axis_label == "Easting"
    assert abs(source.data["xs"][0][0][0][0]) > 100_000


def test_image_plot_raster_and_feature_collection_overlay(monkeypatch):
    """Image maps render mocked raster pixels and overlay polygon features."""
    values = np.array([[[0.0, 1.0], [2.0, 3.0]]])
    dataset = xr.Dataset({"value": (("time", "height", "width"), values)})
    grid = {"crs_transform": (1, 0, 0, 0, -1, 1), "shape_2d": (2, 2)}
    monkeypatch.setattr("ipygee.ee_image.helpers.fit_geometry", lambda **kwargs: grid)
    monkeypatch.setattr("ipygee.ee_image.ee.ImageCollection", lambda images: images)
    monkeypatch.setattr("ipygee.ee_image.xarray.open_dataset", lambda *args, **kwargs: dataset)
    monkeypatch.setattr(ee.FeatureCollection, "getInfo", lambda _: FEATURE_COLLECTION)
    chart = ImageAccessor(_Image()).plot(
        bands=["value"],
        region=_Region(),
        figure=figure(),
        fc=_FeatureCollection(),
        min_value=-1,
        max_value=1,
    )

    image_renderer, overlay_renderer = chart.renderers
    assert isinstance(image_renderer.glyph, ImageGlyph)
    np.testing.assert_equal(image_renderer.data_source.data["image"][0], np.flipud(values[0]))
    assert isinstance(overlay_renderer.glyph, MultiPolygons)
    assert overlay_renderer.data_source.data["value"] == [1, 2]


def test_image_plot_validates_band_count():
    """Image maps only support pseudo-color and RGB band combinations."""
    try:
        ImageAccessor(_Image()).plot(bands=["red", "green"], region=_Region())
    except ValueError as error:
        assert str(error) == "Specify one band for pseudo-color or three bands for RGB"
    else:
        raise AssertionError("Expected a validation error for two selected bands")
