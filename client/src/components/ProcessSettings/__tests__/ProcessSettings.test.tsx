import { fireEvent, render, screen } from "@testing-library/react";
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
  const onProcess = vi.fn();
  render(
    <ProcessSettings
      onVideo={vi.fn()}
      onProcess={onProcess}
      onCancel={vi.fn()}
    />,
  );
  expect(
    await screen.findByRole("option", { name: "Mining preset" }),
  ).toBeInTheDocument();
  expect(fetchAnkiConfigs).toHaveBeenCalledWith(AnkiSource.MINING);
  expect(screen.getByRole("combobox")).toHaveValue("primary");
  fireEvent.click(screen.getByRole("button", { name: "Process" }));
  expect(onProcess.mock.lastCall?.[0]).not.toHaveProperty("anki_config_id");
});

it("leaves video playback without a preset until the learner chooses one", async () => {
  vi.mocked(fetchInputs).mockResolvedValue(["clip.mp4"]);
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
      is_default: false,
    },
  ]);
  const onVideo = vi.fn();
  render(
    <ProcessSettings
      onVideo={onVideo}
      onProcess={vi.fn()}
      onCancel={vi.fn()}
    />,
  );
  await screen.findByRole("option", { name: "Mining preset" });
  const picker = screen.getByRole("combobox");
  expect(picker).toHaveValue("");
  expect(
    screen.getByRole("option", { name: "Choose an Anki preset" }),
  ).toBeVisible();

  fireEvent.click(await screen.findByLabelText("clip.mp4"));
  fireEvent.click(screen.getByRole("button", { name: "Play Video" }));
  expect(onVideo).toHaveBeenLastCalledWith(
    "clip.mp4",
    expect.objectContaining({ anki_config_id: "" }),
  );
  fireEvent.change(picker, { target: { value: "mining" } });
  fireEvent.click(screen.getByRole("button", { name: "Play Video" }));
  expect(onVideo).toHaveBeenLastCalledWith(
    "clip.mp4",
    expect.objectContaining({ anki_config_id: "mining" }),
  );
});

it.each(["empty", "error"])(
  "offers no preset when the settings request is %s",
  async (result) => {
    vi.mocked(fetchInputs).mockResolvedValue(["clip.mp4"]);
    const log = vi.spyOn(console, "error").mockImplementation(() => {});
    if (result === "empty") vi.mocked(fetchAnkiConfigs).mockResolvedValue([]);
    else vi.mocked(fetchAnkiConfigs).mockRejectedValue(new Error("offline"));
    try {
      render(
        <ProcessSettings
          onVideo={vi.fn()}
          onProcess={vi.fn()}
          onCancel={vi.fn()}
        />,
      );
      await screen.findByLabelText("clip.mp4");
      expect(screen.getByRole<HTMLSelectElement>("combobox").value).toBe("");
      expect(screen.queryByRole("option")).not.toBeInTheDocument();
      if (result === "error") {
        expect(log).toHaveBeenCalledWith(
          "Error fetching configs:",
          expect.any(Error),
        );
      }
    } finally {
      log.mockRestore();
    }
  },
);
