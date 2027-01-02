import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import {
  fetchAnkiConfigFields,
  fetchAnkiConfigs,
  fetchAnkiDecks,
  fetchAnkiModelFields,
  fetchAnkiModels,
  saveAnkiConfig,
} from "../../../api/anki";
import { AnkiSource } from "../../../types/AnkiTypes";
import AnkiCard from "../AnkiCard";

vi.mock("../../../api/anki");

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(fetchAnkiConfigs).mockResolvedValue([]);
  vi.mocked(fetchAnkiDecks).mockResolvedValue({ Japanese: 10 });
  vi.mocked(fetchAnkiModels).mockResolvedValue({ Custom: 20 });
  vi.mocked(fetchAnkiModelFields).mockResolvedValue(["My Expression", "Clip"]);
  vi.mocked(fetchAnkiConfigFields).mockResolvedValue(["sentence", "audio"]);
});

it("creates a source-specific config from the actual note type fields", async () => {
  const onSaved = vi.fn();
  const payload = {
    name: "TTS export",
    source: AnkiSource.TTS,
    deck_id: 10,
    deck_name: "Japanese",
    model_id: 20,
    model_name: "Custom",
    is_default: true,
    settings: { "My Expression": "sentence", Clip: "audio" },
  };
  const config = { ...payload, _id: "config-1" };
  vi.mocked(saveAnkiConfig).mockResolvedValue({ message: "Saved", config });
  render(
    <AnkiCard
      defaultSource={AnkiSource.TTS}
      onCancel={vi.fn()}
      onSaved={onSaved}
    />,
  );

  const name = await screen.findByRole("textbox", {
    name: "Configuration Name",
  });
  fireEvent.change(name, { target: { value: "T" } });
  fireEvent.change(name, { target: { value: "TTS export" } });
  fireEvent.click(screen.getByRole("button", { name: "Select Model" }));
  fireEvent.change(
    await screen.findByRole("combobox", { name: "My Expression" }),
    {
      target: { value: "sentence" },
    },
  );
  fireEvent.change(screen.getByRole("combobox", { name: "Clip" }), {
    target: { value: "audio" },
  });
  fireEvent.click(screen.getByLabelText("Set as default for TTS"));
  fireEvent.click(screen.getByRole("button", { name: "Save Configuration" }));
  expect(await screen.findByRole("status")).toHaveTextContent("Saved");
  expect(fetchAnkiConfigs).toHaveBeenCalledWith(AnkiSource.TTS);
  expect(fetchAnkiModelFields).toHaveBeenCalledWith(20);
  expect(fetchAnkiConfigFields).toHaveBeenCalledWith(AnkiSource.TTS);
  expect(saveAnkiConfig).toHaveBeenCalledWith(payload);
  expect(onSaved).toHaveBeenCalledWith(config);
});

it("switches sources and reports when settings cannot load", async () => {
  vi.mocked(fetchAnkiConfigs).mockImplementation(async (source) => {
    if (source === AnkiSource.CHAT) throw new Error("Mongo unavailable");
    return [];
  });
  render(<AnkiCard onCancel={vi.fn()} />);
  await screen.findByRole("textbox", { name: "Configuration Name" });
  fireEvent.change(screen.getByRole("combobox", { name: "Source" }), {
    target: { value: AnkiSource.CHAT },
  });
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Mongo unavailable",
  );
  expect(fetchAnkiConfigs).toHaveBeenCalledWith(AnkiSource.MINING);
  expect(fetchAnkiConfigs).toHaveBeenCalledWith(AnkiSource.CHAT);
});

it("edits a preset by ID and omits fields marked Do not map", async () => {
  const config = {
    _id: "existing",
    name: "TTS export",
    source: AnkiSource.TTS,
    deck_id: 10,
    deck_name: "Japanese",
    model_id: 20,
    model_name: "Custom",
    is_default: true,
    settings: { "My Expression": "sentence", Clip: "audio" },
  };
  vi.mocked(fetchAnkiConfigs).mockResolvedValue([config]);
  vi.mocked(saveAnkiConfig).mockResolvedValue({ message: "Saved" });
  render(<AnkiCard defaultSource={AnkiSource.TTS} />);

  await screen.findByRole("combobox", { name: "Configuration" });
  const next = screen.getByRole("button", { name: "Select Model" });
  expect(next).toBeEnabled();
  fireEvent.click(next);
  const clip = await screen.findByRole("combobox", { name: "Clip" });
  expect(clip).toHaveValue("audio");
  fireEvent.change(clip, { target: { value: "" } });
  fireEvent.click(screen.getByLabelText("Set as default for TTS"));
  fireEvent.click(screen.getByRole("button", { name: "Save Configuration" }));

  const { _id, ...preset } = config;
  expect(saveAnkiConfig).toHaveBeenCalledWith({
    ...preset,
    id: _id,
    is_default: false,
    settings: { "My Expression": "sentence" },
  });
  expect(await screen.findByRole("status")).toHaveTextContent("Saved");
});

it("hides Cancel when embedded and calls onCancel when supplied", async () => {
  const { rerender } = render(<AnkiCard />);
  await screen.findByRole("textbox", { name: "Configuration Name" });
  expect(
    screen.queryByRole("button", { name: "Cancel" }),
  ).not.toBeInTheDocument();

  const onCancel = vi.fn();
  rerender(<AnkiCard onCancel={onCancel} />);
  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(onCancel).toHaveBeenCalledOnce();
});

it("keeps the mapping form open when save fails", async () => {
  vi.mocked(saveAnkiConfig).mockRejectedValue(new Error("Name already exists"));
  render(<AnkiCard onCancel={vi.fn()} />);
  fireEvent.change(
    await screen.findByRole("textbox", { name: "Configuration Name" }),
    {
      target: { value: "Existing" },
    },
  );
  fireEvent.click(screen.getByRole("button", { name: "Select Model" }));
  fireEvent.change(
    await screen.findByRole("combobox", { name: "My Expression" }),
    {
      target: { value: "sentence" },
    },
  );
  fireEvent.click(screen.getByRole("button", { name: "Save Configuration" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Name already exists",
  );
  expect(screen.getByRole("combobox", { name: "My Expression" })).toHaveValue(
    "sentence",
  );
});
