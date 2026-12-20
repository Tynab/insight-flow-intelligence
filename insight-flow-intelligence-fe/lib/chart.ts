import type { EChartsOption, SeriesOption } from "echarts";

import type { Widget } from "./types";


/** Converts a cell to a number, keeping missing values as gaps instead of zeros. */
export function toNumber(value: unknown): number | null {
  if (value === null || value === undefined || value === "") return null;
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}


/**
 * Turns long-format rows (x, series, value) into one series per distinct
 * series value, aligned on the distinct x values in their original order.
 */
export function pivotSeries(
  rows: Record<string, unknown>[],
  xField: string,
  seriesField: string,
  valueField: string,
): { categories: string[]; series: Array<{ name: string; values: Array<number | null> }> } {
  const categories: string[] = [];
  const seriesNames: string[] = [];
  const cells = new Map<string, number | null>();
  for (const row of rows) {
    const category = String(row[xField] ?? "");
    const name = String(row[seriesField] ?? "");
    if (!categories.includes(category)) categories.push(category);
    if (!seriesNames.includes(name)) seriesNames.push(name);
    cells.set(`${name}\u0000${category}`, toNumber(row[valueField]));
  }
  return {
    categories,
    series: seriesNames.map((name) => ({
      name,
      values: categories.map((category) => cells.get(`${name}\u0000${category}`) ?? null),
    })),
  };
}


export const colors = ["#F2C94C", "#65D1C4", "#7BA2FF", "#C58AF9", "#FF8C7A", "#8FD17F"];


export function formatValue(value: unknown, format: Widget["number_format"]): string {
  const number = toNumber(value);
  if (number === null) return value === null || value === undefined || value === "" ? "—" : String(value);
  if (format === "compact") {
    return new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(number);
  }
  if (format === "integer") return new Intl.NumberFormat("en", { maximumFractionDigits: 0 }).format(number);
  if (format === "decimal") return new Intl.NumberFormat("en", { maximumFractionDigits: 2 }).format(number);
  if (format === "percent") return `${number.toFixed(1)}%`;
  return new Intl.NumberFormat("en", { maximumFractionDigits: 2 }).format(number);
}


export type ChartSpec = Pick<Widget, "data" | "chart_type" | "x_field" | "y_fields" | "series_field">;


export function buildOption(widget: ChartSpec): EChartsOption {
  const xField = widget.x_field ?? "";
  const yFields = widget.y_fields ?? [];
  const labels = widget.data.map((row) => String(row[xField] ?? ""));
  const common: EChartsOption = {
    animationDuration: 500,
    color: colors,
    backgroundColor: "transparent",
    textStyle: { color: "#A6ADB9", fontFamily: "Inter, system-ui, sans-serif" },
    tooltip: {
      trigger: widget.chart_type === "pie" ? "item" : "axis",
      backgroundColor: "#171A20",
      borderColor: "#343943",
      textStyle: { color: "#F4F6F8" },
    },
    grid: { left: 46, right: 20, top: 24, bottom: 46, containLabel: false },
  };

  if (widget.chart_type === "pie") {
    const valueField = yFields[0];
    return {
      ...common,
      legend: { bottom: 0, textStyle: { color: "#8F96A3", fontSize: 10 } },
      series: [
        {
          type: "pie",
          radius: ["42%", "70%"],
          center: ["50%", "44%"],
          itemStyle: { borderColor: "#171A20", borderWidth: 3, borderRadius: 5 },
          label: { show: false },
          emphasis: { label: { show: true, color: "#fff", fontWeight: "bold" } },
          data: widget.data.map((row) => ({ name: String(row[xField]), value: toNumber(row[valueField]) ?? 0 })),
        },
      ],
    };
  }

  if (widget.chart_type === "scatter") {
    const valueField = yFields[0];
    return {
      ...common,
      grid: { left: 54, right: 24, top: 24, bottom: 46 },
      xAxis: {
        type: "value",
        name: xField.replaceAll("_", " "),
        nameTextStyle: { color: "#7F8793" },
        axisLine: { lineStyle: { color: "#343943" } },
        axisLabel: { color: "#7F8793", fontSize: 10 },
        splitLine: { lineStyle: { color: "#242831", type: "dashed" } },
      },
      yAxis: {
        type: "value",
        name: valueField?.replaceAll("_", " "),
        nameTextStyle: { color: "#7F8793" },
        axisLine: { lineStyle: { color: "#343943" } },
        axisLabel: { color: "#7F8793", fontSize: 10 },
        splitLine: { lineStyle: { color: "#242831", type: "dashed" } },
      },
      series: [
        {
          type: "scatter",
          symbolSize: 10,
          data: widget.data.map((row) => [Number(row[xField]), Number(row[valueField])]),
          itemStyle: { color: colors[1], opacity: 0.78 },
        },
      ],
    };
  }

  const axisStyle = {
    axisLine: { lineStyle: { color: "#343943" } },
    axisTick: { show: false },
    axisLabel: { color: "#7F8793", fontSize: 10 },
    splitLine: { lineStyle: { color: "#242831", type: "dashed" as const } },
  };
  const seriesType: "bar" | "line" = widget.chart_type === "bar" ? "bar" : "line";
  const pivot = widget.series_field && yFields.length > 0
    ? pivotSeries(widget.data, xField, widget.series_field, yFields[0])
    : null;
  const categories = pivot?.categories ?? labels;
  const seriesData = pivot
    ? pivot.series
    : yFields.map((field) => ({ name: field.replaceAll("_", " "), values: widget.data.map((row) => toNumber(row[field])) }));

  return {
    ...common,
    legend: seriesData.length > 1 ? { top: 0, type: "scroll", textStyle: { color: "#8F96A3" } } : undefined,
    xAxis: {
      type: "category",
      data: categories,
      ...axisStyle,
      axisLabel: { ...axisStyle.axisLabel, rotate: categories.some((label) => label.length > 12) ? 24 : 0 },
    },
    yAxis: { type: "value", ...axisStyle },
    series: seriesData.map(({ name, values }, index) => ({
      name,
      type: seriesType,
      data: values,
      smooth: widget.chart_type === "line" || widget.chart_type === "area",
      symbol: "circle",
      symbolSize: 6,
      showSymbol: categories.length < 30,
      areaStyle: widget.chart_type === "area" ? { opacity: 0.16 } : undefined,
      lineStyle: { width: 2.5 },
      itemStyle: { borderRadius: widget.chart_type === "bar" ? [4, 4, 0, 0] : 0 },
      color: colors[index % colors.length],
    })) as SeriesOption[],
  };
}
