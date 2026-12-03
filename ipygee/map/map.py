"""Interactive ipyleaflet map with Earth Engine and local-raster support."""

from __future__ import annotations

import asyncio
import html
import importlib
import math
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import ee
import ipyleaflet as ipl
import ipywidgets as widgets

from ..sidecar import HasSideCar
from .basemaps import make_basemap
from .bounds import compute_center, compute_zoom_for_bounds
from .layer import EELayer
from .visualization import select_viz_params


class Map(ipl.Map, HasSideCar):
    """Interactive notebook map for Earth Engine and local geospatial data.

    The map does not initialize Earth Engine or authenticate implicitly. Call
    ``ee.Initialize(...)`` in the notebook before adding Earth Engine layers.
    """

    sidecar_title = "Map"

    def __init__(
        self,
        basemaps: Sequence[str] | None = None,
        gee: bool = True,
        fullscreen: bool = False,
        draw_control: bool = False,
        **kwargs: Any,
    ) -> None:
        """Create a map and install its standard navigation controls."""
        kwargs.setdefault("center", (0, 0))
        kwargs.setdefault("zoom", 3)
        kwargs.setdefault("min_zoom", 3)
        kwargs.setdefault("max_zoom", 24)
        kwargs.setdefault("scroll_wheel_zoom", True)
        supplied_layers = list(kwargs.pop("layers", ()))
        super().__init__(**kwargs)
        self.gee = gee
        self._closed = False
        self._layer_keys: dict[str, ipl.Layer] = {}

        for layer in list(self.layers):
            self.remove(layer)

        for basemap in basemaps or ("OpenStreetMap",):
            self.add_basemap(basemap)
        for layer in supplied_layers:
            self.add(layer)
        for layer in self.layers[1:]:
            layer.visible = False
        if self.layers:
            self.layers[0].visible = True

        self.add(ipl.LayersControl(position="topright"))
        self.add(ipl.ScaleControl(position="bottomleft", imperial=False))
        if fullscreen:
            self.add(ipl.FullScreenControl(position="topright"))
        self.dc = ipl.DrawControl()
        if draw_control:
            self.add(self.dc)

    def add_basemap(self, basemap: str) -> ipl.TileLayer:
        """Add a built-in basemap layer and return it."""
        layer = make_basemap(basemap)
        self.add(layer)
        return layer

    def add_layer(
        self,
        layer: ipl.Layer,
        *,
        key: str = "",
        hover: bool = False,
    ) -> ipl.Layer:
        """Add a layer, replacing any existing layer with the same key."""
        del hover  # Kept for API parity; styling is controlled by each layer.
        layer_key = key or getattr(layer, "name", "")
        if layer_key and layer_key in self._layer_keys:
            self.remove_layer(layer_key)
        if layer_key:
            self._layer_keys[layer_key] = layer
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
        **kwargs: Any,
    ) -> EELayer:
        """Render an Earth Engine image or vector object as map tiles."""
        if not self.gee:
            raise RuntimeError("Earth Engine map support is disabled for this Map")
        if not 0 <= opacity <= 1:
            raise ValueError("opacity must be between 0 and 1")
        if isinstance(ee_object, ee.ImageCollection):
            image = ee_object.mosaic()
        elif isinstance(ee_object, ee.Image):
            image = ee_object
        elif isinstance(ee_object, (ee.Geometry, ee.Feature, ee.FeatureCollection)):
            color = (vis_params or {}).get("color", "#3388ff")
            image = ee.Image().byte().paint(ee_object, 1, (vis_params or {}).get("width", 2))
            vis_params = {**(vis_params or {}), "palette": [color]}
            vis_params.pop("color", None)
        else:
            raise TypeError("ee_object must be an Earth Engine image, collection, or vector")

        params = select_viz_params(image, vis_params, viz_name)
        map_id = image.getMapId(params)
        tile_url = map_id["tile_fetcher"].url_format
        layer_name = name or f"Layer {len(self.layers)}"
        layer = EELayer(
            image,
            url=tile_url,
            name=layer_name,
            attribution="Google Earth Engine",
            opacity=opacity,
            visible=shown,
            max_zoom=24,
            **kwargs,
        )
        self.add_layer(layer, key=key)
        if autocenter:
            self.zoom_ee_object(ee_object)
        return layer

    def add_raster(
        self,
        image: str | Path,
        bands: int | Sequence[int] | None = None,
        layer_name: str = "",
        colormap: Any = "viridis",
        opacity: float = 1.0,
        fit_bounds: bool = True,
        key: str = "",
        vmin: float | None = None,
        vmax: float | None = None,
        nodata: float | None = None,
        **kwargs: Any,
    ) -> ipl.TileLayer:
        """Serve a local raster as tiles using the optional local-raster stack."""
        raster_path = Path(image)
        if not raster_path.is_file():
            raise FileNotFoundError(raster_path)
        if not 0 <= opacity <= 1:
            raise ValueError("opacity must be between 0 and 1")

        try:
            rasterio = importlib.import_module("rasterio")
            localtileserver = importlib.import_module("localtileserver")
        except ImportError as error:
            raise ImportError("Local raster maps require ipygee[map-raster]") from error

        with rasterio.open(raster_path) as dataset:
            bounds = dataset.bounds
            crs = dataset.crs
            count = dataset.count
        if crs is None:
            raise ValueError(f"Raster has no coordinate reference system: {raster_path}")
        if crs.to_epsg() != 4326:
            from pyproj import Transformer

            transformer = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
            west, south = transformer.transform(bounds.left, bounds.bottom)
            east, north = transformer.transform(bounds.right, bounds.top)
        else:
            west, south, east, north = bounds.left, bounds.bottom, bounds.right, bounds.top

        indexes = [bands] if isinstance(bands, int) else list(bands or ())
        if not indexes:
            indexes = [3, 2, 1] if count >= 3 else [1]
        client = localtileserver.TileClient(str(raster_path))
        layer = localtileserver.get_leaflet_tile_layer(
            client,
            name=layer_name or raster_path.name,
            indexes=indexes,
            colormap=colormap if len(indexes) == 1 else None,
            vmin=vmin,
            vmax=vmax,
            nodata=nodata,
            opacity=opacity,
            max_zoom=22,
            **kwargs,
        )
        layer.raster = str(raster_path)
        self.add_layer(layer, key=key)
        if fit_bounds:
            self.zoom_bounds((west, south, east, north))
        return layer

    async def add_raster_async(self, *args: Any, **kwargs: Any) -> ipl.TileLayer:
        """Add a local raster without blocking the notebook event loop."""
        return await asyncio.to_thread(self.add_raster, *args, **kwargs)

    def add_legend(
        self,
        legend_dict: dict[str, str],
        title: str = "Legend",
        position: str = "bottomright",
    ) -> ipl.WidgetControl:
        """Add a compact HTML legend control to the map."""
        rows = "".join(
            "<div style='display:flex;align-items:center;gap:6px'>"
            f"<span style='background:{html.escape(color)};width:12px;height:12px;display:inline-block'></span>"
            f"{html.escape(label)}</div>"
            for label, color in legend_dict.items()
        )
        content = widgets.HTML(
            value=(
                "<div style='background:white;padding:8px 10px;color:#222'>"
                f"<strong>{html.escape(title)}</strong>{rows}</div>"
            )
        )
        control = ipl.WidgetControl(widget=content, position=position)
        self.add(control)
        return control

    def add_colorbar(
        self,
        colors: Sequence[str],
        vmin: float = 0,
        vmax: float = 1,
        title: str = "",
        position: str = "bottomright",
    ) -> ipl.WidgetControl:
        """Add a simple continuous or categorical colorbar control."""
        if not colors:
            raise ValueError("colors must contain at least one color")
        stops = ", ".join(
            f"{html.escape(color)} {index / max(len(colors) - 1, 1) * 100:.1f}%"
            for index, color in enumerate(colors)
        )
        bar = (
            "<div style='height:12px;width:180px;background:linear-gradient(to right, "
            f"{stops})'></div><div style='display:flex;justify-content:space-between'>"
            f"<span>{vmin:g}</span><span>{vmax:g}</span></div>"
        )
        content = widgets.HTML(
            value=f"<div style='background:white;padding:8px;color:#222'>{html.escape(title)}{bar}</div>"
        )
        control = ipl.WidgetControl(widget=content, position=position)
        self.add(control)
        return control

    def find_layer(
        self,
        key: str | int | ipl.Layer,
        base: bool = False,
        none_ok: bool = False,
    ) -> ipl.Layer | None:
        """Find a layer by key, name, or index."""
        layers = list(self.layers) if base else [layer for layer in self.layers if not layer.base]
        if isinstance(key, int):
            layer = layers[key] if -len(layers) <= key < len(layers) else None
        elif isinstance(key, str):
            layer = self._layer_keys.get(key)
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
        base: bool = False,
        none_ok: bool = False,
    ) -> None:
        """Remove a layer by key, name, index, or layer object."""
        layer = self.find_layer(key, base=base, none_ok=none_ok)
        if layer is None:
            return
        self.remove(layer)
        for layer_key, value in list(self._layer_keys.items()):
            if value is layer:
                del self._layer_keys[layer_key]

    def remove_all(self, base: bool = False, keep_names: Sequence[str] = ()) -> None:
        """Remove all overlay layers, or basemaps too when ``base=True``."""
        for layer in list(self.layers):
            if (base or not layer.base) and layer.name not in keep_names:
                self.remove_layer(layer, base=True, none_ok=True)

    def fit_bounds(self, bounds: Sequence[Sequence[float]]) -> None:
        """Fit bounds synchronously, avoiding Leaflet's asynchronous callback."""
        self.center = compute_center(bounds)
        self.zoom = compute_zoom_for_bounds(
            bounds,
            min_zoom=int(self.min_zoom or 0),
            max_zoom=int(self.max_zoom or 24),
        )

    def zoom_bounds(self, bounds: Sequence[float], zoom_out: int = 0) -> Map:
        """Center the map on ``(west, south, east, north)`` bounds."""
        west, south, east, north = bounds
        self.fit_bounds(((south, west), (north, east)))
        self.zoom = max(self.min_zoom, self.zoom - zoom_out)
        return self

    def zoom_ee_object(self, item: ee.ComputedObject, zoom_out: int = 0) -> Map:
        """Center the map on an Earth Engine geometry or bounded object."""
        geometry = item if isinstance(item, ee.Geometry) else item.geometry()
        coordinates = geometry.bounds().coordinates().getInfo()[0]
        longitudes = [point[0] for point in coordinates]
        latitudes = [point[1] for point in coordinates]
        return self.zoom_bounds(
            (min(longitudes), min(latitudes), max(longitudes), max(latitudes)), zoom_out
        )

    def set_center(self, lon: float, lat: float, zoom: int | None = None) -> None:
        """Set the view center and optionally its zoom level."""
        self.center = (lat, lon)
        if zoom is not None:
            self.zoom = zoom

    def get_scale(self) -> float:
        """Return the approximate Web Mercator resolution in meters per pixel."""
        latitude = math.radians(self.center[0])
        return 156543.04 * math.cos(latitude) / (2**self.zoom)

    def show_dc(self) -> Map:
        """Attach the map's drawing control if it is hidden."""
        if self.dc not in self.controls:
            self.add(self.dc)
        return self

    def hide_dc(self) -> Map:
        """Remove the map's drawing control."""
        if self.dc in self.controls:
            self.remove(self.dc)
        return self

    setCenter = set_center
    centerObject = zoom_ee_object
    addLayer = add_ee_layer
    getScale = get_scale

    def to_sidecar(self) -> None:
        """Display the map in a Jupyter sidecar panel."""
        super().to_sidecar()
