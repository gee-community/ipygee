"""Helpers for reading visualization hints stored on Earth Engine images."""

from __future__ import annotations

import math
import re
from itertools import pairwise
from typing import Any

import ee

VIZ_PREFIX = "visualization_"
_VIZ_PROPERTY = re.compile(r"^visualization_(\d+)_(.+)$")
_ARRAY_FIELDS = {"bands", "palette", "labels"}
_NUMBER_FIELDS = {"min", "max", "gamma", "values", "breaks"}
_BOOL_FIELDS = {"inverted"}
_SCALAR_NUMBER_FIELDS = {"width"}


def get_viz_params(image: ee.ComputedObject) -> dict[str, dict[str, Any]]:
    """Parse indexed Earth Engine visualization presets from object properties.

    The extension stores preset fields as comma-separated strings under keys
    such as ``visualization_0_type`` and ``visualization_0_bands``. Presets
    without a ``type`` field are ignored, and remaining presets are returned in
    ascending numeric index order.

    Args:
        image: Earth Engine image or collection whose properties contain presets.

    Returns:
        Presets keyed by their numeric index as a string. Multi-value fields are
        parsed into lists, numeric fields into floats, and ``inverted`` into
        booleans. Returns an empty dictionary when no presets are present.
    """
    properties = image.toDictionary(image.propertyNames()).getInfo()
    parsed = _parse_viz_properties(properties)
    if parsed or not isinstance(image, ee.Image):
        return parsed

    image_id = properties.get("system:id")
    if not isinstance(image_id, str) or "/" not in image_id:
        return {}
    try:
        parent_id = image_id.rsplit("/", 1)[0]
        parent_properties = ee.ImageCollection(parent_id).toDictionary().getInfo()
    except Exception:
        return {}
    return _parse_viz_properties(parent_properties)


def _parse_viz_properties(properties: dict[str, Any]) -> dict[str, dict[str, Any]]:
    grouped: dict[int, dict[str, str]] = {}
    for property_name, value in properties.items():
        match = _VIZ_PROPERTY.fullmatch(property_name)
        if match is None:
            continue
        index, field = match.groups()
        grouped.setdefault(int(index), {})[field] = str(value)

    parsed: dict[str, dict[str, Any]] = {}
    for index, fields in sorted(grouped.items()):
        if not fields.get("type"):
            continue
        params: dict[str, Any] = {"index": index, "type": fields["type"]}
        params["name"] = fields.get("name", f"Visualization {index}")
        for field, value in fields.items():
            if field in {"type", "name"}:
                continue
            if field in _ARRAY_FIELDS:
                params[field] = [item.strip() for item in value.split(",")]
            elif field in _NUMBER_FIELDS:
                params[field] = [float(item.strip()) for item in value.split(",")]
            elif field in _BOOL_FIELDS:
                params[field] = [item.strip().lower() == "true" for item in value.split(",")]
            elif field in _SCALAR_NUMBER_FIELDS:
                params[field] = float(value)
            else:
                params[field] = value
        parsed[str(index)] = params
    return parsed


def select_viz_params(
    image: ee.ComputedObject,
    vis_params: dict[str, Any] | None = None,
    viz_name: str | int | None = None,
) -> dict[str, Any]:
    """Select direct parameters or a stored preset by name or index.

    Explicit parameters take precedence unless the ``default`` selector is
    provided. A selector chooses a matching name or index, then falls back to
    the first stored preset, matching the VS Code Earth Engine extension.

    Args:
        image: Earth Engine image or collection that may contain presets.
        vis_params: Direct Earth Engine visualization parameters, or a
            ``{"default": selector}`` preset request.
        viz_name: Backwards-compatible preset selector, used when ``default``
            is not present in ``vis_params``.

    Returns:
        A copy of the direct parameters or the selected preset without its
        internal ``name`` and ``index`` metadata.

    Raises:
        ValueError: If a preset is requested but no presets are stored.
    """
    result = dict(vis_params or {})
    selector = result.pop("default", viz_name)
    if result and selector is None:
        return result

    presets = get_viz_params(image)
    if not presets:
        if selector is not None:
            raise ValueError("No visualization presets are stored on this Earth Engine object")
        return result

    candidates = list(presets.values())
    selected = None
    if isinstance(selector, int):
        selected = next((preset for preset in candidates if preset["index"] == selector), None)
        if selected is None and -len(candidates) <= selector < len(candidates):
            selected = candidates[selector]
    elif isinstance(selector, str):
        selected = next((preset for preset in candidates if preset["name"] == selector), None)
    selected = selected or candidates[0]
    return {key: value for key, value in selected.items() if key not in {"name", "index"}}


