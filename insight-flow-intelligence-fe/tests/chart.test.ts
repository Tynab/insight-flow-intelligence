import { describe, expect, it } from "vitest";

import { buildOption, formatValue, pivotSeries, toNumber } from "../lib/chart";
import type { Widget } from "../lib/types";


function widget(overrides: Partial<Widget>): Widget {
  return {
    id: "w1",
    title: "Widget",
    description: "",
    chart_type: "bar",
    x_field: "genre",
    y_fields: ["shows"],
    series_field: null,
    value_field: null,
    number_format: "number",
    data: [],
    layout: { x: 0, y: 0, w: 6, h: 6 },
    ...overrides,
  };
}


describe("formatValue", () => {
  it("formats each number style", () => {
    expect(formatValue(1500, "compact")).toBe("1.5K");
    expect(formatValue(1234.567, "integer")).toBe("1,235");
    expect(formatValue(7.256, "decimal")).toBe("7.26");
    expect(formatValue(12.34, "percent")).toBe("12.3%");
    expect(formatValue("42", "number")).toBe("42");
  });

  it("shows a dash for missing values instead of zero", () => {
    expect(formatValue(null, "number")).toBe("—");
    expect(formatValue(undefined, "compact")).toBe("—");
    expect(formatValue("", "decimal")).toBe("—");
  });

  it("keeps non-numeric text as is", () => {
    expect(formatValue("Drama", "number")).toBe("Drama");
  });
});


describe("toNumber", () => {
  it("keeps missing values as null", () => {
    expect(toNumber(null)).toBeNull();
    expect(toNumber("abc")).toBeNull();
    expect(toNumber("3.5")).toBe(3.5);
    expect(toNumber(0)).toBe(0);
  });
});


describe("pivotSeries", () => {
  it("builds one series per value of the series field", () => {
    const result = pivotSeries(
      [
        { year: 2020, country: "US", shows: 3 },
        { year: 2020, country: "KR", shows: 1 },
        { year: 2021, country: "US", shows: 4 },
      ],
      "year",
      "country",
      "shows",
    );
    expect(result.categories).toEqual(["2020", "2021"]);
    expect(result.series).toEqual([
      { name: "US", values: [3, 4] },
      { name: "KR", values: [1, null] },
    ]);
  });
});


describe("buildOption", () => {
  it("draws one bar series per y field", () => {
    const option = buildOption(widget({ data: [{ genre: "Drama", shows: 5 }, { genre: "Comedy", shows: 2 }] }));
    expect(option.xAxis).toMatchObject({ type: "category", data: ["Drama", "Comedy"] });
    expect(option.series).toHaveLength(1);
    expect((option.series as Array<{ type: string; data: unknown[] }>)[0]).toMatchObject({ type: "bar", data: [5, 2] });
  });

  it("splits long-format rows by series_field", () => {
    const option = buildOption(
      widget({
        chart_type: "line",
        x_field: "year",
        series_field: "country",
        data: [
          { year: 2020, country: "US", shows: 3 },
          { year: 2020, country: "KR", shows: 1 },
          { year: 2021, country: "US", shows: 4 },
        ],
      }),
    );
    const series = option.series as Array<{ name: string; data: unknown[] }>;
    expect(series.map((item) => item.name)).toEqual(["US", "KR"]);
    expect(series[1].data).toEqual([1, null]);
    expect(option.legend).toBeDefined();
  });

  it("builds pie slices from the first y field", () => {
    const option = buildOption(widget({ chart_type: "pie", x_field: "country", data: [{ country: "VN", shows: 4 }] }));
    const series = option.series as Array<{ type: string; data: unknown[] }>;
    expect(series[0]).toMatchObject({ type: "pie", data: [{ name: "VN", value: 4 }] });
  });

  it("builds scatter points", () => {
    const option = buildOption(
      widget({ chart_type: "scatter", x_field: "votes", y_fields: ["rating"], data: [{ votes: 10, rating: 7.5 }] }),
    );
    const series = option.series as Array<{ data: unknown[] }>;
    expect(series[0].data).toEqual([[10, 7.5]]);
  });
});
