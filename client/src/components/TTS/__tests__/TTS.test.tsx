import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import {
  createAnkiDeckCard,
  fetchAnkiConfigFields,
  fetchAnkiConfigs,
  fetchAnkiDecks,
  fetchAnkiDeckNotes,
  fetchAnkiModelFields,
  fetchAnkiModels,
  prepareAnkiValues,
  saveAnkiConfig,
} from "../../../api/anki";
import { describeVoice, translateSentence } from "../../../api/llm";
import {
  fetchDefinition,
  fetchFurigana,
  fetchProfiles,
  fetchLanguages,
  fetchSentenceWords,
  generateSpeech,
  VoiceProfile,
} from "../../../api/speech";
import { AnkiSource } from "../../../types/AnkiTypes";
import TTS from "../TTS";

vi.mock("../../../api/speech");
vi.mock("../../../api/anki");
vi.mock("../../../api/llm");
vi.mock("../VoiceProfileEditor", () => ({
  default: ({
    onSaved,
    initialProfileId,
    initialMoodId,
    profiles,
  }: {
    onSaved: (profile: VoiceProfile, moodId: string) => void;
    initialProfileId: string;
    initialMoodId: string;
    profiles: VoiceProfile[];
  }) => (
    <>
      <p>
        {initialProfileId}/{initialMoodId}
      </p>
      <button
        onClick={() =>
          onSaved(
            { ...profile, name: profiles.length ? "Renamed" : "Yui" },
            "Calm",
          )
        }
      >
        Mock save
      </button>
    </>
  ),
}));

const profile = {
  id: "yui",
  name: "Yui",
  japanese_name: "ゆい",
  moods: ["Calm", "Happy"].map((mood) => ({
    id: mood,
    mood,
    transcript: "Words",
    recipe: { start: 0, end: null, cuts: [], gain_db: 0 },
  })),
};

const exportConfig = {
  _id: "tts-cfg",
  name: "My Japanese deck",
  deck_id: 10,
  deck_name: "Japanese",
  model_id: 20,
  model_name: "Custom",
  settings: {
    Front: "sentence",
    Clip: "sentence_audio",
    Extra: "conjugation",
    Furigana: "sentence_furigana",
  },
  source: AnkiSource.TTS,
  is_default: true,
};

async function generateClip(sentence = "猫が寝る", word = "猫") {
  vi.mocked(fetchProfiles).mockResolvedValue([profile]);
  vi.mocked(generateSpeech).mockResolvedValueOnce({
    url: "/api/speech/output/demo.mp3",
    filename: "demo.mp3",
  });
  render(<TTS />);
  await screen.findByRole("option", { name: "English" });
  fireEvent.change(screen.getByLabelText("Text to speak:"), {
    target: { value: sentence },
  });
  await screen.findByRole("option", { name: word });
  fireEvent.click(screen.getByRole("button", { name: "Clone Voice" }));
  await screen.findByRole("link", { name: "Download demo.mp3" });
}

it("looks up the vocab locally, uses it to name the clip, and searches Anki by that word", async () => {
  vi.mocked(fetchDefinition).mockResolvedValueOnce(["cat"]);
  vi.mocked(fetchAnkiConfigs).mockResolvedValueOnce([exportConfig]);
  await generateClip();
  await waitFor(() =>
    expect(screen.getByLabelText("Definition")).toHaveValue("cat"),
  );
  expect(screen.getByLabelText("Definition")).toHaveAttribute("readonly");
  expect(
    screen.queryByRole("button", { name: /dictionary senses/i }),
  ).not.toBeInTheDocument();
  expect(fetchDefinition).toHaveBeenCalledExactlyOnceWith("猫");
  expect(generateSpeech).toHaveBeenCalledWith(
    expect.objectContaining({ filename: "猫" }),
  );
  expect(prepareAnkiValues).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Export to Anki" }));
  const panel = within(screen.getByRole("dialog", { name: "Anki exporter" }));
  await panel.findByRole("option", { name: exportConfig.name });
  vi.mocked(fetchAnkiDeckNotes).mockResolvedValueOnce([
    {
      note_id: 42,
      model_name: exportConfig.model_name,
      fields: { Front: "猫" },
    },
  ]);
  fireEvent.click(panel.getByLabelText("Update existing card"));
  expect(panel.getByLabelText("Search notes")).toHaveValue("猫");
  expect(await panel.findByRole("option", { name: "#42 · 猫" })).toBeVisible();
  expect(panel.getByLabelText("Existing note")).toHaveValue("");
  expect(panel.getByRole("button", { name: "Update card" })).toBeDisabled();
  expect(fetchAnkiDeckNotes).toHaveBeenCalledExactlyOnceWith(10, "猫", 20);
});

