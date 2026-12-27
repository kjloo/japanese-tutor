import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import {
  createAnkiDeckCard,
  fetchAnkiConfigs,
  fetchAnkiDeckNotes,
  prepareAnkiValues,
  updateAnkiDeckCard,
} from "../../../api/anki";
import { ApiError } from "../../../api/client";
import { AnkiSource } from "../../../types/AnkiTypes";
import AnkiExporter from "../AnkiExporter";

vi.mock("../../../api/anki");

const config = {
  _id: "one",
  name: "Mining deck",
  deck_name: "Japanese",
  deck_id: 1,
  model_name: "Custom",
  model_id: 2,
  source: AnkiSource.MINING,
  settings: { Front: "kanji", Back: "definition", Audio: "sentence_audio" },
};

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(fetchAnkiConfigs).mockResolvedValue([config]);
  vi.mocked(prepareAnkiValues).mockResolvedValue({
    sentence_furigana: "",
    translation: null,
    selected_word: null,
    words: [],
    values: {},
  });
});

it("creates from the source-specific mapping without looking up an existing note", async () => {
  vi.mocked(createAnkiDeckCard).mockResolvedValueOnce({ note: 123 });
  render(
    <AnkiExporter
      source={AnkiSource.MINING}
      initialValues={{ kanji: "猫", definition: "cat" }}
    />,
  );
  await screen.findByRole("option", { name: config.name });
  fireEvent.click(screen.getByRole("button", { name: "Create card" }));
  expect(await screen.findByText(/Note ID: 123/)).toBeInTheDocument();
  expect(fetchAnkiConfigs).toHaveBeenCalledExactlyOnceWith(AnkiSource.MINING);
  expect(createAnkiDeckCard).toHaveBeenCalledWith(1, {
    deck_name: "Japanese",
    model_name: "Custom",
    settings: config.settings,
    values: { kanji: "猫", definition: "cat" },
  });
  expect(fetchAnkiDeckNotes).not.toHaveBeenCalled();
  expect(updateAnkiDeckCard).not.toHaveBeenCalled();
});

