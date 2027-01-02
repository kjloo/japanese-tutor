import { expect, it } from "vitest";
import type { AnkiConfig } from "../../types/AnkiTypes";
import { selectAnkiPreset } from "../selectAnkiPreset";

const preset: AnkiConfig = {
  _id: "custom",
  name: "Custom",
  deck_id: 1,
  deck_name: "Japanese",
  model_id: 2,
  model_name: "Basic",
  settings: { Front: "sentence" },
};
const defaultPreset = { ...preset, _id: "default", is_default: true };

it("preserves an available selection over the default", () => {
  expect(selectAnkiPreset([defaultPreset, preset], preset._id)).toBe(
    preset._id,
  );
});

it.each(["", "missing"])("falls back to the default from %j", (previous) => {
  expect(selectAnkiPreset([preset, defaultPreset], previous)).toBe(
    defaultPreset._id,
  );
});

it("returns blank when no default is available", () => {
  expect(selectAnkiPreset([preset], "missing")).toBe("");
  expect(selectAnkiPreset([], preset._id)).toBe("");
});