it("keeps the original sense numbers and preserves the selected lines in the Anki draft", async () => {
  const definition = "unusual occurrence (1)\nmutation (3)";
  vi.mocked(fetchSentenceWords).mockResolvedValue(["変異"]);
  vi.mocked(fetchDefinition).mockResolvedValue([
    "unusual occurrence",
    "variation",
    "mutation",
  ]);
  vi.mocked(fetchAnkiConfigs).mockResolvedValueOnce([
    { ...exportConfig, settings: { Word: "kanji", Definition: "definition" } },
  ]);
  vi.mocked(prepareAnkiValues).mockResolvedValueOnce({
    sentence_furigana: "",
    translation: null,
    selected_word: "変異",
    words: [
      { word: "変異", values: { kanji: "変異", definition: "variation" } },
      { word: "起きる", values: { kanji: "起きる", definition: "to happen" } },
    ],
    values: { kanji: "変異", definition: "variation" },
  });
  await generateClip("変異が起きた。", "変異");
  const preview = screen.getByLabelText("Definition");
  const dropdown = await screen.findByRole("button", {
    name: /dictionary senses/i,
  });
  expect(dropdown).toHaveAttribute("aria-expanded", "false");
  expect(
    screen.queryByRole("checkbox", { name: "3. mutation" }),
  ).not.toBeInTheDocument();
  fireEvent.click(dropdown);
  const first = await screen.findByRole("checkbox", {
    name: "1. unusual occurrence",
  });
  const third = screen.getByRole("checkbox", { name: "3. mutation" });
  expect(first).toBeChecked();
  expect(preview).toHaveValue("unusual occurrence");
  fireEvent.click(first);
  expect(preview).toHaveValue("");
  dropdown.focus();
  const thirdLabelText = screen.getByText("3. mutation");
  if (fireEvent.mouseDown(thirdLabelText)) dropdown.blur();
  expect(thirdLabelText).toBeVisible();
  fireEvent.click(thirdLabelText);
  expect(third).toBeChecked();
  expect(dropdown).toHaveAttribute("aria-expanded", "true");
  expect(preview).toHaveValue("mutation");
  fireEvent.click(first);
  expect(preview).toHaveValue(definition);
  expect(dropdown).toHaveAccessibleName("Dictionary senses: 2 of 3 selected");
  expect(dropdown).toHaveAttribute("aria-expanded", "true");
  fireEvent.keyDown(third, { key: "Escape" });
  expect(dropdown).toHaveAttribute("aria-expanded", "false");
  expect(dropdown).toHaveFocus();
  fireEvent.click(dropdown);
  act(() => preview.focus());
  expect(dropdown).toHaveAttribute("aria-expanded", "false");
  fireEvent.click(dropdown);
  fireEvent.pointerDown(preview);
  expect(dropdown).toHaveAttribute("aria-expanded", "false");
  fireEvent.click(dropdown);
  fireEvent.click(dropdown);
  expect(dropdown).toHaveAttribute("aria-expanded", "false");
  expect(preview).toHaveValue(definition);
  vi.mocked(generateSpeech).mockResolvedValueOnce({
    url: "/api/speech/output/revised.mp3",
    filename: "revised.mp3",
  });
  fireEvent.click(screen.getByRole("button", { name: "Clone Voice" }));
  await screen.findByRole("link", { name: "Download revised.mp3" });
  fireEvent.change(screen.getByLabelText("Text to speak:"), {
    target: { value: "変異が見つかった。" },
  });
  await screen.findByRole("option", { name: "変異" });
  expect(preview).toHaveValue(definition);
  expect(fetchDefinition).toHaveBeenCalledExactlyOnceWith("変異");
  const laterDropdown = screen.getByRole("button", {
    name: /dictionary senses/i,
  });
  fireEvent.click(laterDropdown);
  fireEvent.click(
    screen.getByRole("checkbox", { name: "1. unusual occurrence" }),
  );
  expect(preview).toHaveValue("mutation");
  fireEvent.click(laterDropdown);
  fireEvent.click(screen.getByRole("button", { name: "Export to Anki" }));
  const panel = within(screen.getByRole("dialog", { name: "Anki exporter" }));
  await panel.findByRole("option", { name: "起きる" });
  expect(panel.getByLabelText("Word definition")).toHaveValue(definition);
  const word = panel.getByLabelText("Word from sentence");
  fireEvent.change(word, { target: { value: "起きる" } });
  expect(panel.getByLabelText("Word definition")).toHaveValue("to happen");
  fireEvent.change(word, { target: { value: "変異" } });
  expect(panel.getByLabelText("Word definition")).toHaveValue(definition);
  expect(prepareAnkiValues).toHaveBeenCalledWith(
    expect.objectContaining({ sentence: "変異が起きた。" }),
  );
});

it.each([false, true])(
  "exports a late definition only for the clip's word (changed word: %s)",
  async (changedWord) => {
    let finishDefinition!: (definitions: string[]) => void;
    const preparedDefinition = "unusual occurrence; variation; mutation";
    vi.mocked(fetchSentenceWords).mockResolvedValue(["変異", "犬"]);
    vi.mocked(fetchDefinition).mockReturnValueOnce(
      new Promise((resolve) => {
        finishDefinition = resolve;
      }),
    );
    vi.mocked(fetchAnkiConfigs).mockResolvedValueOnce([
      {
        ...exportConfig,
        settings: { Word: "kanji", Definition: "definition" },
      },
    ]);
    vi.mocked(prepareAnkiValues).mockResolvedValueOnce({
      sentence_furigana: "",
      translation: null,
      selected_word: "変異",
      words: [
        {
          word: "変異",
          values: { kanji: "変異", definition: preparedDefinition },
        },
      ],
      values: { kanji: "変異", definition: preparedDefinition },
    });
    await generateClip("変異が起きた。", "変異");
    const preview = screen.getByLabelText("Definition");
    expect(preview).toHaveValue("");
    await act(async () =>
      finishDefinition(["unusual occurrence", "variation", "mutation"]),
    );
    await waitFor(() => expect(preview).toHaveValue("unusual occurrence"));
    if (changedWord) {
      vi.mocked(fetchDefinition).mockResolvedValueOnce(["dog"]);
      fireEvent.change(screen.getByLabelText("Vocab word"), {
        target: { value: "犬" },
      });
      await waitFor(() => expect(preview).toHaveValue("dog"));
    }
    fireEvent.click(screen.getByRole("button", { name: "Export to Anki" }));
    const panel = within(screen.getByRole("dialog", { name: "Anki exporter" }));
    await panel.findByRole("option", { name: "変異" });
    expect(panel.getByLabelText("Word definition")).toHaveValue(
      changedWord ? preparedDefinition : "unusual occurrence",
    );
  },
);