def resolve_layer_visualization(
    source: ee.ComputedObject,
    image: ee.Image | None,
    vis_params: dict[str, Any] | None = None,
    viz_name: str | int | None = None,
) -> tuple[ee.Image, dict[str, Any]]:
    """Resolve extension-compatible visualization parameters for an EE map layer."""
    params, is_preset = _resolve_parameters(source, image, vis_params, viz_name)
    if isinstance(source, ee.FeatureCollection):
        return _style_feature_collection(source, params, is_preset), {}
    if image is None:
        raise TypeError("An image is required to resolve image visualization parameters")
    return _style_image(image, params, is_preset)


def _resolve_parameters(
    source: ee.ComputedObject,
    image: ee.Image | None,
    vis_params: dict[str, Any] | None,
    viz_name: str | int | None,
) -> tuple[dict[str, Any], bool]:
    params = dict(vis_params or {})
    default = params.pop("default", None)
    direct = {key: value for key, value in params.items() if key != "type" and value is not None}
    selector = default if default is not None else viz_name
    if default is not None and (direct or params.get("type") not in (None, "auto")):
        raise ValueError("A preset selector cannot be combined with direct visualization parameters")
    if viz_name is not None and (direct or params.get("type") not in (None, "auto")):
        raise ValueError("A preset selector cannot be combined with direct visualization parameters")
    if default is not None and viz_name is not None:
        raise ValueError("Specify the preset selector using either 'default' or 'viz_name', not both")

    render_type = params.get("type")
    use_preset = selector is not None or (not direct and render_type in (None, "auto"))
    if not use_preset:
        return params, False

    presets: dict[str, dict[str, Any]] = {}
    candidates = [source]
    if image is not None and image is not source:
        candidates.append(image)
    for candidate in candidates:
        try:
            presets = get_viz_params(candidate)
        except Exception:
            if selector is not None:
                raise
            continue
        if presets:
            break

    available = list(presets.values())
    if not available:
        if selector is not None:
            raise ValueError("No visualization presets are stored on this Earth Engine object")
        return {}, False

    chosen = _choose_preset(available, selector if selector is not None else 0)
    return {key: value for key, value in chosen.items() if key not in {"name", "index"}}, True


def _choose_preset(presets: list[dict[str, Any]], selector: str | int) -> dict[str, Any]:
    if isinstance(selector, int):
        selected = next((preset for preset in presets if preset["index"] == selector), None)
        if selected is None and -len(presets) <= selector < len(presets):
            selected = presets[selector]
    else:
        selected = next((preset for preset in presets if preset["name"] == selector), None)
    return selected or presets[0]


