"""Test the Bokeh map plotting accessors."""

from __future__ import annotations

import json

import ee
from bokeh.models import GeoJSONDataSource, TileRenderer
from bokeh.models.glyphs import ImageURL, Patches
from bokeh.plotting import figure

import ipygee  # noqa: F401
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


def test_feature_collection_plot_uses_registered_bokeh_accessor(monkeypatch):
    """FeatureCollection maps use GeoJSON data and Bokeh patches."""
    monkeypatch.setattr(ee.FeatureCollection, "getInfo", lambda _: FEATURE_COLLECTION)
    collection = ee.FeatureCollection([])

    chart = collection.bokeh.plot(figure=figure(), property="value")

    renderer = chart.renderers[0]
    assert isinstance(renderer.data_source, GeoJSONDataSource)
    assert isinstance(renderer.glyph, Patches)
    assert chart.right[0].title == "value"


def test_feature_collection_plot_projects_boundaries(monkeypatch):
    """FeatureCollection boundaries are projected before Bokeh renders them."""
    monkeypatch.setattr(ee.FeatureCollection, "getInfo", lambda _: FEATURE_COLLECTION)
    collection = ee.FeatureCollection([])

    chart = collection.bokeh.plot(figure=figure(), boundaries=True, crs="EPSG:3857")

    renderer = chart.renderers[0]
    source = renderer.data_source
    assert renderer.glyph.fill_alpha == 0
    assert chart.xaxis.axis_label == "Easting"
    assert abs(json.loads(source.geojson)["features"][0]["geometry"]["coordinates"][0][0][0]) > 100_000


def test_image_plot_adds_thumbnail_and_feature_collection_overlay():
    """Image maps contain both the thumbnail and requested vector overlay."""
    chart = ImageAccessor(_Image()).plot(
        bands=["value"],
        region=_Region(),
        figure=figure(),
        fc=_FeatureCollection(),
        min_value=-1,
        max_value=1,
    )

    assert isinstance(chart.renderers[0].glyph, ImageURL)
    assert chart.renderers[0].data_source.data["url"] == ["https://example.test/thumb.png"]
    assert isinstance(chart.renderers[1].data_source, GeoJSONDataSource)


def test_image_plot_validates_band_count():
    """Image maps only support pseudo-color and RGB band combinations."""
    try:
        ImageAccessor(_Image()).plot(bands=["red", "green"], region=_Region())
    except ValueError as error:
        assert str(error) == "Specify one band for pseudo-color or three bands for RGB"
    else:
        raise AssertionError("Expected a validation error for two selected bands")


def test_feature_collection_plot_adds_basemap_tile(monkeypatch):
    """A basemap projects the vectors to Web Mercator and prepends a tile layer."""
    monkeypatch.setattr(ee.FeatureCollection, "getInfo", lambda _: FEATURE_COLLECTION)
    collection = ee.FeatureCollection([])

    chart = collection.bokeh.plot(property="value", basemap="Esri.WorldGrayCanvas")

    tile_renderers = [r for r in chart.renderers if isinstance(r, TileRenderer)]
    assert len(tile_renderers) == 1
    assert "arcgisonline" in tile_renderers[0].tile_source.url.lower()
    projected_x = json.loads(chart.renderers[-1].data_source.geojson)["features"][0]["geometry"][
        "coordinates"
    ][0][0][0]
    assert abs(projected_x) > 100_000


def test_image_plot_uses_ee_tile_layer_when_tiles_true():
    """`tiles=True` skips the thumbnail and adds an EE XYZ tile layer instead."""
    chart = ImageAccessor(_Image()).plot(
        bands=["value"],
        region=_Region(),
        min_value=-1,
        max_value=1,
        tiles=True,
    )

    ee_tiles = [
        r for r in chart.renderers if isinstance(r, TileRenderer) and "earthengine" in r.tile_source.url
    ]
    assert len(ee_tiles) == 1
    assert "{X}" in ee_tiles[0].tile_source.url and "{Y}" in ee_tiles[0].tile_source.url
    assert not any(isinstance(r.glyph, ImageURL) for r in chart.renderers if hasattr(r, "glyph"))
    assert isinstance(chart.x_range, type(chart.x_range))  # ranges were pre-set for the tile map
    assert chart.x_range.start is not None and chart.x_range.end is not None


