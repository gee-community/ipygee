(() => {
  let pending = false;

  const stretchFigures = () => {
    pending = false;

    for (const document of globalThis.Bokeh?.documents ?? []) {
      for (const root of document.roots()) {
        if (root.sizing_mode !== "stretch_width") {
          root.sizing_mode = "stretch_width";
        }
      }
    }
  };

  const scheduleStretch = () => {
    if (!pending) {
      pending = true;
      requestAnimationFrame(stretchFigures);
    }
  };

  new MutationObserver(scheduleStretch).observe(document.documentElement, {
    childList: true,
    subtree: true,
  });
  addEventListener("load", scheduleStretch);
})();
