import { beforeEach, describe, expect, it } from "vitest";

import { useDashboardStore } from "../lib/store";
import type { ApiWidget } from "../lib/types";


const widget = (id: string): ApiWidget => ({
  id,
  title: id,
  description: "",
  chart_type: "kpi",
  y_fields: [],
  number_format: "number",
  data: [{ value: 1 }],
});


describe("dashboard store", () => {
  beforeEach(() => {
    useDashboardStore.getState().setOverview("Overview", "Sub", [widget("a"), widget("b")]);
  });

  it("gives every widget a layout", () => {
    const { widgets } = useDashboardStore.getState();
    expect(widgets.every((item) => item.layout.w > 0)).toBe(true);
  });

  it("reset restores the overview and stops the loading state", () => {
    const store = useDashboardStore.getState();
    store.setLoading(true);
    store.replaceDashboard("Copilot", [widget("c")], "Answer");
    store.setLoading(true);
    useDashboardStore.getState().reset();

    const state = useDashboardStore.getState();
    expect(state.title).toBe("Overview");
    expect(state.widgets.map((item) => item.id)).toEqual(["a", "b"]);
    expect(state.loading).toBe(false);
    expect(state.copilotMessage).toBeNull();
  });

  it("removes a widget", () => {
    useDashboardStore.getState().removeWidget("a");
    expect(useDashboardStore.getState().widgets.map((item) => item.id)).toEqual(["b"]);
  });
});
