"""Interactive ipyleaflet maps with Earth Engine tile-layer support."""

from __future__ import annotations

import itertools
import math
from typing import Any, Iterator

import ee
import ipyleaflet as ipl
from pyproj import Transformer

from ..sidecar import HasSideCar
from .basemaps import make_basemap
from .layer import EELayer
from .visualization import resolve_layer_visualization

_EARTH_CIRCUMFERENCE = 2 * math.pi * 6_378_137
_TILE_SIZE = 256


class Map(ipl.Map, HasSideCar):
    """Interactive notebook map for basemaps and Earth Engine layers."""

    sidecar_title = "Map"
    """Title used when the map is sidecarred in jupyterlab"""

    _layer_counter: Iterator[int]
    """Counter for generating unique layer names."""

    _layer_keys: dict[str, ipl.Layer]
    """Dictionary to keep track of added layers by key."""

    def __init__(
        self,
        basemaps: list[str] = ["OPENSTREETMAP"],
        center: tuple[float, float] = (0, 0),
        zoom: int = 3,
        min_zoom: int = 3,
        max_zoom: int = 24,
        scroll_wheel_zoom: bool = True,
    ) -> None:
        """
        Initialize an ipyleaflet map with built-in Earth Engine rendering.

        This class extends :class:`ipyleaflet.Map` with notebook-friendly
        support for displaying Earth Engine ``Image`` and ``ImageCollection``
        rasters, as well as ``FeatureCollection`` vectors. Earth Engine objects
        can be passed directly to :meth:`add_ee_layer`; ipygee obtains the
        Earth Engine tile information and creates the corresponding ipyleaflet
        layer, while ipyleaflet manages requesting and displaying tiles in the
        browser. Notebook users therefore work with Earth Engine objects
        without manually constructing tile URLs or wiring the browser layer.

        Args:
            basemaps: Names of built-in basemaps to add initially. set empty to start without basemaps.
            center: Initial map center as a ``(latitude, longitude)`` pair.
            zoom: Initial zoom level.
            min_zoom: Lowest zoom level allowed by the map.
            max_zoom: Highest zoom level allowed by the map.
            scroll_wheel_zoom: Whether scrolling the mouse wheel changes the zoom level.
        """
        # Initialize the ipyleaflet map with the specified parameters and basemaps
        super().__init__(
            center=center,
            zoom=zoom,
            min_zoom=min_zoom,
            max_zoom=max_zoom,
            scroll_wheel_zoom=scroll_wheel_zoom,
            layers=[],
        )

        # initialize the dictionary to keep track of added layers by key
        # this allows for easy removal or updating of layers later
        self._layer_keys: dict[str, ipl.Layer] = {}
        self._layer_counter = itertools.count()

        # add the required basemaps
        for basemap in basemaps:
            self.add_basemap(basemap)

        # 2 controls are compulsory for the map: LayersControl and ScaleControl
        # they are added here but can still be removed down the road.
        self.add(ipl.LayersControl(position="topright"))
        self.add(ipl.ScaleControl(position="bottomleft", imperial=False))

    def add_basemap(self, basemap: str) -> ipl.TileLayer:
        """
        Add a built-in basemap layer and return it.

        Args:
            basemap: Name of the built-in basemap to add.

        Returns:
            The added basemap layer.
        """
        layer = make_basemap(basemap)
        self.add(layer)
        return layer

    def add_ee_layer(
        self,
        ee_object: ee.ComputedObject,
        vis_params: dict[str, Any] | None = None,
        name: str = "",
        shown: bool = True,
        opacity: float = 1.0,
        viz_name: str | None = None,
        key: str = "",
        autocenter: bool = False,
    ) -> EELayer:
        """
        Render an Earth Engine image or vector object as map tiles.

        This method ensures that the Earth Engine object is converted to an image
        before rendering, and handles visualization parameters appropriately.

        Args:
            ee_object: The Earth Engine object to render.
            vis_params: Visualization parameters for the object.
            name: Name of the layer.
            shown: Whether the layer is initially visible.
            opacity: Opacity of the layer.
            viz_name: Name of the visualization preset.
            key: Unique key to identify the layer.
            autocenter: Whether to automatically center the map on the object.

        Returns:
            The added Earth Engine layer.
        """
        # clamp badly set opacity values
        opacity = max(0, min(1, opacity))

        # the final displayed information can only be an image so we sanitize the
        # rendering of EE objects by forcing their final types to images.
        if isinstance(ee_object, ee.ImageCollection):
            source = ee_object
            image = ee_object.mosaic()
        elif isinstance(ee_object, ee.Image):
            source = ee_object
            image = ee_object
        elif isinstance(ee_object, ee.Geometry):
            source = ee.FeatureCollection([ee.Feature(ee_object)])
            image = None
        elif isinstance(ee_object, ee.Feature):
            source = ee.FeatureCollection([ee_object])
            image = None
        elif isinstance(ee_object, ee.FeatureCollection):
            source = ee_object
            image = None
        else:
            raise TypeError("ee_object must be an Earth Engine image, collection, or vector")

        # Resolve direct parameters or stored presets into an EE render image and map parameters.
        render_image, params = resolve_layer_visualization(source, image, vis_params, viz_name)

        # finally we add the layer to the map or replace an existing one if the
        # key matches
        map_id = render_image.getMapId(params)
        tile_url = map_id["tile_fetcher"].url_format
        next_id = next(c for c in self._layer_counter if f"Layer {c}" not in self._layer_keys)
        layer_name = name or f"Layer {next_id}"
        layer = EELayer(
            ee_object,
            url=tile_url,
            name=layer_name,
            attribution="Google Earth Engine",
            opacity=opacity,
            visible=shown,
            max_zoom=24,
        )
        layer_key = key or layer_name
        if layer_key in self._layer_keys:
            self.remove_layer(layer_key, none_ok=True)
        self._layer_keys[layer_key] = layer
        self.add(layer)
        if autocenter:
            self.zoom_ee_object(ee_object)
        return layer

    def find_layer(
        self,
        key: str | int | ipl.Layer,
        none_ok: bool = False,
    ) -> ipl.Layer | None:
        """
        Find a layer currently attached to the map.

        Layers can be looked up by their registered key, their ``name``, their
        position in the map's layer sequence, or by passing the layer object
        itself. String lookup checks the key registry first and then searches
        layer names. Integer lookup uses normal Python sequence indexing,
        including negative indexes. The search includes basemaps and other map
        layers.

        Args:
            key: Registered layer key, layer name, zero-based layer index, or the layer object to find.
            none_ok: If ``True``, return ``None`` when no matching layer exists. If ``False``, a missing layer raises ``ValueError``.

        Returns:
            The matching ipyleaflet layer, or ``None`` when no match exists and ``none_ok`` is ``True``.

        Raises:
            TypeError: If ``key`` is not a string, integer, or ipyleaflet layer.
            ValueError: If no matching layer exists and ``none_ok`` is ``False``.
        """
        layers = list(self.layers)
        if isinstance(key, int):
            layer = layers[key] if -len(layers) <= key < len(layers) else None
        elif isinstance(key, str):
            layer = self._layer_keys.get(key, None)
            layer = layer or next((item for item in layers if item.name == key), None)
        elif isinstance(key, ipl.Layer):
            layer = key if key in layers else None
        else:
            raise TypeError("key must be a layer, string, or integer")

        if layer is None and not none_ok:
            raise ValueError(f"No layer corresponds to {key!r}")

        return layer

    def remove_layer(
        self,
        key: str | int | ipl.Layer,
        none_ok: bool = False,
    ) -> None:
        """
        Remove a layer currently attached to the map.

        The layer is resolved using :meth:`find_layer`, so it can be specified
        by its registered key, its ``name``, its position in the map's layer
        sequence, or by passing the layer object itself. Basemaps and other map
        layers are eligible for removal. If the removed layer is registered in
        the internal key lookup, that registration is deleted as well.

        Args:
            key: Registered layer key, layer name, zero-based layer index, or the layer object to remove.
            none_ok: If ``True``, do nothing when no matching layer exists. If ``False``, a missing layer raises ``ValueError``.

        Raises:
            ValueError: If no matching layer exists and ``none_ok`` is ``False``.
        """
        # remove the identified layer from the map
        layer = self.find_layer(key, none_ok=none_ok)
        if layer is None:
            return
        if layer not in self.layers:
            for layer_key, value in list(self._layer_keys.items()):
                if value is layer:
                    del self._layer_keys[layer_key]
            return
        self.remove(layer)

        # clean the internal dict from the removed layer's key entries if existing
        for layer_key, value in list(self._layer_keys.items()):
            if value is layer:
                del self._layer_keys[layer_key]

    def remove_all(self, base: bool = False) -> None:
        """
        Remove multiple layers from the map.

        By default, this removes every non-basemap layer and leaves basemaps in
        place. Set ``base`` to ``True`` to remove basemaps as well, leaving no
        map layers. Each layer is removed through :meth:`remove_layer`, which
        also clears any corresponding entry from the internal layer-key lookup.
        Map controls are not affected.

        Args:
            base: Whether to remove basemap layers in addition to overlays.
        """
        for layer in list(self.layers):
            if base or not layer.base:
                self.remove_layer(layer, none_ok=True)

    def fit_bounds(self, bounds: list[list[float]]) -> Map:
        """
        Fit the map viewport to a rectangular geographic extent.

        The extent is provided as two latitude-longitude corners in the form
        ``[[south, west], [north, east]]``. This method computes the center and
        an appropriate zoom level locally, using the map's configured minimum
        and maximum zoom limits. It updates ``center`` and ``zoom`` directly
        rather than relying on Leaflet's asynchronous ``fit_bounds`` callback.

        Args:
            bounds: Southwest and northeast corners, each expressed as ``[lat, long]``.

        Returns:
            This map instance, allowing the call to be chained.
        """
        # Set the map center to the midpoint of the southwest and northeast corners.
        (south, west), (north, east) = bounds
        self.center = ((south + north) / 2, (west + east) / 2)

        # Project the geographic corners to Web Mercator so their spans are in meters.
        transformer = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
        min_x, min_y = transformer.transform(west, south)
        max_x, max_y = transformer.transform(east, north)
        span_x = abs(max_x - min_x)
        span_y = abs(max_y - min_y)

        # Read the map's zoom limits, using Leaflet-compatible fallbacks if unset.
        min_zoom = int(self.min_zoom or 0)
        max_zoom = int(self.max_zoom or 24)

        # A point extent has no span to fit, so use the highest allowed zoom.
        if span_x == 0 and span_y == 0:
            self.zoom = max_zoom
        else:
            # Find the required ground resolution, then convert it to a tile zoom level.
            resolution = max(span_x / 1024, span_y / 576)
            zoom = math.floor(math.log2(_EARTH_CIRCUMFERENCE / (_TILE_SIZE * resolution)))
            # Keep the computed zoom within the map's configured limits.
            self.zoom = min(max(zoom, min_zoom), max_zoom)

        return self

    def zoom_bounds(self, bounds: list[float], zoom_out: int = 0) -> Map:
        """
        Center the map on a geographic extent and set a suitable zoom level.

        The extent uses the ordering ``(west, south, east, north)``. Its
        latitude-longitude corners are passed to :meth:`fit_bounds` to compute
        the center and initial zoom. ``zoom_out`` then reduces that zoom by the
        requested number of levels, without allowing the result to go below the
        map's configured ``min_zoom``.

        Args:
            bounds: Geographic extent as ``(west, south, east, north)`` in longitude and latitude coordinates.
            zoom_out: Number of zoom levels to step out from the computed fit.

        Returns:
            This map instance, allowing the call to be chained.
        """
        west, south, east, north = bounds
        self.fit_bounds([[south, west], [north, east]])
        self.zoom = max(self.min_zoom, self.zoom - zoom_out)
        return self

    def zoom_ee_object(self, item: ee.ComputedObject, zoom_out: int = 0) -> Map:
        """
        Center the map on an Earth Engine geometry or bounded object.

        Args:
            item: An Earth Engine geometry or object with a geometry.
            zoom_out: Number of zoom levels to step out from the computed fit.

        Returns:
            This map instance, allowing the call to be chained.
        """
        geometry = item if isinstance(item, ee.Geometry) else item.geometry()
        coordinates = geometry.bounds().coordinates().getInfo()[0]
        longitudes = [point[0] for point in coordinates]
        latitudes = [point[1] for point in coordinates]
        return self.zoom_bounds(
            [min(longitudes), min(latitudes), max(longitudes), max(latitudes)], zoom_out
        )

    def set_center(self, lon: float, lat: float, zoom: int | None = None) -> None:
        """
        Set the map's geographic center and optionally update its zoom level.

        The method accepts longitude before latitude, then assigns the map
        center in ipyleaflet's ``(latitude, longitude)`` order. If ``zoom`` is
        omitted, the current zoom level is preserved.

        Args:
            lon: Longitude of the new center, in degrees.
            lat: Latitude of the new center, in degrees.
            zoom: Optional zoom level to apply with the new center.
        """
        self.center = (lat, lon)
        if zoom is not None:
            self.zoom = zoom

    def get_scale(self) -> float:
        """
        Return the approximate ground resolution at the current map view.

        The value is calculated using the current center latitude and zoom
        level, assuming the Web Mercator projection used by standard
        ipyleaflet tile maps. It represents the approximate ground distance, in
        meters, covered by one pixel at the map center; it is not a physical
        scale denominator and varies with latitude and zoom.

        Returns:
            Approximate meters per pixel at the current map center and zoom.
        """
        latitude = math.radians(self.center[0])
        return 156543.04 * math.cos(latitude) / (2**self.zoom)

    def to_sidecar(self) -> None:
        """
        Display this map in a Jupyter sidecar panel.

        Delegates to the sidecar display behavior provided by ``HasSideCar``.
        This is useful when keeping the map visible in a separate panel while
        interacting with notebook cells. The map widget itself is not copied;
        the existing widget is displayed in the sidecar.
        """
        super().to_sidecar()

    setCenter = set_center
    """Alias for set_center. using the CamelCase convention to mark server interaction."""

    centerObject = zoom_ee_object
    """Alias for zoom_ee_object. using the CamelCase convention to mark server interaction."""

    addLayer = add_ee_layer
    """Alias for add_ee_layer. using the CamelCase convention to mark server interaction."""

    getScale = get_scale
    """Alias for get_scale. using the CamelCase convention to mark server interaction."""
