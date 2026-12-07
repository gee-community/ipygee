"""Earth Engine tile layer model."""

from __future__ import annotations

from typing import Any

from ipyleaflet import TileLayer
from traitlets import Any as AnyTrait


class EELayer(TileLayer):
    """A Leaflet tile layer that retains its source Earth Engine object."""

    ee_object = AnyTrait(default_value=None, allow_none=True).tag(sync=False)

    def __init__(self, ee_object: Any, **kwargs: Any) -> None:
        """
        Create a tile layer and retain its Earth Engine source on the Python side.

        Args:
            ee_object: Earth Engine object represented by this layer. It is not synchronized to the browser.
            **kwargs: Options forwarded to :class:`ipyleaflet.TileLayer`.
        """
        super().__init__(**kwargs)
        self.ee_object = ee_object
