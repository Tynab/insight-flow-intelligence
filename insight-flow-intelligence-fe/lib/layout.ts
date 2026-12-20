import type { ApiWidget, Widget } from "./types";


/**
 * Places KPI cards in a row across the top (up to four per row) and the other
 * visuals two per row below them. A lone last visual takes the full width.
 */
export function arrangeWidgets(widgets: ApiWidget[]): Widget[] {
  const kpis = widgets.filter((widget) => widget.chart_type === "kpi");
  const visuals = widgets.filter((widget) => widget.chart_type !== "kpi");
  const kpiWidth = kpis.length <= 2 ? 6 : kpis.length === 3 ? 4 : 3;
  const kpiRows = Math.ceil(kpis.length / 4);
  const visualStartY = kpiRows * 3;

  const arrangedKpis = kpis.map((widget, index) => ({
    ...widget,
    layout: {
      x: kpis.length <= 4 ? index * kpiWidth : (index % 4) * 3,
      y: Math.floor(index / 4) * 3,
      w: kpis.length <= 4 ? kpiWidth : 3,
      h: 3,
    },
  }));
  const arrangedVisuals = visuals.map((widget, index) => {
    const isLastOdd = visuals.length % 2 === 1 && index === visuals.length - 1;
    return {
      ...widget,
      layout: {
        x: isLastOdd ? 0 : (index % 2) * 6,
        y: visualStartY + Math.floor(index / 2) * 6,
        w: isLastOdd ? 12 : 6,
        h: 6,
      },
    };
  });
  return [...arrangedKpis, ...arrangedVisuals];
}
