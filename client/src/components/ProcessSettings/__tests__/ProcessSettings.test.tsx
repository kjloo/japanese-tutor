import { render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { fetchAnkiConfigs } from "../../../api/anki";
import { fetchInputs } from "../../../api/io";
import { AnkiSource } from "../../../types/AnkiTypes";
import ProcessSettings from "../ProcessSettings";

vi.mock("../../../api/anki");
vi.mock("../../../api/io");

it("loads only mining presets for video playback", async () => {
  vi.mocked(fetchInputs).mockResolvedValue([]);
  vi.mocked(fetchAnkiConfigs).mockResolvedValue([
    {
      _id: "mining",
      name: "Mining preset",
      deck_id: 1,
      deck_name: "Deck",
      model_id: 2,
      model_name: "Custom",
      settings: { Front: "kanji" },
      source: AnkiSource.MINING,
    },
    {
      _id: "primary",
      name: "Default mining preset",
      deck_id: 1,
      deck_name: "Deck",
      model_id: 2,
      model_name: "Custom",
      settings: { Front: "kanji" },
      source: AnkiSource.MINING,
      is_default: true,
    },
  ]);
  render(
    <ProcessSettings
      onVideo={vi.fn()}
      onProcess={vi.fn()}
      onCancel={vi.fn()}
    />,
  );
  expect(
    await screen.findByRole("option", { name: "Mining preset" }),
  ).toBeInTheDocument();
  expect(fetchAnkiConfigs).toHaveBeenCalledWith(AnkiSource.MINING);
  expect(screen.getByRole("combobox")).toHaveValue("primary");
});
