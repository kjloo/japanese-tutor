import type { AnkiConfig } from "../types/AnkiTypes";

export function selectAnkiPreset(
  configs: readonly AnkiConfig[],
  selectedId: string,
): string {
  if (configs.some((config) => config._id === selectedId)) return selectedId;
  return configs.find((config) => config.is_default === true)?._id ?? "";
}