it.each(["clone", "generate"] as const)(
  "generates %s audio for a greeting after finding no vocabulary",
  async (mode) => {
    let finishWords!: (words: string[]) => void;
    vi.mocked(fetchSentenceWords).mockReturnValueOnce(
      new Promise((resolve) => {
        finishWords = resolve;
      }),
    );
    vi.mocked(fetchProfiles).mockResolvedValue([profile]);
    vi.mocked(generateSpeech).mockResolvedValueOnce({
      url: "/api/speech/output/fallback.mp3",
      filename: "fallback.mp3",
    });
    render(<TTS />);
    await screen.findByRole("option", { name: "Happy" });
    if (mode === "generate") {
      fireEvent.click(screen.getByRole("button", { name: "Generate Voice" }));
      fireEvent.change(screen.getByLabelText("Voice description:"), {
        target: { value: "Warm and clear" },
      });
    }
    const generate = screen.getByRole("button", {
      name: mode === "clone" ? "Clone Voice" : "Generate MP3",
    });
    expect(generate).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Text to speak:"), {
      target: { value: "こんにちは。" },
    });
    await waitFor(() => expect(fetchSentenceWords).toHaveBeenCalled());
    expect(generate).toBeDisabled();
    await act(async () => finishWords([]));
    expect(generate).toBeEnabled();
    fireEvent.click(generate);
    await screen.findByRole("link", { name: "Download fallback.mp3" });
    expect(generateSpeech).toHaveBeenCalledExactlyOnceWith(
      expect.objectContaining({ text: "こんにちは。", filename: "", mode }),
    );
  },
);

it("ignores stale definitions and leaves lookup failures non-blocking", async () => {
  let resolveOld!: (definitions: string[]) => void;
  vi.mocked(fetchDefinition)
    .mockReturnValueOnce(
      new Promise((resolve) => {
        resolveOld = resolve;
      }),
    )
    .mockRejectedValueOnce(new Error("Offline"));
  vi.mocked(fetchSentenceWords).mockResolvedValueOnce(["猫", "犬"]);
  render(<TTS />);
  const sentence = screen.getByLabelText("Text to speak:");
  fireEvent.change(sentence, { target: { value: "猫と犬が寝る" } });
  await screen.findByRole("option", { name: "犬" });
  const word = screen.getByLabelText("Vocab word");
  await waitFor(() => expect(fetchDefinition).toHaveBeenCalledWith("猫"));
  fireEvent.change(word, { target: { value: "犬" } });
  expect(
    await screen.findByText("Definition lookup unavailable."),
  ).toBeVisible();
  expect(
    screen.queryByRole("button", { name: /dictionary senses/i }),
  ).not.toBeInTheDocument();
  await act(async () => resolveOld(["cat"]));
  expect(screen.getByLabelText("Definition")).toHaveValue("");
  fireEvent.change(sentence, { target: { value: "" } });
  expect(
    screen.queryByText("Definition lookup unavailable."),
  ).not.toBeInTheDocument();
});

it("starts with the sentence, translates it, and uses the chosen word to name the audio", async () => {
  vi.mocked(fetchProfiles).mockResolvedValue([profile]);
  vi.mocked(fetchDefinition).mockImplementation(async (word) =>
    word === "犬" ? ["dog"] : ["cat"],
  );
  vi.mocked(fetchSentenceWords).mockResolvedValue(["猫", "犬"]);
  vi.mocked(translateSentence).mockResolvedValue("The cat and dog are asleep.");
  vi.mocked(generateSpeech).mockResolvedValueOnce({
    url: "/api/speech/output/demo.mp3",
    filename: "demo.mp3",
  });
  render(<TTS />);
  const sentence = screen.getByLabelText("Text to speak:");
  const translation = screen.getByLabelText("Translation");
  const word = screen.getByRole("combobox", { name: "Vocab word" });
  expect(screen.getAllByRole("textbox")[0]).toBe(sentence);
  expect(translation).toHaveAttribute("readonly");
  expect(word).toBeDisabled();
  fireEvent.change(sentence, { target: { value: "猫と犬が寝る" } });
  expect(screen.getByText("Translating…")).toBeVisible();
  await screen.findByRole("option", { name: "犬" });
  expect(translation).toHaveValue("The cat and dog are asleep.");
  expect(word).toHaveValue("猫");
  fireEvent.change(word, { target: { value: "犬" } });
  await waitFor(() =>
    expect(screen.getByLabelText("Definition")).toHaveValue("dog"),
  );

  fireEvent.change(sentence, { target: { value: "猫と犬が寝た" } });
  expect(word).toBeDisabled();
  await screen.findByRole("option", { name: "犬" });
  expect(word).toHaveValue("犬");
  fireEvent.click(screen.getByRole("button", { name: "Clone Voice" }));
  expect(generateSpeech).toHaveBeenCalledWith(
    expect.objectContaining({
      name: "Yui",
      text: "猫と犬が寝た",
      filename: "犬",
    }),
  );
  await screen.findByRole("link", { name: "Download demo.mp3" });

  vi.mocked(fetchSentenceWords).mockResolvedValueOnce(["猫"]);
  fireEvent.change(sentence, { target: { value: "猫が寝る" } });
  await screen.findByRole("option", { name: "猫" });
  expect(word).toHaveValue("猫");
  fireEvent.change(sentence, { target: { value: " 　 " } });
  expect(translation).toHaveValue("");
  expect(word).toHaveValue("");
  expect(screen.getByLabelText("Definition")).toHaveValue("");
});

