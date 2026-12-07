Usage
=====

**ipygee** usage documentation.

Interactive maps
----------------

.. toctree::
	:hidden:

	usage/map
	usage/plot/index

Create an ipyleaflet map directly in a notebook with ``ipygee.Map``. Earth Engine
must be initialized in the notebook before adding Earth Engine layers:


The :doc:`interactive map notebook <usage/map>` covers image and FeatureCollection
visualization modes, stored presets, and viewport controls.

Plotting
--------

The plotting API uses `Bokeh <https://bokeh.org/>`_ by default for charts from Earth Engine images,
ImageCollections, and FeatureCollections. The
:doc:`plotting guide <usage/plot/index>` links to examples for each supported
Earth Engine object type.