def _style_image(
    image: ee.Image,
    params: dict[str, Any],
    is_preset: bool,
) -> tuple[ee.Image, dict[str, Any]]:
    direct = dict(params)
    render_type = direct.pop("type", None)
    if render_type in (None, "auto"):
        if "values" in direct and "breaks" in direct:
            raise ValueError("Use either categorical values or interval breaks, not both")
        if "values" in direct:
            render_type = "categorical"
        elif "breaks" in direct:
            render_type = "intervals"
        elif "palette" in direct:
            render_type = "continuous"
        else:
            render_type = "rgb"

    if render_type not in {"rgb", "hsv", "continuous", "categorical", "intervals"}:
        raise ValueError(f"Unsupported image visualization type: {render_type!r}")
    if ("values" in direct and render_type != "categorical") or (
        "breaks" in direct and render_type != "intervals"
    ):
        raise ValueError("Visualization type conflicts with categorical values or interval breaks")
    if "palette" in direct and render_type in {"rgb", "hsv"}:
        raise ValueError("Palette parameters are not valid for RGB or HSV image visualization")

    if is_preset:
        resolved = _preset_image_params(image, direct, render_type)
        if isinstance(resolved, tuple):
            return resolved
        direct = resolved
    elif render_type == "hsv":
        return _hsv_image(image, direct), {"min": 0, "max": 1}
    elif render_type == "categorical":
        return _categorical_image(image, direct), _categorical_map_params(direct)
    elif render_type == "intervals":
        return _interval_image(image, direct), {}

    if not direct.get("bands") and render_type == "rgb":
        first_band = image.bandNames().get(0).getInfo()
        direct["bands"] = [first_band]
    return image, direct


def _preset_image_params(
    image: ee.Image,
    preset: dict[str, Any],
    render_type: str,
) -> tuple[ee.Image, dict[str, Any]] | dict[str, Any]:
    if render_type == "rgb":
        result: dict[str, Any] = {"bands": preset.get("bands", [])}
        minimum, maximum = _apply_inverted(
            preset.get("min", []), preset.get("max", []), preset.get("inverted", [])
        )
        if minimum:
            result["min"] = minimum[0] if len(minimum) == 1 else minimum
        if maximum:
            result["max"] = maximum[0] if len(maximum) == 1 else maximum
        if preset.get("gamma"):
            gamma = preset["gamma"]
            result["gamma"] = gamma[0] if len(gamma) == 1 else gamma
        return result
    if render_type == "continuous":
        result = {"bands": preset.get("bands", [])}
        if preset.get("min"):
            result["min"] = preset["min"][0]
        if preset.get("max"):
            result["max"] = preset["max"][0]
        if preset.get("palette"):
            result["palette"] = preset["palette"]
        return result
    if render_type == "hsv":
        return _hsv_image(image, preset), {"min": 0, "max": 1}
    if render_type == "categorical":
        return _categorical_image(image, preset), _categorical_map_params(preset)
    if render_type == "intervals":
        return _interval_image(image, preset), {}
    raise ValueError(f"Unsupported image preset type: {render_type!r}")


def _apply_inverted(
    minimum: list[float], maximum: list[float], inverted: list[bool]
) -> tuple[list[float], list[float]]:
    final_min = list(minimum)
    final_max = list(maximum)
    for index, is_inverted in enumerate(inverted):
        if is_inverted and index < len(final_min) and index < len(final_max):
            final_min[index], final_max[index] = final_max[index], final_min[index]
    return final_min, final_max


def _hsv_image(image: ee.Image, params: dict[str, Any]) -> ee.Image:
    bands = params.get("bands")
    if not isinstance(bands, list) or len(bands) != 3 or any(not band for band in bands):
        raise ValueError("HSV visualization requires three bands")
    minimum = _range_values(params.get("min"), 0)
    maximum = _range_values(params.get("max"), 1)
    inverted = params.get("inverted", [])
    minimum, maximum = _apply_inverted(minimum, maximum, inverted)
    if len(minimum) > 3 or len(maximum) > 3:
        raise ValueError("HSV min and max values must have at most three entries")

    channels = []
    for index, band in enumerate(bands):
        low = minimum[index] if index < len(minimum) else minimum[0]
        high = maximum[index] if index < len(maximum) else maximum[0]
        denominator = high - low or 1
        channels.append(image.select([band]).subtract(low).divide(denominator).clamp(0, 1))
    return ee.Image.cat(channels).hsvToRgb()


def _range_values(value: Any, default: float) -> list[float]:
    values = value if isinstance(value, (list, tuple)) else [value]
    if not values or any(not isinstance(item, (int, float)) for item in values):
        return [default]
    return [float(item) for item in values]


