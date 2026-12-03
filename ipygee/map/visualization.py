"""Helpers for reading visualization hints stored on Earth Engine images."""

from __future__ import annotations

from typing import Any

import ee

VIZ_PREFIX = "visualization_"


def get_viz_params(image: ee.Image) -> dict[str, dict[str, Any]]:
    """Read image properties named ``visualization_<index>_<field>``.

    The returned entries use the Earth Engine ``getMapId`` visualization keys.
    Images without matching properties return an empty dictionary.
    """
    properties = image.toDictionary().getInfo()
    grouped: dict[str, dict[str, Any]] = {}
    for property_name, value in properties.items():
        if not property_name.startswith(VIZ_PREFIX):
            continue
        _, index, field = property_name.split("_", 2)
        grouped.setdefault(index, {})[field] = value

    for params in grouped.values():
        for field in ("bands", "palette"):
            if isinstance(params.get(field), str):
                params[field] = params[field].split(",")
        for field in ("min", "max", "values"):
            if isinstance(params.get(field), str):
                params[field] = [float(item) for item in params[field].split(",")]
    return grouped


def select_viz_params(
    image: ee.Image,
    vis_params: dict[str, Any] | None = None,
    viz_name: str | None = None,
) -> dict[str, Any]:
    """Merge explicit parameters with a named image visualization preset."""
    result = dict(vis_params or {})
    if result:
        return result

    presets = get_viz_params(image)
    for params in presets.values():
        if params.get("name") == viz_name or (viz_name is None and not result):
            return {key: value for key, value in params.items() if key != "name"}
    if viz_name is not None:
        raise ValueError(f"Visualization preset {viz_name!r} is not present on the image")
    return {}