it("cancels stale sentence requests and keeps word selection usable when translation fails", async () => {
  let resolveTranslation!: (translation: string) => void;
  let resolveWords!: (words: string[]) => void;
  vi.mocked(translateSentence)
    .mockReturnValueOnce(
      new Promise((resolve) => {
        resolveTranslation = resolve;
      }),
    )
    .mockRejectedValueOnce(new Error("Offline"));
  vi.mocked(fetchSentenceWords)
    .mockReturnValueOnce(
      new Promise((resolve) => {
        resolveWords = resolve;
      }),
    )
    .mockResolvedValueOnce(["犬"])
    .mockRejectedValueOnce(new Error("Offline"));
  render(<TTS />);
  const sentence = screen.getByLabelText("Text to speak:");
  fireEvent.change(sentence, { target: { value: "猫が寝る" } });
  await waitFor(() => expect(translateSentence).toHaveBeenCalledTimes(1));
  const oldTranslation = vi.mocked(translateSentence).mock.calls[0][1];
  const oldWords = vi.mocked(fetchSentenceWords).mock.calls[0][1];
  fireEvent.change(sentence, { target: { value: "犬が寝る" } });
  expect(oldTranslation?.aborted).toBe(true);
  expect(oldWords?.aborted).toBe(true);
  expect(await screen.findByText("Translation unavailable.")).toBeVisible();
  const word = screen.getByRole("combobox", { name: "Vocab word" });
  expect(word).toHaveValue("犬");
  await act(async () => {
    resolveWords(["猫"]);
    resolveTranslation("The cat sleeps.");
  });
  expect(word).toHaveValue("犬");
  expect(screen.getByLabelText("Translation")).toHaveValue("");

  fireEvent.change(sentence, { target: { value: "走る" } });
  expect(await screen.findByText("Vocab words unavailable.")).toBeVisible();
  expect(word).toBeDisabled();
  expect(screen.getByLabelText("Translation")).toHaveValue("The cat sleeps.");
});

it("leaves the vocabulary empty when the sentence has no content words", async () => {
  vi.mocked(fetchSentenceWords).mockResolvedValueOnce([]);
  render(<TTS />);
  fireEvent.change(screen.getByLabelText("Text to speak:"), {
    target: { value: "。" },
  });
  expect(await screen.findByText("No vocab words found.")).toBeVisible();
  expect(screen.getByRole("combobox", { name: "Vocab word" })).toBeDisabled();
});

async function openExport() {
  await generateClip();
  fireEvent.click(screen.getByRole("button", { name: "Export to Anki" }));
  const modal = await screen.findByRole("dialog", { name: "Anki exporter" });
  return within(modal).getByRole("region", { name: "Export to Anki" });
}

it.each(["button", "Escape", "backdrop"] as const)(
  "closes the Anki exporter with %s and restores focus without removing the clip",
  async (dismiss) => {
    vi.mocked(fetchAnkiConfigs).mockResolvedValueOnce([exportConfig]);
    await openExport();
    const modal = screen.getByRole("dialog", { name: "Anki exporter" });
    const close = within(modal).getByRole("button", {
      name: "Close Anki Exporter",
    });
    expect(close).toHaveFocus();
    await within(modal).findByRole("option", { name: exportConfig.name });
    fireEvent.click(
      within(modal).getByRole("heading", { name: "Export to Anki" }),
    );
    expect(modal).toBeInTheDocument();
    if (dismiss === "button") fireEvent.click(close);
    if (dismiss === "Escape")
      fireEvent(modal, new Event("cancel", { cancelable: true }));
    if (dismiss === "backdrop")
      fireEvent.click(modal, { clientX: -1, clientY: -1 });
    expect(
      screen.queryByRole("dialog", { name: "Anki exporter" }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Export to Anki" }),
    ).toHaveFocus();
    expect(
      screen.getByRole("link", { name: "Download demo.mp3" }),
    ).toBeVisible();
  },
);

it("does not contact Anki or prepare translation until export is opened and configs load", async () => {
  let finishConfigs!: (configs: (typeof exportConfig)[]) => void;
  vi.mocked(fetchAnkiConfigs).mockReturnValueOnce(
    new Promise((resolve) => {
      finishConfigs = resolve;
    }),
  );
  await generateClip();
  expect(fetchAnkiConfigs).not.toHaveBeenCalled();
  expect(prepareAnkiValues).not.toHaveBeenCalled();
  expect(
    screen.queryByRole("region", { name: "Export to Anki" }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByRole("dialog", { name: "Anki exporter" }),
  ).not.toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "Export to Anki" }));
  expect(fetchAnkiConfigs).toHaveBeenCalledWith(AnkiSource.TTS);
  expect(prepareAnkiValues).not.toHaveBeenCalled();

  await act(async () => finishConfigs([exportConfig]));
  expect(prepareAnkiValues).toHaveBeenCalledExactlyOnceWith({
    sentence: "猫が寝る",
    word: "猫",
    include_translation: false,
  });
  expect(
    screen.queryByRole("button", { name: "Translate" }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByLabelText("Sentence translation"),
  ).not.toBeInTheDocument();
  expect(screen.getByLabelText("Word from sentence")).toBeDisabled();
  expect(
    screen.queryByRole("button", { name: "Generate furigana" }),
  ).not.toBeInTheDocument();
});

it("requests translation when switching to a configuration that maps it", async () => {
  const translatedConfig = {
    ...exportConfig,
    _id: "translated",
    name: "Translated deck",
    is_default: false,
    settings: { ...exportConfig.settings, English: "translation" },
  };
  vi.mocked(fetchAnkiConfigs).mockResolvedValueOnce([
    exportConfig,
    translatedConfig,
  ]);
  const panel = within(await openExport());
  await panel.findByRole("option", { name: translatedConfig.name });
  expect(prepareAnkiValues).toHaveBeenCalledExactlyOnceWith({
    sentence: "猫が寝る",
    word: "猫",
    include_translation: false,
  });
  fireEvent.change(panel.getByLabelText("Anki configuration"), {
    target: { value: translatedConfig._id },
  });
  expect(prepareAnkiValues).toHaveBeenLastCalledWith({
    sentence: "猫が寝る",
    word: "猫",
    include_translation: true,
  });
  expect(
    panel.queryByRole("button", { name: "Translate" }),
  ).not.toBeInTheDocument();
});