def _categorical_image(image: ee.Image, params: dict[str, Any]) -> ee.Image:
    bands = params.get("bands")
    values = params.get("values")
    palette = params.get("palette")
    if (
        not isinstance(bands, list)
        or len(bands) != 1
        or not isinstance(values, list)
        or not values
        or any(not isinstance(value, (int, float)) for value in values)
        or any(not math.isfinite(value) for value in values)
        or not isinstance(palette, list)
        or len(palette) != len(values)
        or any(not isinstance(color, str) or not color.strip() for color in palette)
    ):
        raise ValueError(
            "Categorical image visualization requires one band and unique values with one color each"
        )
    if len(set(values)) != len(values):
        raise ValueError(
            "Categorical image visualization requires one band and unique values with one color each"
        )
    return image.select(bands).remap(values, list(range(len(values)))).byte()


def _categorical_map_params(params: dict[str, Any]) -> dict[str, Any]:
    return {"min": 0, "max": max(len(params["values"]) - 1, 0), "palette": params["palette"]}


def _interval_image(image: ee.Image, params: dict[str, Any]) -> ee.Image:
    bands = params.get("bands")
    breaks = params.get("breaks")
    palette = params.get("palette")
    if (
        not isinstance(bands, list)
        or len(bands) != 1
        or not isinstance(breaks, list)
        or not isinstance(palette, list)
        or not palette
        or len(breaks) != len(palette) + 1
        or any(not isinstance(value, (int, float)) for value in breaks)
        or any(right <= left for left, right in pairwise(breaks))
        or any(re.fullmatch(r"#?[0-9a-fA-F]{6}", str(color)) is None for color in palette)
    ):
        raise ValueError("Intervals require one band, increasing breaks, and one hex color per interval")
    entries = [f'<ColorMapEntry color="#000000" quantity="{breaks[0]}" opacity="0"/>']
    entries.extend(
        f'<ColorMapEntry color="#{color.lstrip("#")}" quantity="{breaks[index + 1]}"/>'
        for index, color in enumerate(palette)
    )
    sld = "\n".join(
        ["<RasterSymbolizer>", '  <ColorMap type="intervals">']
        + [f"    {entry}" for entry in entries]
        + ["  </ColorMap>", "</RasterSymbolizer>"]
    )
    return image.select(bands).sldStyle(sld)


def _style_feature_collection(
    collection: ee.FeatureCollection,
    params: dict[str, Any],
    is_preset: bool,
) -> ee.Image:
    render_type = params.get("type")
    if render_type in (None, "auto"):
        if "values" in params and "breaks" in params:
            raise ValueError("Use either categorical values or interval breaks, not both")
        if "breaks" in params:
            render_type = "intervals"
        elif "values" in params:
            render_type = "categorical"
        elif params.get("palette"):
            render_type = "continuous"
        else:
            render_type = "uniform"
    if render_type not in {"uniform", "continuous", "categorical", "intervals"}:
        raise ValueError(f"Unsupported FeatureCollection visualization type: {render_type!r}")

    if is_preset:
        if render_type == "uniform":
            params = {
                key: value for key, value in params.items() if key in {"color", "fillColor", "width"}
            }
        else:
            params = {
                **params,
                "min": (params.get("min") or [None])[0],
                "max": (params.get("max") or [None])[0],
            }

    property_name = params.get("property")
    if render_type == "uniform":
        if property_name or params.get("palette") or params.get("values") or params.get("breaks"):
            raise ValueError("Uniform vector visualization accepts only style parameters")
        style = {
            "color": params.get("color", "000000"),
            "fillColor": params.get("fillColor", "00000000"),
            "width": params.get("width", params.get("strokeWidth", 2)),
            "pointSize": params.get("pointSize", 3),
        }
        for field in ("pointShape", "lineType"):
            if params.get(field):
                style[field] = params[field]
        return collection.style(**style)

    if not isinstance(property_name, str) or not property_name:
        raise ValueError("Select one feature property for property-based visualization")
    palette = params.get("palette")
    if (
        not isinstance(palette, list)
        or not palette
        or any(re.fullmatch(r"#?[0-9a-fA-F]{6}", str(color)) is None for color in palette)
    ):
        raise ValueError("Property visualization requires a palette of six-digit hex colors")

    if render_type == "continuous":
        minimum, maximum = params.get("min"), params.get("max")
        if (
            not isinstance(minimum, (int, float))
            or not isinstance(maximum, (int, float))
            or minimum >= maximum
            or len(palette) < 2
        ):
            raise ValueError(
                "Continuous vector visualization requires increasing min/max and at least two colors"
            )
        colors = _interpolate_palette(palette)
    elif render_type == "categorical":
        values = params.get("values")
        if (
            not isinstance(values, list)
            or len(values) != len(palette)
            or any(not isinstance(value, (str, int, float)) for value in values)
        ):
            raise ValueError(
                "Categorical values must be distinct strings or numbers with one color each"
            )
        if len(set(values)) != len(values):
            raise ValueError(
                "Categorical values must be distinct strings or numbers with one color each"
            )
        colors = [color.lstrip("#") for color in palette]
    else:
        breaks = params.get("breaks")
        if (
            not isinstance(breaks, list)
            or len(breaks) != len(palette) + 1
            or any(not isinstance(value, (int, float)) for value in breaks)
            or any(right <= left for left, right in pairwise(breaks))
        ):
            raise ValueError("Intervals require increasing breaks and one color per interval")
        colors = [color.lstrip("#") for color in palette]

    return _style_property_collection(collection, params, render_type, property_name, colors)


