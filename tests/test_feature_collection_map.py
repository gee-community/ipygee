"""Offline regression tests for geetools-style Bokeh vector maps."""

import copy
import json

from bokeh.embed import json_item
from bokeh.models import CategoricalColorMapper, HoverTool
from bokeh.plotting import figure

from ipygee.ee_feature_collection import FeatureCollectionAccessor


class Collection:
    """Provide GeoJSON without Earth Engine authentication or network requests."""

    def getInfo(self):
        """Return a fresh polygon collection."""
        return copy.deepcopy(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {"system:index": "0", "value": 2, "zone": "forest"},
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [[[-1, 0], [0, 0], [0, 1], [-1, 0]]],
                        },
                    }
                ],
            }
        )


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
    data = json.loads(renderer.data_source.geojson)
    assert abs(data["features"][0]["geometry"]["coordinates"][0][0][0]) > 100_000


def test_categorical_property():
    """Support categorical properties as geetools does."""
    chart = FeatureCollectionAccessor(Collection()).plot(property="zone")
    assert next(iter(chart.select(type=CategoricalColorMapper))).factors == ["forest"]
    assert json_item(chart)