it("exports generated audio and editable mapped values to the chosen deck", async () => {
  vi.mocked(fetchAnkiConfigs).mockResolvedValueOnce([exportConfig]);
  vi.mocked(createAnkiDeckCard).mockResolvedValueOnce({ note: 123 });
  vi.mocked(prepareAnkiValues).mockResolvedValueOnce({
    sentence_furigana: "猫[ねこ]が 寝[ね]る",
    translation: null,
    words: [],
    selected_word: null,
    values: { sentence_furigana: "猫[ねこ]が 寝[ね]る" },
  });
  const panel = within(await openExport());
  await panel.findByRole("option", { name: exportConfig.name });
  expect(fetchAnkiConfigs).toHaveBeenCalledWith(AnkiSource.TTS);
  expect(panel.getByLabelText("Sentence")).toHaveValue("猫が寝る");
  expect(panel.getByLabelText("Audio file")).toHaveValue("demo.mp3");
  await waitFor(() =>
    expect(panel.getByLabelText("Sentence with furigana")).toHaveValue(
      "猫[ねこ]が 寝[ね]る",
    ),
  );
  fireEvent.change(panel.getByLabelText("Sentence with furigana"), {
    target: { value: "Edited reading" },
  });
  fireEvent.change(panel.getByLabelText("Conjugation"), {
    target: { value: "Dictionary form" },
  });
  fireEvent.click(panel.getByRole("button", { name: "Create card" }));
  expect(await panel.findByText(/Note ID: 123/)).toBeInTheDocument();
  expect(createAnkiDeckCard).toHaveBeenCalledWith(10, {
    deck_name: "Japanese",
    model_id: 20,
    model_name: "Custom",
    settings: exportConfig.settings,
    values: {
      sentence: "猫が寝る",
      sentence_furigana: "Edited reading",
      conjugation: "Dictionary form",
    },
    audio_filename: "demo.mp3",
  });
});

it("opens TTS settings for an empty list and refreshes after saving", async () => {
  const savedConfig = { ...exportConfig, is_default: false };
  vi.mocked(fetchAnkiConfigs)
    .mockResolvedValueOnce([])
    .mockResolvedValueOnce([])
    .mockResolvedValueOnce([savedConfig]);
  vi.mocked(fetchAnkiDecks).mockResolvedValueOnce({ Japanese: 10 });
  vi.mocked(fetchAnkiModels).mockResolvedValueOnce({ Custom: 20 });
  vi.mocked(fetchAnkiModelFields).mockResolvedValueOnce(["Front"]);
  vi.mocked(fetchAnkiConfigFields).mockResolvedValueOnce(["sentence"]);
  vi.mocked(saveAnkiConfig).mockResolvedValueOnce({
    message: "Saved",
    config: savedConfig,
  });
  const panel = within(await openExport());
  expect(
    await panel.findByText("No saved TTS configurations."),
  ).toBeInTheDocument();
  expect(panel.getByRole("button", { name: "Create card" })).toBeDisabled();
  fireEvent.click(
    panel.getByRole("button", { name: "Manage Anki configurations" }),
  );
  const dialog = within(
    screen.getByRole("dialog", { name: "Anki configurations" }),
  );
  expect(dialog.getByRole("combobox", { name: "Source" })).toHaveValue("tts");
  fireEvent.change(
    await dialog.findByRole("textbox", { name: "Configuration Name" }),
    {
      target: { value: "My Japanese deck" },
    },
  );
  fireEvent.click(dialog.getByRole("button", { name: "Select Model" }));
  fireEvent.change(await dialog.findByRole("combobox", { name: "Front" }), {
    target: { value: "sentence" },
  });
  fireEvent.click(dialog.getByRole("button", { name: "Save Configuration" }));
  await panel.findByRole("option", { name: exportConfig.name });
  expect(
    screen.queryByRole("dialog", { name: "Anki configurations" }),
  ).not.toBeInTheDocument();
  expect(
    screen.getByRole("dialog", { name: "Anki exporter" }),
  ).toBeInTheDocument();
  expect(panel.getByLabelText("Anki configuration")).toHaveValue(
    exportConfig._id,
  );
  expect(fetchAnkiConfigs).toHaveBeenCalledTimes(3);
});

it("reports export failure without losing the draft", async () => {
  vi.mocked(fetchAnkiConfigs).mockResolvedValueOnce([exportConfig]);
  vi.mocked(createAnkiDeckCard).mockRejectedValueOnce(
    new Error("Anki is offline"),
  );
  const panel = within(await openExport());
  await panel.findByRole("option", { name: exportConfig.name });
  const create = panel.getByRole("button", { name: "Create card" });
  await waitFor(() => expect(create).toBeEnabled());
  fireEvent.click(create);
  expect(await panel.findByRole("alert")).toHaveTextContent("Anki is offline");
  expect(panel.getByLabelText("Sentence")).toHaveValue("猫が寝る");
});

it("shows the server's duplicate-note guidance and keeps the draft editable", async () => {
  const message =
    "A matching Anki card already exists. You can update it in the exporter.";
  vi.mocked(fetchAnkiConfigs).mockResolvedValueOnce([exportConfig]);
  vi.mocked(createAnkiDeckCard).mockRejectedValueOnce(
    Object.assign(new Error("Request failed with status code 409"), {
      isAxiosError: true,
      response: { status: 409, data: { error: message } },
    }),
  );
  const panel = within(await openExport());
  await panel.findByRole("option", { name: exportConfig.name });
  const sentence = panel.getByLabelText("Sentence");
  fireEvent.change(sentence, { target: { value: "猫が起きる" } });
  const create = panel.getByRole("button", { name: "Create card" });
  await waitFor(() => expect(create).toBeEnabled());
  fireEvent.click(create);
  expect(await panel.findByRole("alert")).toHaveTextContent(message);
  expect(sentence).toBeEnabled();
  expect(sentence).toHaveValue("猫が起きる");
});

