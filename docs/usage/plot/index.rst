Plotting
========

``ipygee`` provides interactive Bokeh charts for data derived from Earth Engine FeatureCollections, Images, and ImageCollections. Importing ``ipygee`` registers the ``.bokeh`` accessors on the corresponding Earth Engine objects.

.. toctree::
   :hidden:
   :maxdepth: 1

   plot-featurecollection
   plot-image
   plot-imagecollection
   map-featurecollection
   map-image

.. grid:: 1 2 3 3

   .. grid-item::

      .. card:: :icon:`fa-solid fa-chart-simple` FeatureCollection
         :link: plot-featurecollection.html

         Plot feature properties as bars, lines, scatter plots, areas, and histograms.

   .. grid-item::

      .. card:: :icon:`fa-solid fa-chart-simple` Image
         :link: plot-image.html

         Reduce image bands over regions and display the resulting values interactively.

   .. grid-item::

      .. card:: :icon:`fa-solid fa-chart-simple` ImageCollection
         :link: plot-imagecollection.html

         Explore time series by date, day of year, or season.

   .. grid-item::

      .. card:: :icon:`fa-solid fa-map` FeatureCollection map
         :link: map-featurecollection.html

         Display feature geometries or color them by a property on an interactive map.

   .. grid-item::

      .. card:: :icon:`fa-solid fa-image` Image map
         :link: map-image.html

         Display a pseudo-color or RGB image and optionally overlay feature boundaries.

Getting started
---------------

Create a Bokeh figure when you want to control its size, tools, or styling. Every plotting method accepts it through the ``figure`` argument and returns the populated figure or layout.

.. code-block:: python

   import ee
   import ipygee
   from bokeh.io import output_notebook
   from bokeh.plotting import figure, show

   output_notebook()

   ecoregions = ee.FeatureCollection("projects/google/charts_feature_example")
   chart = figure(width=800, height=400, title="Climate properties by ecoregion")
   ecoregions.bokeh.plot_by_features(
      type="bar",
      featureId="label",
      properties=["value", "warm"],
      figure=chart,
   )
   show(chart)