def test_image_plot_stacks_basemap_and_ee_tiles():
    """A basemap tile is drawn under the Earth Engine tile layer."""
    chart = ImageAccessor(_Image()).plot(
        bands=["value"],
        region=_Region(),
        min_value=-1,
        max_value=1,
        tiles=True,
        basemap="Esri.WorldGrayCanvas",
    )

    tile_renderers = [r for r in chart.renderers if isinstance(r, TileRenderer)]
    assert len(tile_renderers) == 2
    basemap_renderer, ee_renderer = tile_renderers
    assert "arcgisonline" in basemap_renderer.tile_source.url.lower()
    assert "earthengine" in ee_renderer.tile_source.url
    # The basemap must sit at a lower render level than the Earth Engine tiles.
    render_order = ["image", "underlay", "glyph", "annotation", "overlay"]
    assert render_order.index(basemap_renderer.level) < render_order.index(ee_renderer.level)


def _install_fc_tile_mock(monkeypatch):
    """Wire up a minimal ``ee.FeatureCollection`` capable of the ``tiles=True`` code path."""

    class _TileFetcher:
        url_format = "https://earthengine.googleapis.com/v1/projects/test/maps/xyz/tiles/{z}/{x}/{y}"

    class _Image:
        """Bare-minimum stand-in exposing only the calls the tile helper makes."""

        def __init__(self):
            self.paint_calls = []
            self.reduce_calls = []

        def byte(self):
            return self

        def paint(self, **kwargs):
            self.paint_calls.append(kwargs)
            return self

        def selfMask(self):
            return self

        def getMapId(self, visualisation):
            self.vis = visualisation
            return {"mapid": "xyz", "token": "", "tile_fetcher": _TileFetcher()}

    fake_image = _Image()
    monkeypatch.setattr(ee, "Image", lambda *args, **kwargs: fake_image)

    def _reduce_columns(self, reducer, selectors):
        class _Info:
            def getInfo(self_inner):
                return {"min": 0, "max": 10}

        return _Info()

    def _reduce_to_image(self, properties, reducer):
        return fake_image

    def _bounds_getInfo(self):
        # Two-triangle polygon spanning roughly ±0.1° for a small mercator extent.
        return {
            "type": "Polygon",
            "coordinates": [[[-0.1, -0.1], [0.1, -0.1], [0.1, 0.1], [-0.1, -0.1]]],
        }

    class _BoundsProxy:
        def getInfo(self_inner):
            return _bounds_getInfo(None)

    class _GeometryProxy:
        def bounds(self_inner):
            return _BoundsProxy()

    monkeypatch.setattr(ee.FeatureCollection, "reduceColumns", _reduce_columns, raising=False)
    monkeypatch.setattr(ee.FeatureCollection, "reduceToImage", _reduce_to_image, raising=False)
    monkeypatch.setattr(ee.FeatureCollection, "geometry", lambda self: _GeometryProxy(), raising=False)
    return fake_image


def test_feature_collection_plot_uses_ee_tile_layer_when_tiles_true(monkeypatch):
    """`tiles=True` on a FeatureCollection paints the boundaries and adds an EE tile layer."""
    fake_image = _install_fc_tile_mock(monkeypatch)
    collection = ee.FeatureCollection([])

    chart = collection.bokeh.plot(tiles=True, boundaries=True, color="#333333")

    tile_renderers = [r for r in chart.renderers if isinstance(r, TileRenderer)]
    assert len(tile_renderers) == 1
    assert "earthengine" in tile_renderers[0].tile_source.url
    assert "{X}" in tile_renderers[0].tile_source.url
    # `paint` was called on the empty image with the collection instead of `getInfo`.
    assert fake_image.paint_calls and fake_image.paint_calls[0]["color"] == 1
    assert fake_image.vis == {"palette": ["333333"]}
    # No client-side GeoJSON was fetched.
    assert not any(
        hasattr(r, "data_source") and isinstance(r.data_source, GeoJSONDataSource)
        for r in chart.renderers
    )


def test_feature_collection_plot_ee_tiles_color_by_property(monkeypatch):
    """`tiles=True` with a numeric property uses `reduceToImage` + a Bokeh color bar."""
    fake_image = _install_fc_tile_mock(monkeypatch)
    collection = ee.FeatureCollection([])

    chart = collection.bokeh.plot(
        tiles=True,
        property="value",
        cmap="viridis",
        basemap="Esri.WorldGrayCanvas",
    )

    tile_renderers = [r for r in chart.renderers if isinstance(r, TileRenderer)]
    assert len(tile_renderers) == 2
    assert "arcgisonline" in tile_renderers[0].tile_source.url.lower()
    assert "earthengine" in tile_renderers[1].tile_source.url
    assert fake_image.vis["min"] == 0 and fake_image.vis["max"] == 10
    assert isinstance(fake_image.vis["palette"], list) and fake_image.vis["palette"]
    # A color bar is attached to the right layout because coloring is numeric.
    assert chart.right and chart.right[0].title == "value"
