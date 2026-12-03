"""Offline regression tests for geetools-style Bokeh vector maps."""

import copy
import json
from unittest.mock import patch

from bokeh.embed import json_item
from bokeh.models import CategoricalColorMapper, HoverTool
from bokeh.plotting import figure

from ipygee.ee_feature_collection import FeatureCollectionAccessor


class Collection:
    """Provide GeoJSON without Earth Engine authentication or network requests."""

    def __init__(self, features=None):
        """Initialize collection with optional features."""
        self.features = features

    def getInfo(self):
        """Return a fresh polygon collection."""
        features = self.features or [
            {
                "type": "Feature",
                "properties": {"system:index": "0", "value": 2, "zone": "forest"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[-1, 0], [0, 0], [0, 1], [-1, 0]]],
                },
            }
        ]
        return copy.deepcopy({"type": "FeatureCollection", "features": features})


def test_property_map():
    """Reuse a figure and attach a numeric color scale and hover tool."""
    chart = figure()
    result = FeatureCollectionAccessor(Collection()).plot(figure=chart, property="value")
    assert result is chart
    assert chart.right[0].title == "value"
    assert list(chart.select(type=HoverTool))
    assert json_item(chart)


def test_default_property():
    """Choose non-system properties first, matching geetools."""
    chart = FeatureCollectionAccessor(Collection()).plot()
    assert chart.right[0].title == "value"


def test_projected_boundaries():
    """Render projected outlines without a property color scale."""
    chart = FeatureCollectionAccessor(Collection()).plot(boundaries=True, crs="EPSG:3857", color="k")
    renderer = chart.renderers[0]
    assert renderer.glyph.fill_alpha == 0
    assert renderer.glyph.line_color == "#000000"
    assert not chart.right
    assert chart.xaxis.axis_label == "Easting"
    assert abs(renderer.data_source.data["xs"][0][0][0][0]) > 100_000


def test_polygon_holes_and_multipolygons():
    """Keep every exterior and interior ring nested for Bokeh's multi-polygons glyph."""
    from bokeh.models import MultiPolygons

    features = [
        {
            "type": "Feature",
            "properties": {"zone": "single"},
            "geometry": {
                "type": "Polygon",
                "coordinates": [
                    [[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]],
                    [[1, 1], [2, 1], [2, 2], [1, 2], [1, 1]],
                ],
            },
        },
        {
            "type": "Feature",
            "properties": {"zone": "multiple"},
            "geometry": {
                "type": "MultiPolygon",
                "coordinates": [
                    [
                        [[5, 0], [9, 0], [9, 4], [5, 4], [5, 0]],
                        [[6, 1], [7, 1], [7, 2], [6, 2], [6, 1]],
                    ],
                    [[[10, 0], [12, 0], [12, 2], [10, 2], [10, 0]]],
                ],
            },
        },
    ]
    for outlines_only in (False, True):
        chart = FeatureCollectionAccessor(Collection(features)).plot(
            property="zone", boundaries=outlines_only
        )
        renderer = next(item for item in chart.renderers if isinstance(item.glyph, MultiPolygons))
        assert renderer.glyph.fill_alpha == (0 if outlines_only else 1)
        assert renderer.data_source.data["zone"] == ["single", "multiple"]
        assert len(renderer.data_source.data["xs"][0][0]) == 2
        assert len(renderer.data_source.data["xs"][1]) == 2
        assert len(renderer.data_source.data["xs"][1][0]) == 2


def test_multipoints_expand_and_keep_properties():
    """Explode MultiPoint features into point rows without dropping properties."""
    from bokeh.models import Scatter

    collection = Collection(
        [
            {
                "type": "Feature",
                "properties": {"name": "two-points"},
                "geometry": {"type": "MultiPoint", "coordinates": [[1, 2], [3, 4]]},
            }
        ]
    )
    chart = FeatureCollectionAccessor(collection).plot(boundaries=True)
    renderer = next(item for item in chart.renderers if isinstance(item.glyph, Scatter))
    features = json.loads(renderer.data_source.geojson)["features"]
    assert [feature["properties"]["name"] for feature in features] == [
        "two-points",
        "two-points",
    ]
    assert [feature["geometry"]["type"] for feature in features] == ["Point", "Point"]


def test_categorical_property():
    """Support categorical properties as geetools does."""
    chart = FeatureCollectionAccessor(Collection()).plot(property="zone")
    assert next(iter(chart.select(type=CategoricalColorMapper))).factors == ["forest"]
    assert json_item(chart)


def test_histogram_uses_bin_edges():
    """Render histogram bins with their actual adjacent edges and counts."""
    from unittest.mock import Mock

    collection = Mock()
    collection.geetools.byProperties.return_value.getInfo.return_value = {
        "value": {"a": 0, "b": 1, "c": 2, "d": 3}
    }
    with patch("ipygee.ee_feature_collection.ee.List", side_effect=lambda values: values):
        chart = FeatureCollectionAccessor(collection).plot_hist(property="value", bins=2)
    renderer = chart.renderers[0]
    assert renderer.glyph.left == "left"
    assert renderer.glyph.right == "right"
    assert renderer.glyph.bottom == 0
    assert list(renderer.data_source.data["left"]) == [0, 1.5]
    assert list(renderer.data_source.data["right"]) == [1.5, 3]
    assert list(renderer.data_source.data["top"]) == [2, 2]