it("prefills the translation and selected word, then exports editable overrides", async () => {
  const settings = {
    Front: "sentence",
    English: "translation",
    Furigana: "sentence_furigana",
    Word: "kanji",
    Definition: "definition",
    Reading: "hiragana",
    Romaji: "romaji",
    POS: "part_of_speech",
    "Natural Audio": "audio",
    "Natural Sentence Audio": "sentence_audio",
  };
  vi.mocked(fetchAnkiConfigs).mockResolvedValueOnce([
    { ...exportConfig, settings },
  ]);
  vi.mocked(createAnkiDeckCard).mockResolvedValueOnce({ note: 123 });
  const cat = {
    kanji: "猫",
    definition: "cat",
    hiragana: "ねこ",
    romaji: "neko",
    part_of_speech: "名詞",
  };
  const sleep = {
    kanji: "寝る",
    definition: "to sleep",
    hiragana: "ねる",
    romaji: "neru",
    part_of_speech: "動詞",
  };
  vi.mocked(prepareAnkiValues).mockResolvedValueOnce({
    sentence_furigana: "猫[ねこ]が 寝[ね]る",
    translation: "The cat sleeps.",
    selected_word: "猫",
    words: [
      { word: "猫", values: cat },
      { word: "寝る", values: sleep },
    ],
    values: {
      ...cat,
      sentence_furigana: "猫[ねこ]が 寝[ね]る",
      translation: "The cat sleeps.",
    },
  });
  vi.mocked(prepareAnkiValues).mockResolvedValueOnce({
    sentence_furigana: "猫[ねこ]が 寝[ね]る",
    translation: null,
    selected_word: "寝る",
    words: [
      { word: "猫", values: cat },
      { word: "寝る", values: sleep },
    ],
    values: { ...sleep, sentence_furigana: "猫[ねこ]が 寝[ね]る" },
    word_audio_filename: "sleep-only.mp3",
  });
  const panel = within(await openExport());
  expect(
    await panel.findByRole("option", { name: "寝る" }),
  ).toBeInTheDocument();
  expect(prepareAnkiValues).toHaveBeenCalledWith({
    sentence: "猫が寝る",
    word: "猫",
    include_translation: true,
    include_word_audio: true,
    word_audio_voice: expect.objectContaining({
      mode: "clone",
      name: "Yui",
      ref: "Calm",
    }),
  });
  expect(panel.getByLabelText("Sentence with furigana")).toHaveValue(
    "猫[ねこ]が 寝[ね]る",
  );
  expect(panel.getByLabelText("Sentence translation")).toHaveValue(
    "The cat sleeps.",
  );
  expect(panel.getByLabelText("Word definition")).toHaveValue("cat");
  fireEvent.change(panel.getByLabelText("Word from sentence"), {
    target: { value: "寝る" },
  });
  expect(panel.getByLabelText("Word definition")).toHaveValue("to sleep");
  expect(panel.getByLabelText("Hiragana")).toHaveValue("ねる");
  expect(panel.getByLabelText("Romaji")).toHaveValue("neru");
  expect(panel.getByLabelText("Part of speech")).toHaveValue("動詞");
  fireEvent.change(panel.getByLabelText("Word definition"), {
    target: { value: "fall asleep" },
  });
  await panel.findByDisplayValue("sleep-only.mp3");
  fireEvent.click(panel.getByRole("button", { name: "Create card" }));
  expect(await panel.findByText(/Note ID: 123/)).toBeInTheDocument();
  expect(createAnkiDeckCard).toHaveBeenCalledWith(10, {
    deck_name: "Japanese",
    model_id: 20,
    model_name: "Custom",
    settings,
    values: {
      ...sleep,
      sentence: "猫が寝る",
      sentence_furigana: "猫[ねこ]が 寝[ね]る",
      translation: "The cat sleeps.",
      definition: "fall asleep",
    },
    audio_filename: "demo.mp3",
    word_audio_filename: "sleep-only.mp3",
  });
});

it("keeps manual fallbacks available and never uses sentence audio for missing word audio", async () => {
  const settings = { Front: "sentence", Clip: "audio", English: "translation" };
  vi.mocked(fetchAnkiConfigs).mockResolvedValueOnce([
    { ...exportConfig, settings },
  ]);
  vi.mocked(createAnkiDeckCard).mockResolvedValue({ note: 123 });
  vi.mocked(prepareAnkiValues).mockRejectedValueOnce(new Error("Offline"));
  const panel = within(await openExport());
  expect(
    await panel.findByText(/Could not prepare Anki fields/),
  ).toBeInTheDocument();
  expect(panel.getByLabelText("Sentence translation")).toHaveValue("");
  fireEvent.change(panel.getByLabelText("Sentence translation"), {
    target: { value: "A cat sleeps." },
  });
  const exportButton = panel.getByRole("button", { name: "Create card" });
  fireEvent.click(exportButton);
  await panel.findByText(/Note ID: 123/);
  const payload = {
    deck_name: "Japanese",
    model_id: 20,
    model_name: "Custom",
    settings,
    values: { sentence: "猫が寝る", translation: "A cat sleeps." },
  };
  expect(createAnkiDeckCard).toHaveBeenNthCalledWith(1, 10, payload);
  expect(panel.getByLabelText("Word audio")).toHaveValue("");
  expect(panel.getByText(/No word recording is available/)).toBeVisible();
});

