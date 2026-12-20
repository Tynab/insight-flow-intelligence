import { describe, expect, it } from "vitest";

import { arrangeWidgets } from "../lib/layout";
import type { Widget } from "../lib/types";


function make(id: string, chart_type: Widget["chart_type"]): Widget {
  return {
    id,
    title: id,
    description: "",
    chart_type,
    y_fields: [],
    number_format: "number",
    data: [],
    layout: { x: 99, y: 99, w: 1, h: 1 },
  };
}


describe("arrangeWidgets", () => {
  it("puts KPIs on top and charts two per row below", () => {
    const arranged = arrangeWidgets([make("chart1", "bar"), make("k1", "kpi"), make("k2", "kpi"), make("chart2", "line")]);
    expect(arranged.map((widget) => widget.id)).toEqual(["k1", "k2", "chart1", "chart2"]);
    expect(arranged[0].layout).toEqual({ x: 0, y: 0, w: 6, h: 3 });
    expect(arranged[1].layout).toEqual({ x: 6, y: 0, w: 6, h: 3 });
    expect(arranged[2].layout).toEqual({ x: 0, y: 3, w: 6, h: 6 });
    expect(arranged[3].layout).toEqual({ x: 6, y: 3, w: 6, h: 6 });
  });

  it("gives a lone last chart the full width", () => {
    const arranged = arrangeWidgets([make("a", "bar"), make("b", "bar"), make("c", "table")]);
    expect(arranged[2].layout).toEqual({ x: 0, y: 6, w: 12, h: 6 });
  });

  it("wraps more than four KPIs onto a second row", () => {
    const arranged = arrangeWidgets(["1", "2", "3", "4", "5"].map((id) => make(id, "kpi")));
    expect(arranged[4].layout).toEqual({ x: 0, y: 3, w: 3, h: 3 });
  });
});