def _interpolate_palette(palette: list[str], count: int = 256) -> list[str]:
    stops = [
        tuple(int(color.lstrip("#")[offset : offset + 2], 16) for offset in (0, 2, 4))
        for color in palette
    ]
    colors = []
    for index in range(count):
        position = index / (count - 1) * (len(stops) - 1)
        start = min(int(position), len(stops) - 2)
        fraction = position - start
        channels = [
            round(first + (second - first) * fraction)
            for first, second in zip(stops[start], stops[start + 1])
        ]
        colors.append("".join(f"{channel:02x}" for channel in channels))
    return colors


def _style_property_collection(
    collection: ee.FeatureCollection,
    params: dict[str, Any],
    render_type: str,
    property_name: str,
    colors: list[str],
) -> ee.Image:
    color_list = ee.List(colors)
    values = params.get("values", [])
    value_list = ee.List(values) if render_type == "categorical" else None
    breaks = params.get("breaks", [])
    base_color = str(params.get("color", "000000")).lstrip("#")
    if render_type == "categorical":
        collection = collection.filter(ee.Filter.inList(property_name, value_list))

    def style_feature(feature: ee.Feature) -> ee.Feature:
        value = feature.get(property_name)
        is_null = ee.Algorithms.IsEqual(value, None)
        number = ee.Number(ee.Algorithms.If(is_null, 0, value))
        if render_type == "continuous":
            index = (
                number.subtract(params["min"])
                .divide(ee.Number(params["max"]).subtract(params["min"]))
                .multiply(255)
                .round()
                .max(0)
                .min(255)
            )
        elif render_type == "categorical":
            index = value_list.indexOf(value)  # type: ignore[union-attr]
        else:
            index = ee.Number(-1)
            for offset, (lower, upper) in enumerate(pairwise(breaks)):
                in_interval = number.gte(lower).And(number.lt(upper))
                index = ee.Number(ee.Algorithms.If(in_interval, offset, index))

        selected_color = ee.String(color_list.get(ee.Number(index).max(0)))
        is_valid = ee.Number(index).gte(0)
        color = ee.String(
            ee.Algorithms.If(is_null, base_color, ee.Algorithms.If(is_valid, selected_color, base_color))
        )
        return feature.set(
            "_ipygee_style",
            {
                "color": color,
                "fillColor": color.cat("AA"),
                "width": params.get("width", params.get("strokeWidth", 2)),
                "pointSize": params.get("pointSize", 3),
            },
        )

    return collection.map(style_feature).style(styleProperty="_ipygee_style")