it("automatically prepares an edited sentence without replacing a manual edit or deliberate blank", async () => {
  vi.mocked(fetchAnkiConfigs).mockResolvedValueOnce([
    {
      ...exportConfig,
      settings: {
        ...exportConfig.settings,
        English: "translation",
        Definition: "definition",
      },
    },
  ]);
  vi.mocked(prepareAnkiValues)
    .mockResolvedValueOnce({
      sentence_furigana: "猫[ねこ]が寝[ね]る",
      translation: "The cat sleeps.",
      selected_word: "猫",
      words: [{ word: "猫", values: { kanji: "猫", definition: "cat" } }],
      values: {
        kanji: "猫",
        definition: "cat",
        translation: "The cat sleeps.",
      },
    })
    .mockResolvedValueOnce({
      sentence_furigana: "犬[いぬ]が寝[ね]る",
      translation: "The dog sleeps.",
      selected_word: "犬",
      words: [{ word: "犬", values: { kanji: "犬", definition: "dog" } }],
      values: {
        kanji: "犬",
        definition: "dog",
        translation: "The dog sleeps.",
      },
    });
  const panel = within(await openExport());
  await panel.findByRole("option", { name: "猫" });
  expect(panel.getByLabelText("Sentence translation")).toHaveValue(
    "The cat sleeps.",
  );
  fireEvent.change(panel.getByLabelText("Sentence translation"), {
    target: { value: "My translation" },
  });
  fireEvent.change(panel.getByLabelText("Word definition"), {
    target: { value: "" },
  });
  fireEvent.change(panel.getByLabelText("Sentence"), {
    target: { value: "犬が寝る" },
  });
  await panel.findByRole("option", { name: "犬" });
  expect(prepareAnkiValues).toHaveBeenLastCalledWith({
    sentence: "犬が寝る",
    word: "猫",
    include_translation: true,
  });
  expect(panel.getByLabelText("Word definition")).toHaveValue("");
  expect(panel.getByLabelText("Sentence translation")).toHaveValue(
    "My translation",
  );
});

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(fetchDefinition).mockResolvedValue([]);
  vi.mocked(fetchSentenceWords).mockResolvedValue(["猫"]);
  vi.mocked(translateSentence).mockResolvedValue("The cat sleeps.");
  vi.mocked(prepareAnkiValues).mockResolvedValue({
    sentence_furigana: "",
    translation: null,
    words: [],
    selected_word: null,
    values: {},
  });
  vi.mocked(fetchLanguages).mockResolvedValue(["Japanese", "English"]);
  Object.defineProperty(HTMLDialogElement.prototype, "showModal", {
    configurable: true,
    value(this: HTMLDialogElement) {
      this.open = true;
    },
  });
  Object.defineProperty(HTMLDialogElement.prototype, "close", {
    configurable: true,
    value(this: HTMLDialogElement) {
      this.open = false;
    },
  });
});

it("updates clone options from the saved profile without refetching", async () => {
  vi.mocked(fetchProfiles).mockResolvedValue([]);
  render(<TTS />);
  await screen.findByRole("option", { name: "English" });
  expect(
    screen.getByRole("button", { name: "Add voice profile" }),
  ).toBeEnabled();
  fireEvent.click(
    await screen.findByRole("button", { name: "Add voice profile" }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Mock save" }));
  expect(
    await screen.findByRole("option", { name: "Yui (ゆい)" }),
  ).toHaveProperty("selected", true);
  expect(screen.getByRole("option", { name: "Calm" })).toHaveProperty(
    "selected",
    true,
  );
  expect(fetchProfiles).toHaveBeenCalledTimes(1);
});

it("opens on the selected voice and mood, then restores focus on close", async () => {
  vi.mocked(fetchProfiles).mockResolvedValue([profile]);
  render(<TTS />);
  await screen.findByRole("option", { name: "Happy" });
  const trigger = screen.getByRole("button", { name: "Edit voice profile" });
  fireEvent.change(screen.getByLabelText("Mood"), {
    target: { value: "Happy" },
  });
  trigger.focus();
  fireEvent.click(trigger);

  const dialog = screen.getByRole("dialog", { name: "Edit Yui" });
  expect(within(dialog).getByText("yui/Happy")).toBeInTheDocument();
  expect(
    within(dialog).getByRole("button", { name: "Close voice profiles" }),
  ).toHaveFocus();
  fireEvent(dialog, new Event("cancel", { cancelable: true }));
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(trigger).toHaveFocus();
  fireEvent.click(trigger);
  fireEvent.click(screen.getByRole("button", { name: "Mock save" }));
  expect(screen.getByRole("option", { name: "Renamed (ゆい)" })).toHaveProperty(
    "selected",
    true,
  );
  expect(
    screen.queryByRole("option", { name: "Yui (ゆい)" }),
  ).not.toBeInTheDocument();
  expect(fetchProfiles).toHaveBeenCalledTimes(1);
});

it("lets an incomplete clone be selected for repair but not used for speech", async () => {
  vi.mocked(fetchProfiles).mockResolvedValue([{ ...profile, name: "" }]);
  render(<TTS />);
  await screen.findByRole("option", { name: /ゆい.*needs names/ });
  expect(
    screen.getByText(/add both an English and a Japanese name/i),
  ).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Clone Voice" })).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "Edit voice profile" }));
  expect(
    within(screen.getByRole("dialog")).getByText("yui/Calm"),
  ).toBeInTheDocument();
});

async function openGenerateVoice() {
  vi.mocked(fetchProfiles).mockResolvedValue([profile]);
  render(<TTS />);
  await screen.findByRole("option", { name: "Happy" });
  expect(
    screen.queryByRole("button", { name: "Suggest voice description" }),
  ).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Generate Voice" }));
  return screen.getByRole("button", { name: "Suggest voice description" });
}

it("copies the formatted reading without editing the text to speak", async () => {
  vi.mocked(fetchProfiles).mockResolvedValue([]);
  vi.mocked(fetchFurigana).mockResolvedValueOnce(
    "テンション 高[たか]くスマホに",
  );
  const writeText = vi.fn().mockResolvedValue(undefined);
  const clipboard = Object.getOwnPropertyDescriptor(navigator, "clipboard");
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: { writeText },
  });
  try {
    render(<TTS />);
    await screen.findByRole("option", { name: "English" });
    const field = screen.getByLabelText("Text to speak:");
    const button = screen.getByRole("button", { name: "Copy with furigana" });
    expect(button).toBeDisabled();
    fireEvent.change(field, { target: { value: " \t　" } });
    expect(button).toBeDisabled();

    const source = "テンション高く\n スマホに　";
    fireEvent.change(field, { target: { value: source } });
    fireEvent.click(button);
    expect(button).toBeDisabled();
    expect(fetchFurigana).toHaveBeenCalledWith(source);
    expect(
      await screen.findByText("Copied with furigana."),
    ).toBeInTheDocument();
    expect(writeText).toHaveBeenCalledWith("テンション 高[たか]くスマホに");
    expect(field).toHaveValue(source);
    expect(button).toBeEnabled();
  } finally {
    if (clipboard) Object.defineProperty(navigator, "clipboard", clipboard);
    else Reflect.deleteProperty(navigator, "clipboard");
  }
});