it("requires an explicit note and fields before updating, leaving other fields and audio alone", async () => {
  vi.mocked(fetchAnkiDeckNotes).mockResolvedValueOnce([
    {
      note_id: 123,
      model_name: "Custom",
      fields: { Front: "猫", Back: "Old" },
    },
    { note_id: 456, model_name: "Other", fields: { Front: "Other" } },
  ]);
  vi.mocked(updateAnkiDeckCard).mockResolvedValueOnce({
    note: 123,
    fields: { Back: "cat" },
  });
  render(
    <AnkiExporter
      source={AnkiSource.MINING}
      audioFilename="demo.mp3"
      initialValues={{ kanji: "猫", definition: "cat" }}
    />,
  );
  await screen.findByRole("option", { name: config.name });
  fireEvent.click(screen.getByLabelText("Update existing card"));
  const submit = screen.getByRole("button", { name: "Update card" });
  expect(submit).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Search notes"), {
    target: { value: "猫" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Find notes" }));
  const result = await screen.findByRole("option", { name: /#123/ });
  expect(
    screen.queryByRole("option", { name: /#456/ }),
  ).not.toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Existing note"), {
    target: { value: result.getAttribute("value") },
  });
  expect(submit).toBeDisabled();
  fireEvent.click(screen.getByLabelText("Update Back"));
  const changes = screen.getByRole("region", { name: "Review changes" });
  expect(changes).toHaveTextContent("Only selected fields will change");
  expect(within(changes).getByRole("heading", { name: "Back" })).toBeVisible();
  expect(within(changes).getByText("Old")).toBeVisible();
  expect(within(changes).getByText("cat")).toBeVisible();
  expect(within(changes).queryByRole("heading", { name: "Front" })).toBeNull();
  expect(
    screen.getByRole("heading", { name: /Selected note #123/ }),
  ).toHaveTextContent("猫");
  fireEvent.click(submit);
  expect(await screen.findByText(/Updated Anki note #123/)).toBeInTheDocument();
  expect(fetchAnkiDeckNotes).toHaveBeenCalledExactlyOnceWith(1, "猫");
  expect(updateAnkiDeckCard).toHaveBeenCalledExactlyOnceWith(1, 123, {
    deck_name: "Japanese",
    model_name: "Custom",
    settings: { Back: "definition" },
    values: { definition: "cat" },
  });
  expect(createAnkiDeckCard).not.toHaveBeenCalled();
});

it("shows acknowledged definition, example, and stored audio without relying on a refresh", async () => {
  const settings = {
    Front: "kanji",
    Definition: "definition",
    Example: "sentence",
    Audio: "sentence_audio",
  };
  vi.mocked(fetchAnkiConfigs).mockResolvedValueOnce([{ ...config, settings }]);
  const oldFields = {
    Front: "猫",
    Definition: "Old definition",
    Example: "Old example",
    Audio: "[sound:old.mp3]",
  };
  const savedFields = {
    Definition: "A cat",
    Example: "猫がいる",
    Audio: "[sound:anki-stored-unique.mp3]",
  };
  vi.mocked(fetchAnkiDeckNotes)
    .mockResolvedValueOnce([
      { note_id: 123, model_name: "Custom", fields: oldFields },
    ])
    .mockRejectedValue(new Error("Note lookup is unavailable after save"));
  vi.mocked(updateAnkiDeckCard).mockResolvedValueOnce({
    note: 123,
    fields: savedFields,
  });
  render(
    <AnkiExporter
      source={AnkiSource.MINING}
      audioFilename="demo.mp3"
      initialValues={{ sentence: "猫がいる", definition: "A cat" }}
    />,
  );
  await screen.findByRole("option", { name: config.name });
  fireEvent.click(screen.getByLabelText("Update existing card"));
  fireEvent.click(screen.getByRole("button", { name: "Find notes" }));
  fireEvent.change(await screen.findByLabelText("Existing note"), {
    target: { value: "123" },
  });
  for (const field of Object.keys(savedFields)) {
    fireEvent.click(screen.getByLabelText("Update " + field));
  }
  expect(
    screen.getByText(oldFields.Audio, { selector: "dd" }),
  ).toBeInTheDocument();
  const changes = screen.getByRole("region", { name: "Review changes" });
  expect(within(changes).getByText(oldFields.Audio)).toBeVisible();
  expect(within(changes).getByText(/New recording: demo.mp3/)).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Update card" }));

  expect(await screen.findByText("Updated Anki note #123")).toBeInTheDocument();
  for (const value of Object.values(savedFields)) {
    expect(screen.getByText(value, { selector: "dd" })).toBeInTheDocument();
  }
  for (const value of [
    oldFields.Definition,
    oldFields.Example,
    oldFields.Audio,
  ]) {
    expect(screen.queryByText(value)).not.toBeInTheDocument();
  }
  expect(
    screen.getByText(oldFields.Front, { selector: "dd" }),
  ).toBeInTheDocument();
  expect(screen.getByLabelText("Existing note")).toHaveValue("123");
  expect(screen.getByRole("button", { name: "Update card" })).toBeDisabled();
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  expect(fetchAnkiDeckNotes).toHaveBeenCalledTimes(1);
});

it("reports empty and failed note searches without enabling update", async () => {
  vi.mocked(fetchAnkiDeckNotes)
    .mockResolvedValueOnce([])
    .mockRejectedValueOnce(new Error("Anki is offline"));
  render(<AnkiExporter source={AnkiSource.CHAT} />);
  await screen.findByRole("option", { name: config.name });
  expect(fetchAnkiConfigs).toHaveBeenCalledExactlyOnceWith(AnkiSource.CHAT);
  fireEvent.click(screen.getByLabelText("Update existing card"));
  const find = screen.getByRole("button", { name: "Find notes" });
  fireEvent.click(find);
  expect(await screen.findByText("No matching notes.")).toBeInTheDocument();
  fireEvent.click(find);
  expect(await screen.findByRole("alert")).toHaveTextContent("Anki is offline");
  expect(screen.queryByRole("heading", { name: /Selected note/ })).toBeNull();
  expect(screen.getByRole("button", { name: "Update card" })).toBeDisabled();
});

it.each([0, 1, 2])(
  "starts Update from a duplicate without picking or submitting any of %i matches",
  async (count) => {
    const matches = [
      {
        note_id: 123,
        model_name: "Custom",
        fields: { Front: "犬", Back: "Old" },
      },
      {
        note_id: 456,
        model_name: "Custom",
        fields: { Front: "犬", Back: "Other" },
      },
    ].slice(0, count);
    vi.mocked(createAnkiDeckCard).mockRejectedValueOnce(
      new ApiError(
        "A matching Anki card already exists. You can update it in the exporter.",
        {
          status: 409,
        },
      ),
    );
    vi.mocked(fetchAnkiDeckNotes).mockResolvedValueOnce(matches);
    render(
      <AnkiExporter
        source={AnkiSource.MINING}
        initialValues={{ kanji: "猫", definition: "cat" }}
      />,
    );
    await screen.findByRole("option", { name: config.name });
    fireEvent.change(screen.getByLabelText("Word / Kanji"), {
      target: { value: " 犬 " },
    });
    fireEvent.change(screen.getByLabelText("Word definition"), {
      target: { value: "my definition" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create card" }));

    const notice = await screen.findByRole("alert");
    expect(notice).toHaveTextContent("You can update it in the exporter.");
    expect(notice).not.toHaveTextContent("edit the existing note in Anki");
    expect(fetchAnkiDeckNotes).not.toHaveBeenCalled();
    fireEvent.click(
      screen.getByRole("button", { name: "Find matching card to update" }),
    );

    expect(screen.getByLabelText("Update existing card")).toBeChecked();
    expect(screen.getByLabelText("Search notes")).toHaveValue("犬");
    expect(screen.getByLabelText("Word / Kanji")).toHaveValue(" 犬 ");
    expect(screen.getByLabelText("Word definition")).toHaveValue(
      "my definition",
    );
    if (matches.length > 0) {
      const noteSelect = await screen.findByLabelText("Existing note");
      expect(noteSelect).toHaveValue("");
      for (const { note_id } of matches) {
        expect(
          screen.getByRole("option", { name: new RegExp("#" + note_id) }),
        ).toBeInTheDocument();
      }
    } else {
      expect(await screen.findByText("No matching notes.")).toBeInTheDocument();
    }
    expect(fetchAnkiDeckNotes).toHaveBeenCalledExactlyOnceWith(1, "犬");
    expect(screen.getByRole("button", { name: "Update card" })).toBeDisabled();
    expect(updateAnkiDeckCard).not.toHaveBeenCalled();
  },
);
