Usage
=====

**ipygee** usage documentation.

Interactive maps
----------------

Create an ipyleaflet map directly in a notebook with ``ipygee.Map``. Earth Engine
must be initialized in the notebook before adding Earth Engine layers:

.. code-block:: python

	import ee
	from ipygee import Map

	ee.Initialize(project="your-earth-engine-project")
	m = Map(basemaps=["SATELLITE"], draw_control=True)
	m.add_ee_layer(
		ee.Image("USGS/SRTMGL1_003"),
		{"min": 0, "max": 4000, "palette": ["006633", "ffffcc", "cc3300"]},
		name="Elevation",
	)
	m

The map also accepts local raster paths with ``m.add_raster("path/to/image.tif")``.
Install the optional raster dependencies with ``pip install ipygee[map-raster]``.