it("reports a copy failure and keeps the original text", async () => {
  vi.mocked(fetchFurigana).mockRejectedValueOnce(new Error("Network error"));
  await openGenerateVoice();
  const field = screen.getByLabelText("Text to speak:");
  fireEvent.change(field, { target: { value: "高く" } });
  const button = screen.getByRole("button", { name: "Copy with furigana" });
  fireEvent.click(button);

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Could not copy with furigana.",
  );
  expect(field).toHaveValue("高く");
  expect(button).toBeEnabled();
});

it("suggests an editable voice description from the text to speak in Generate Voice only", async () => {
  const description = "An excited, energetic, lively voice.";
  let finish!: (value: string) => void;
  vi.mocked(describeVoice).mockReturnValueOnce(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  const button = await openGenerateVoice();
  expect(button).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Text to speak:"), {
    target: { value: " 日本に行くぞ！ " },
  });
  fireEvent.click(button);

  expect(button).toBeDisabled();
  expect(describeVoice).toHaveBeenCalledWith("日本に行くぞ！", "Japanese");
  await act(async () => finish(description));
  const field = screen.getByLabelText("Voice description:");
  expect(field).toHaveValue(description);
  expect(button).toBeEnabled();
  fireEvent.change(field, { target: { value: "A softer voice." } });
  expect(field).toHaveValue("A softer voice.");
});

it("preserves the current voice description when a suggestion fails", async () => {
  vi.mocked(describeVoice).mockRejectedValueOnce(
    new Error("Could not suggest a voice description"),
  );
  const button = await openGenerateVoice();
  fireEvent.change(screen.getByLabelText("Text to speak:"), {
    target: { value: "日本に行くぞ！" },
  });
  const field = screen.getByLabelText("Voice description:");
  fireEvent.change(field, { target: { value: "My voice description" } });
  fireEvent.click(button);

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Could not suggest a voice description",
  );
  expect(field).toHaveValue("My voice description");
  await waitFor(() => expect(button).toBeEnabled());
});

it("does not overwrite manual edits made while a suggestion is pending", async () => {
  let finish!: (value: string) => void;
  vi.mocked(describeVoice).mockReturnValueOnce(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  const button = await openGenerateVoice();
  fireEvent.change(screen.getByLabelText("Text to speak:"), {
    target: { value: "日本に行くぞ！" },
  });
  fireEvent.click(button);
  const field = screen.getByLabelText("Voice description:");
  fireEvent.change(field, { target: { value: "A voice of my own." } });
  await act(async () => finish("The late suggestion."));

  expect(field).toHaveValue("A voice of my own.");
});

it("discards a pending suggestion when switching back to Voice Clone", async () => {
  let finish!: (value: string) => void;
  vi.mocked(describeVoice).mockReturnValueOnce(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  const suggest = await openGenerateVoice();
  const selector = within(screen.getByRole("group", { name: "Voice mode" }));
  const voiceClone = selector.getByRole("button", { name: "Voice Clone" });
  const generateVoice = selector.getByRole("button", {
    name: "Generate Voice",
  });
  expect(voiceClone).toHaveAttribute("aria-pressed", "false");
  expect(generateVoice).toHaveAttribute("aria-pressed", "true");
  fireEvent.change(screen.getByLabelText("Text to speak:"), {
    target: { value: "日本に行くぞ！" },
  });
  fireEvent.change(screen.getByLabelText("Voice description:"), {
    target: { value: "Keep this description." },
  });
  fireEvent.click(suggest);
  fireEvent.click(generateVoice);
  expect(suggest).toBeDisabled();

  fireEvent.click(voiceClone);
  expect(voiceClone).toHaveAttribute("aria-pressed", "true");
  expect(generateVoice).toHaveAttribute("aria-pressed", "false");
  expect(screen.queryByLabelText("Voice description:")).not.toBeInTheDocument();
  expect(screen.getByLabelText("Mood")).toBeInTheDocument();
  fireEvent.click(generateVoice);
  await act(async () => finish("The late suggestion."));

  expect(screen.getByLabelText("Voice description:")).toHaveValue(
    "Keep this description.",
  );
  expect(
    screen.getByRole("button", { name: "Suggest voice description" }),
  ).toBeEnabled();
});

it("uses the selected language and discards suggestions for a previous language", async () => {
  let finish!: (value: string) => void;
  vi.mocked(describeVoice)
    .mockReturnValueOnce(
      new Promise((resolve) => {
        finish = resolve;
      }),
    )
    .mockResolvedValueOnce("A bright English-speaking voice.");
  const suggest = await openGenerateVoice();
  fireEvent.change(screen.getByLabelText("Text to speak:"), {
    target: { value: "Ready to go?" },
  });
  fireEvent.click(suggest);

  fireEvent.change(screen.getByLabelText("Language:"), {
    target: { value: "English" },
  });
  await act(async () => finish("A late Japanese-speaking voice."));
  expect(screen.getByLabelText("Voice description:")).toHaveValue("");

  fireEvent.click(suggest);
  expect(describeVoice).toHaveBeenLastCalledWith("Ready to go?", "English");
  await waitFor(() => {
    expect(screen.getByLabelText("Voice description:")).toHaveValue(
      "A bright English-speaking voice.",
    );
  });
});
