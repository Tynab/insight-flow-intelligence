import { create } from "zustand";

import { arrangeWidgets } from "./layout";
import type { ApiWidget, Widget } from "./types";


interface DashboardState {
  title: string;
  subtitle: string;
  widgets: Widget[];
  initialTitle: string;
  initialSubtitle: string;
  initialWidgets: Widget[];
  loading: boolean;
  error: string | null;
  copilotMessage: string | null;
  setOverview: (title: string, subtitle: string, widgets: ApiWidget[]) => void;
  replaceDashboard: (title: string, widgets: ApiWidget[], message: string) => void;
  updateLayout: (layouts: Array<{ i: string; x: number; y: number; w: number; h: number }>) => void;
  removeWidget: (id: string) => void;
  reset: () => void;
  setLoading: (loading: boolean) => void;
  setError: (error: string | null) => void;
}


export const useDashboardStore = create<DashboardState>((set) => ({
  title: "TV Shows Intelligence",
  subtitle: "Interactive overview of catalog, ratings, genres and releases",
  widgets: [],
  initialTitle: "TV Shows Intelligence",
  initialSubtitle: "Interactive overview of catalog, ratings, genres and releases",
  initialWidgets: [],
  loading: true,
  error: null,
  copilotMessage: null,
  setOverview: (title, subtitle, widgets) =>
    set({
      title,
      subtitle,
      widgets: arrangeWidgets(widgets),
      initialTitle: title,
      initialSubtitle: subtitle,
      initialWidgets: arrangeWidgets(widgets),
      loading: false,
      error: null,
    }),
  replaceDashboard: (title, widgets, message) =>
    set({
      title,
      subtitle: "AI-generated analysis based on your question and live query results",
      widgets: arrangeWidgets(widgets),
      copilotMessage: message,
      loading: false,
      error: null,
    }),
  updateLayout: (layouts) =>
    set((state) => ({
      widgets: state.widgets.map((widget) => {
        const item = layouts.find((layout) => layout.i === widget.id);
        return item
          ? { ...widget, layout: { x: item.x, y: item.y, w: item.w, h: item.h } }
          : widget;
      }),
    })),
  removeWidget: (id) =>
    set((state) => ({ widgets: state.widgets.filter((widget) => widget.id !== id) })),
  reset: () =>
    set((state) => ({
      widgets: state.initialWidgets,
      title: state.initialTitle,
      subtitle: state.initialSubtitle,
      copilotMessage: null,
      error: null,
      loading: false,
    })),
  setLoading: (loading) => set({ loading }),
  setError: (error) => set({ error, loading: false }),
}));
