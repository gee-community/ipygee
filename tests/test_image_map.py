"""Offline tests for geetools-style image maps."""

from contextlib import ExitStack
from unittest.mock import patch

import numpy as np
import pytest
import xarray as xr
from bokeh.embed import json_item
from bokeh.plotting import figure

from ipygee.ee_image import ImageAccessor


class Region:
    """Provide deterministic region bounds."""

    def bounds(self):
        """Return the bounding geometry."""
        return self

    def getInfo(self):
        """Return GeoJSON bounds."""
        return {
            "type": "Polygon",
            "coordinates": [[[0, 0], [3, 0], [3, 2], [0, 2], [0, 0]]],
        }


@pytest.fixture
def raster():
    """Mock the Earth Engine transport while retaining real Xarray arrays."""
    values = np.array([[[0.0, 1.0, 2.0], [3.0, 4.0, np.nan]]])
    dataset = xr.Dataset(
        {band: (("time", "height", "width"), values.copy()) for band in ["red", "green", "blue"]}
    )
    grid = {"crs_transform": (1, 0, 0, 0, -1, 2), "shape_2d": (3, 2)}
    with ExitStack() as stack:
        stack.enter_context(patch("ipygee.ee_image.helpers.fit_geometry", return_value=grid))
        stack.enter_context(patch("ipygee.ee_image.ee.ImageCollection"))
        reader = stack.enter_context(patch("ipygee.ee_image.xarray.open_dataset", return_value=dataset))
        yield values[0], reader


def test_single_band_map(raster):
    """Keep north-up orientation, extent, limits and the existing figure."""
    from unittest.mock import Mock

    values, reader = raster
    chart = figure()
    result = ImageAccessor(Mock()).plot(["red"], Region(), figure=chart, min_value=-1, max_value=5)
    assert result is chart
    renderer = chart.renderers[0]
    np.testing.assert_equal(renderer.data_source.data["image"][0], np.flipud(values))
    assert renderer.glyph.dw == 3
    assert renderer.glyph.dh == 2
    assert chart.right[0].color_mapper.low == -1
    assert chart.right[0].color_mapper.high == 5
    assert reader.call_args.kwargs["engine"] == "ee"
    assert json_item(chart)


def test_rgb_map(raster):
    """Pack RGB pixels and leave masked pixels transparent."""
    from unittest.mock import Mock

    chart = ImageAccessor(Mock()).plot(["red", "green", "blue"], Region())
    packed = chart.renderers[0].data_source.data["image"][0]
    assert packed.dtype == np.uint32
    assert packed.shape == (2, 3)
    assert packed[0, 2] >> 24 == 0
    assert packed[1, 0] >> 24 == 255
    assert not chart.right
    assert json_item(chart)


def test_vector_overlay(raster):
    """Delegate outlines to the FeatureCollection Bokeh accessor."""
    from unittest.mock import Mock

    collection = Mock()
    with patch("ipygee.ee_image.FeatureCollectionAccessor.plot") as overlay:
        chart = ImageAccessor(Mock()).plot(["red"], Region(), fc=collection, color="teal")
    overlay.assert_called_once_with(figure=chart, boundaries=True, crs="EPSG:4326", color="teal")


def test_invalid_band_count():
    """Reject unsupported band combinations before requesting data."""
    with pytest.raises(ValueError, match="one band.*three bands"):
        ImageAccessor(None).plot(["red", "green"], Region())


def test_invalid_scale():
    """Reject nonpositive pixel sizes before requesting data."""
    with pytest.raises(ValueError, match="positive finite"):
        ImageAccessor(None).plot(["red"], Region(), scale=0)
