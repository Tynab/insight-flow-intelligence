export type ChartType = "bar" | "line" | "area" | "pie" | "scatter" | "table" | "kpi";
export type NumberFormat = "number" | "integer" | "decimal" | "percent" | "compact";

export interface WidgetLayout {
  x: number;
  y: number;
  w: number;
  h: number;
}

/** A widget as the API returns it. Placement on the grid is decided here, in the browser. */
export interface ApiWidget {
  id: string;
  title: string;
  description: string;
  chart_type: ChartType;
  x_field?: string | null;
  y_fields: string[];
  series_field?: string | null;
  value_field?: string | null;
  number_format: NumberFormat;
  data: Record<string, unknown>[];
  sql?: string | null;
}

export interface Widget extends ApiWidget {
  layout: WidgetLayout;
}

export interface DashboardResponse {
  title: string;
  subtitle: string;
  widgets: ApiWidget[];
}

export interface CopilotResponse {
  title: string;
  message: string;
  mode: "openai" | "demo";
  widgets: ApiWidget[];
}

export interface MetaResponse {
  app_name: string;
  model: string;
  copilot_mode: "openai" | "demo";
  dataset: string;
}
