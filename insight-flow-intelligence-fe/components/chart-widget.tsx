"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import * as echarts from "echarts";
import { Braces, GripHorizontal, MoreHorizontal, Trash2, X } from "lucide-react";

import { buildOption, formatValue } from "@/lib/chart";
import type { Widget } from "@/lib/types";


function EChart({ widget }: { widget: Widget }) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);
  const { data, chart_type, x_field, y_fields, series_field } = widget;
  // Moving or resizing a widget creates a new widget object but keeps these
  // fields, so the chart is only redrawn when what it shows changes.
  const option = useMemo(
    () => buildOption({ data, chart_type, x_field, y_fields, series_field }),
    [data, chart_type, x_field, y_fields, series_field],
  );

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const chart = echarts.init(container, undefined, { renderer: "canvas" });
    chartRef.current = chart;
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(container);
    return () => {
      observer.disconnect();
      chart.dispose();
      chartRef.current = null;
    };
  }, []);

  useEffect(() => {
    chartRef.current?.setOption(option, { notMerge: true });
  }, [option]);

  return <div className="h-full min-h-0 w-full" ref={containerRef} />;
}


function DataTable({ widget }: { widget: Widget }) {
  const columns = Object.keys(widget.data[0] ?? {});
  return (
    <div className="h-full overflow-auto rounded-xl border border-[#262b33]">
      <table className="w-full border-collapse text-left text-xs">
        <thead className="sticky top-0 z-10 bg-[#1b1e24] text-[10px] uppercase tracking-[0.12em] text-[#858d99]">
          <tr>
            {columns.map((column) => <th className="px-3 py-3 font-semibold" key={column}>{column.replaceAll("_", " ")}</th>)}
          </tr>
        </thead>
        <tbody>
          {widget.data.map((row, index) => (
            <tr className="border-t border-[#252a31] text-[#c7ccd4] hover:bg-[#1a1e23]" key={index}>
              {columns.map((column) => <td className="whitespace-nowrap px-3 py-2.5" key={column}>{String(row[column] ?? "—")}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}


export function ChartWidget({ widget, onRemove }: { widget: Widget; onRemove: () => void }) {
  const [showSql, setShowSql] = useState(false);
  const scalar = widget.data[0]?.[widget.value_field ?? "value"];

  return (
    <article className="group relative flex h-full flex-col overflow-hidden rounded-2xl border border-[#262b33] bg-[#14171c] shadow-[0_14px_40px_rgba(0,0,0,0.16)] transition hover:border-[#343a44]">
      <header className="drag-handle relative z-10 flex shrink-0 cursor-move items-start justify-between px-4 pb-1 pt-3.5">
        <div className="min-w-0">
          <h2 className={`${widget.chart_type === "kpi" ? "line-clamp-2 leading-4" : "truncate"} text-[13px] font-semibold tracking-tight text-[#f0f2f5]`}>{widget.title}</h2>
          {widget.description && <p className="mt-0.5 truncate text-[10px] text-[#747c88]">{widget.description}</p>}
        </div>
        <div className="flex items-center gap-0.5 pl-2 text-[#68707c] opacity-0 transition group-hover:opacity-100">
          {widget.sql && (
            <button aria-label="View SQL" className="rounded-md p-1.5 hover:bg-[#252a31] hover:text-[#f2c94c]" onClick={() => setShowSql(true)} type="button"><Braces size={14} /></button>
          )}
          <button aria-label="Remove widget" className="rounded-md p-1.5 hover:bg-[#352326] hover:text-[#ff8181]" onClick={onRemove} type="button"><Trash2 size={14} /></button>
          <MoreHorizontal size={15} />
        </div>
      </header>

      <div className="min-h-0 flex-1 px-3 pb-3 pt-1">
        {widget.chart_type === "kpi" ? (
          <div className="flex h-full min-h-0 items-center justify-between gap-3 px-1">
            <div className="min-w-0 truncate text-[clamp(1.9rem,3vw,3rem)] font-semibold leading-none tracking-[-0.05em] text-white">
              {formatValue(scalar, widget.number_format)}
            </div>
            <div className="grid size-9 shrink-0 place-items-center rounded-xl bg-[#f2c94c]/10 text-[#f2c94c]"><GripHorizontal size={17} /></div>
          </div>
        ) : widget.chart_type === "table" ? (
          <DataTable widget={widget} />
        ) : (
          <EChart widget={widget} />
        )}
      </div>

      {showSql && (
        <div className="absolute inset-0 z-20 flex flex-col bg-[#111419]/98 p-4 backdrop-blur">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-[#f2c94c]">Generated SQL</span>
            <button aria-label="Close SQL" className="rounded-md p-1 text-[#89919d] hover:bg-[#252a31] hover:text-white" onClick={() => setShowSql(false)} type="button"><X size={16} /></button>
          </div>
          <pre className="mt-3 min-h-0 flex-1 overflow-auto whitespace-pre-wrap rounded-xl border border-[#292e36] bg-[#0c0e11] p-3 text-[10px] leading-5 text-[#aeb5c0]">{widget.sql}</pre>
        </div>
      )}
    </article>
  );
}
