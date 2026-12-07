Usage
=====

.. toctree::
	:hidden:

	usage/map
	usage/plot/index

Interactive maps
----------------

Create an ipyleaflet map directly in a notebook with ``ipygee.Map``. Earth Engine
must be initialized in the notebook before adding Earth Engine layers:


The :doc:`interactive map notebook <usage/map>` covers image and FeatureCollection
visualization modes, stored presets, and viewport controls.

Plotting
--------

**ipygee** extends the Earth Engine Python API with interactive widgets and Bokeh charts.

The plotting API uses `Bokeh <https://bokeh.org/>`_ by default for charts from Earth Engine images,
ImageCollections, and FeatureCollections. The
:doc:`plotting guide <usage/plot/index>` links to examples for each supported
Earth Engine object type.
