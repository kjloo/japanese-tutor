import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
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
import styles from "../AnkiExporter.module.css";

vi.mock("../../../api/anki");
vi.mock("../../AnkiCard/AnkiCard", () => ({
  default: ({ onSaved }: { onSaved: (saved: typeof config) => void }) => (
    <button onClick={() => onSaved(config)}>Save another preset</button>
  ),
}));

it("opens with the requested preset and prepares a word without a sentence", async () => {
  Object.defineProperty(HTMLDialogElement.prototype, "showModal", {
    configurable: true,
    value(this: HTMLDialogElement) {
      this.setAttribute("open", "");
    },
  });
  const preferred = {
    ...config,
    _id: "video",
    name: "Video preset",
    is_default: false,
  };
  vi.mocked(fetchAnkiConfigs).mockResolvedValueOnce([config, preferred]);
  vi.mocked(prepareAnkiValues).mockResolvedValueOnce({
    sentence_furigana: "",
    translation: null,
    selected_word: "走る",
    words: [],
    values: { kanji: "走る", definition: "to run" },
  });
  const onOpen = vi.fn();
  render(
    <AnkiExporter
      trigger
      source={AnkiSource.MINING}
      initialConfigId="video"
      initialWord="走る"
      onOpen={onOpen}
    />,
  );

  expect(fetchAnkiConfigs).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Export to Anki" }));
  expect(onOpen).toHaveBeenCalledOnce();
  const heading = screen.getByRole("heading", { name: "Export to Anki" });
  const header = heading.closest("header");
  expect(header).toContainElement(
    screen.getByText(
      "Choose a configuration to set the deck, note type and field mappings.",
    ),
  );
  expect(header?.nextElementSibling).toContainElement(
    screen.getByLabelText("Anki configuration"),
  );
  expect(header?.nextElementSibling).toContainElement(
    screen.getByRole("button", { name: "Manage Anki configurations" }),
  );
  expect(await screen.findByDisplayValue("to run")).toBeInTheDocument();
  expect(screen.getByLabelText("Anki configuration")).toHaveValue("video");
  expect(prepareAnkiValues).toHaveBeenCalledWith({
    sentence: "",
    word: "走る",
    include_translation: false,
  });
});

it("asks the learner to choose when neither the requested preset nor a default exists", async () => {
  vi.mocked(fetchAnkiConfigs).mockResolvedValueOnce([
    { ...config, is_default: false },
  ]);
  render(
    <AnkiExporter
      source={AnkiSource.MINING}
      initialConfigId="deleted"
      initialWord="走る"
    />,
  );
  await screen.findByRole("option", { name: config.name });
  expect(screen.getByLabelText("Anki configuration")).toHaveValue("");
  expect(
    screen.getByRole("option", { name: "Choose an Anki preset" }),
  ).toBeVisible();
  expect(screen.getByRole("button", { name: "Create card" })).toBeDisabled();
});

it.each([false, true])(
  "prepares morphology and drafts independent recordings (updating: %s)",
  async (updating) => {
    const settings = {
      Front: "kanji",
      Inflection: "conjugation",
      Accent: "pitch_accent",
      SentenceAudio: "sentence_audio",
      WordAudio: "audio",
    };
    const wordAudioVoice = {
      mode: "clone" as const,
      lang: "Japanese",
      name: "Yui",
      ref: "Calm",
    };
    vi.mocked(fetchAnkiConfigs).mockResolvedValueOnce([
      { ...config, settings },
    ]);
    vi.mocked(prepareAnkiValues).mockResolvedValueOnce({
      sentence_furigana: "走[はし]った",
      translation: null,
      selected_word: "走る",
      words: [{ word: "走る", values: { kanji: "走る" } }],
      values: {
        kanji: "走る",
        conjugation: "五段-ラ行 (連用形-促音便)",
        pitch_accent: "2",
      },
      word_audio_filename: "generated-word.mp3",
    });
    vi.mocked(createAnkiDeckCard).mockResolvedValueOnce({ note: 123 });
    const existing = {
      Front: "走る",
      Accent: "2",
      Inflection: "Old inflection",
      SentenceAudio: "[sound:old-sentence.mp3]",
      WordAudio: "[sound:old-word.mp3]",
    };
    vi.mocked(fetchAnkiDeckNotes).mockResolvedValueOnce([
      { note_id: 123, model_name: "Custom", fields: existing },
    ]);
    vi.mocked(updateAnkiDeckCard).mockResolvedValueOnce({
      note: 123,
      fields: {
        Inflection: "五段-ラ行 (連用形-促音便)",
        SentenceAudio: "[sound:stored-sentence.mp3]",
      },
    });
    render(
      <AnkiExporter
        source={AnkiSource.TTS}
        sentence="走った"
        audioFilename="sentence.mp3"
        wordAudioVoice={wordAudioVoice}
      />,
    );
    await screen.findByDisplayValue("generated-word.mp3");
    expect(screen.getByLabelText("Audio file")).toHaveValue("sentence.mp3");
    expect(screen.getByLabelText("Conjugation")).toHaveValue(
      "五段-ラ行 (連用形-促音便)",
    );
    expect(screen.getByLabelText("Pitch accent")).toHaveValue("2");
    expect(prepareAnkiValues).toHaveBeenCalledExactlyOnceWith({
      sentence: "走った",
      include_translation: false,
      include_word_audio: true,
      word_audio_voice: wordAudioVoice,
    });
    if (updating) {
      fireEvent.click(screen.getByLabelText("Update existing card"));
      fireEvent.change(await screen.findByLabelText("Existing note"), {
        target: { value: "123" },
      });
      const review = within(
        screen.getByRole("region", { name: "Review changes" }),
      );
      expect(
        review.getByText("New recording: generated-word.mp3"),
      ).toBeVisible();
      fireEvent.click(
        screen.getByRole("button", { name: "Clear draft word audio" }),
      );
      expect(screen.getByLabelText("Word audio")).toHaveValue("");
      expect(screen.getByLabelText("Audio file")).toHaveValue("sentence.mp3");
      expect(
        review.getByRole("switch", { name: "Update WordAudio" }),
      ).toBeDisabled();
      fireEvent.click(screen.getByRole("button", { name: "Update card" }));
      expect(await screen.findByText("Updated Anki note #123")).toBeVisible();
      expect(updateAnkiDeckCard).toHaveBeenCalledExactlyOnceWith(1, 123, {
        deck_name: "Japanese",
        model_id: 2,
        model_name: "Custom",
        settings: {
          Inflection: "conjugation",
          SentenceAudio: "sentence_audio",
        },
        values: { conjugation: "五段-ラ行 (連用形-促音便)" },
        audio_filename: "sentence.mp3",
      });
      return;
    }
    fireEvent.click(screen.getByRole("button", { name: "Create card" }));
    expect(await screen.findByText(/Note ID: 123/)).toBeVisible();
    expect(createAnkiDeckCard).toHaveBeenCalledExactlyOnceWith(1, {
      deck_name: "Japanese",
      model_id: 2,
      model_name: "Custom",
      settings,
      values: {
        kanji: "走る",
        conjugation: "五段-ラ行 (連用形-促音便)",
        pitch_accent: "2",
      },
      audio_filename: "sentence.mp3",
      word_audio_filename: "generated-word.mp3",
    });
  },
);

const config = {
  _id: "one",
  name: "Mining deck",
  deck_name: "Japanese",
  deck_id: 1,
  model_name: "Custom",
  model_id: 2,
  source: AnkiSource.MINING,
  is_default: true,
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
    model_id: 2,
    model_name: "Custom",
    settings: config.settings,
    values: { kanji: "猫", definition: "cat" },
  });
  expect(fetchAnkiDeckNotes).not.toHaveBeenCalled();
  expect(updateAnkiDeckCard).not.toHaveBeenCalled();
});

it("starts on the default preset, but lets the learner choose another without saving it", async () => {
  const primary = {
    ...config,
    _id: "primary",
    name: "Everyday Japanese",
    deck_id: 42,
    is_default: true,
  };
  vi.mocked(fetchAnkiConfigs).mockResolvedValue([
    { ...config, is_default: false },
    primary,
  ]);
  vi.mocked(createAnkiDeckCard).mockResolvedValue({ note: 22 });
  const { unmount } = render(
    <AnkiExporter source={AnkiSource.MINING} initialValues={{ kanji: "猫" }} />,
  );
  await screen.findByRole("option", { name: /Everyday Japanese/ });
  expect(screen.getByLabelText("Anki configuration")).toHaveValue("primary");
  fireEvent.click(screen.getByRole("button", { name: "Create card" }));
  expect(await screen.findByText(/Note ID: 22/)).toBeInTheDocument();
  expect(createAnkiDeckCard).toHaveBeenCalledWith(
    42,
    expect.objectContaining({ values: { kanji: "猫" } }),
  );
  fireEvent.change(screen.getByLabelText("Anki configuration"), {
    target: { value: config._id },
  });
  expect(screen.getByLabelText("Anki configuration")).toHaveValue(config._id);
  unmount();
  render(<AnkiExporter source={AnkiSource.MINING} />);
  await screen.findByRole("option", { name: /Everyday Japanese/ });
  expect(screen.getByLabelText("Anki configuration")).toHaveValue("primary");
});

it("uses the explicitly chosen preset after a settings save and reopening", async () => {
  Object.defineProperty(HTMLDialogElement.prototype, "close", {
    configurable: true,
    value(this: HTMLDialogElement) {
      this.removeAttribute("open");
    },
  });
  const alternate = {
    ...config,
    _id: "two",
    name: "Alternate deck",
    deck_id: 42,
    is_default: false,
  };
  vi.mocked(fetchAnkiConfigs).mockResolvedValue([config, alternate]);
  vi.mocked(createAnkiDeckCard).mockResolvedValue({ note: 22 });
  render(
    <AnkiExporter
      trigger
      source={AnkiSource.MINING}
      initialWord="図書"
      initialValues={{ kanji: "図書", definition: "books" }}
    />,
  );
  fireEvent.click(screen.getByRole("button", { name: "Export to Anki" }));
  await screen.findByRole("option", { name: alternate.name });
  fireEvent.change(screen.getByLabelText("Anki configuration"), {
    target: { value: alternate._id },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Manage Anki configurations" }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Save another preset" }));
  const create = screen.getByRole("button", { name: "Create card" });
  await vi.waitFor(() => expect(create).toBeEnabled());
  expect(screen.getByLabelText("Anki configuration")).toHaveValue(
    alternate._id,
  );
  const close = screen.getByRole("button", { name: "Close Anki Exporter" });
  expect(close.textContent).toBe("×");
  expect(close.firstElementChild).toHaveAttribute("aria-hidden", "true");
  fireEvent.click(close);
  expect(
    screen.queryByRole("dialog", { name: "Anki exporter" }),
  ).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Export to Anki" }));
  fireEvent(
    screen.getByRole("dialog", { name: "Anki exporter" }),
    new Event("close"),
  );
  await screen.findByRole("option", { name: alternate.name });
  expect(screen.getByLabelText("Anki configuration")).toHaveValue(
    alternate._id,
  );
  const reopenedCreate = screen.getByRole("button", { name: "Create card" });
  await waitFor(() => expect(reopenedCreate).toBeEnabled());
  fireEvent.click(reopenedCreate);
  expect(createAnkiDeckCard).toHaveBeenCalledWith(
    42,
    expect.objectContaining({ values: { kanji: "図書", definition: "books" } }),
  );
  expect(await screen.findByText(/Note ID: 22/)).toBeInTheDocument();
});

it("requires choosing a preset before creating or updating without a default", async () => {
  vi.mocked(fetchAnkiConfigs).mockResolvedValue([
    { ...config, is_default: false },
  ]);
  render(
    <AnkiExporter source={AnkiSource.MINING} initialValues={{ kanji: "猫" }} />,
  );
  await screen.findByRole("option", { name: config.name });
  const picker = screen.getByLabelText("Anki configuration");
  expect(picker).toHaveValue("");
  expect(
    screen.getByRole("option", { name: "Choose an Anki preset" }),
  ).toBeVisible();
  expect(screen.getByRole("button", { name: "Create card" })).toBeDisabled();

  fireEvent.click(screen.getByLabelText("Update existing card"));
  expect(screen.getByRole("button", { name: "Update card" })).toBeDisabled();
  expect(fetchAnkiDeckNotes).not.toHaveBeenCalled();

  fireEvent.change(picker, { target: { value: config._id } });
  expect(picker).toHaveValue(config._id);
  expect(screen.getByLabelText("Search notes")).toBeVisible();
});

it.each([
  ["empty", "No configurations"],
  ["error", "Could not load Anki configurations: offline"],
])(
  "does not select a preset when the settings request is %s",
  async (result, message) => {
    if (result === "empty") vi.mocked(fetchAnkiConfigs).mockResolvedValue([]);
    else vi.mocked(fetchAnkiConfigs).mockRejectedValue(new Error("offline"));
    render(<AnkiExporter source={AnkiSource.MINING} />);
    expect(await screen.findByText(message)).toBeVisible();
    expect(screen.getByLabelText("Anki configuration")).toHaveValue("");
    expect(screen.getByRole("button", { name: "Create card" })).toBeDisabled();
  },
);

it("lets long Anki errors wrap without setting the export panel's minimum width", async () => {
  const url =
    "https://anki-connect.internal.example.invalid/remote/ankiconnect-proxy";
  vi.mocked(fetchAnkiConfigs).mockRejectedValueOnce(new Error(url));
  render(<AnkiExporter source={AnkiSource.TTS} onClose={vi.fn()} />);

  const alert = await screen.findByRole("alert");
  const panel = screen.getByRole("region", { name: "Export to Anki" });
  expect(panel).toContainElement(alert);
  expect(alert).toHaveTextContent(url);
  expect(panel).toHaveClass(styles.exportPanel);

  const stylesheet = document.createElement("style");
  stylesheet.textContent = readFileSync(
    resolve(__dirname, "../AnkiExporter.module.css"),
    "utf8",
  );
  document.head.append(stylesheet);
  try {
    const panelRule = Array.from(stylesheet.sheet?.cssRules ?? []).find(
      (rule): rule is CSSStyleRule =>
        rule instanceof CSSStyleRule && rule.selectorText === ".exportPanel",
    );
    expect(panelRule?.style.getPropertyValue("overflow-wrap")).toBe("anywhere");
    expect(panelRule?.style.getPropertyValue("grid-template-columns")).toBe(
      "minmax(0, 1fr)",
    );
  } finally {
    stylesheet.remove();
  }
});

it("allows a populated Mining part of speech to grow when it wraps on mobile", async () => {
  const values = {
    sentence: "布で覆った。",
    kanji: "覆う",
    part_of_speech: "Godan verb with 'u' ending, Transitive verb",
    conjugation: "覆った",
  };
  vi.mocked(fetchAnkiConfigs).mockResolvedValueOnce([
    {
      ...config,
      name: "Japanese vocabulary",
      settings: {
        Sentence: "sentence",
        Kanji: "kanji",
        "Part of Speech": "part_of_speech",
        Conjugation: "conjugation",
      },
    },
  ]);
  vi.mocked(prepareAnkiValues).mockResolvedValueOnce({
    sentence_furigana: "",
    translation: null,
    selected_word: "覆う",
    words: [{ word: "覆う", values }],
    values,
  });
  render(
    <AnkiExporter
      source={AnkiSource.MINING}
      sentence={values.sentence}
      onClose={vi.fn()}
    />,
  );

  const partOfSpeech = await screen.findByDisplayValue(values.part_of_speech);
  expect(partOfSpeech).toHaveAttribute("rows", "1");
  expect(partOfSpeech.closest(`.${styles.draftGrid}`)).not.toBeNull();
  expect(screen.getByLabelText("Word from sentence")).toHaveValue("覆う");
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();

  const stylesheet = document.createElement("style");
  stylesheet.textContent = readFileSync(
    resolve(__dirname, "../AnkiExporter.module.css"),
    "utf8",
  );
  document.head.append(stylesheet);
  try {
    const mobileRules = Array.from(stylesheet.sheet?.cssRules ?? []).find(
      (rule): rule is CSSMediaRule =>
        rule instanceof CSSMediaRule &&
        rule.conditionText === "(max-width: 28rem)",
    );
    const textareaRule = Array.from(mobileRules?.cssRules ?? []).find(
      (rule): rule is CSSStyleRule =>
        rule instanceof CSSStyleRule &&
        rule.selectorText === '.draftGrid textarea[rows="1"]',
    );
    expect(textareaRule?.style.getPropertyValue("field-sizing")).toBe(
      "content",
    );
  } finally {
    stylesheet.remove();
  }
});

it("names a missing mapped field instead of attempting an update", async () => {
  vi.mocked(fetchAnkiDeckNotes).mockResolvedValueOnce([
    { note_id: 123, model_name: "Custom", fields: { Front: "猫", Audio: "" } },
  ]);
  render(
    <AnkiExporter
      source={AnkiSource.MINING}
      initialValues={{ kanji: "猫", definition: "cat" }}
    />,
  );
  await screen.findByRole("option", { name: config.name });
  fireEvent.click(screen.getByLabelText("Update existing card"));
  fireEvent.change(await screen.findByLabelText("Existing note"), {
    target: { value: "123" },
  });
  expect(screen.getByRole("alert")).toHaveTextContent(
    "Mapped fields not found on the selected Anki note: Back",
  );
  expect(screen.getByRole("button", { name: "Update card" })).toBeDisabled();
  expect(updateAnkiDeckCard).not.toHaveBeenCalled();
});

it("requires an explicit note and updates only filled drafts, preserving blank fields and audio", async () => {
  vi.mocked(fetchAnkiDeckNotes).mockResolvedValueOnce([
    {
      note_id: 123,
      model_name: "Custom",
      fields: { Front: "子猫", Back: "Old", Audio: "[sound:keep.mp3]" },
    },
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
  const result = await screen.findByRole("option", { name: /#123/ });
  fireEvent.change(screen.getByLabelText("Existing note"), {
    target: { value: result.getAttribute("value") },
  });
  fireEvent.change(screen.getByLabelText("Word / Kanji"), {
    target: { value: "  " },
  });
  fireEvent.click(screen.getByRole("button", { name: "Clear draft audio" }));
  expect(screen.getByLabelText("Audio file")).toHaveValue("");
  const changes = screen.getByRole("region", { name: "Review changes" });
  expect(changes).toHaveTextContent("Blank and unchanged fields");
  expect(within(changes).queryByRole("checkbox")).not.toBeInTheDocument();
  expect(
    within(changes).getByRole("switch", { name: "Update Back" }),
  ).toBeChecked();
  expect(
    within(changes).getByRole("switch", { name: "Update Front" }),
  ).not.toBeChecked();
  expect(
    within(changes).getByRole("switch", { name: "Update Audio" }),
  ).not.toBeChecked();
  const backSwitch = within(changes).getByRole("switch", {
    name: "Update Back",
  });
  expect(backSwitch).toHaveTextContent(/^Back$/);
  expect(
    within(changes).getByRole("heading", { name: "Back", level: 4 }),
  ).toContainElement(backSwitch);
  expect(within(changes).getByText("Old")).toBeVisible();
  expect(within(changes).getByText("cat")).toBeVisible();
  expect(within(changes).getAllByText("After")).toHaveLength(1);
  expect(within(changes).getAllByText("Blank draft")).toHaveLength(2);
  expect(
    screen.getByRole("heading", { name: /Selected note #123/ }),
  ).toHaveTextContent("子猫");
  fireEvent.click(submit);
  expect(await screen.findByText(/Updated Anki note #123/)).toBeInTheDocument();
  expect(fetchAnkiDeckNotes).toHaveBeenCalledExactlyOnceWith(1, "猫", 2);
  expect(updateAnkiDeckCard).toHaveBeenCalledExactlyOnceWith(1, 123, {
    deck_name: "Japanese",
    model_id: 2,
    model_name: "Custom",
    settings: { Back: "definition" },
    values: { definition: "cat" },
  });
  expect(createAnkiDeckCard).not.toHaveBeenCalled();
});

it("updates only enabled destinations even when they share a draft value", async () => {
  const settings = {
    Back: "definition",
    Gloss: "definition",
    Example: "explanation",
    Audio: "sentence_audio",
  };
  vi.mocked(fetchAnkiConfigs).mockResolvedValueOnce([{ ...config, settings }]);
  const fields = {
    Back: "Old back",
    Gloss: "Old gloss",
    Example: "Keep example",
    Audio: "[sound:keep.mp3]",
  };
  vi.mocked(fetchAnkiDeckNotes).mockResolvedValueOnce([
    { note_id: 123, model_name: config.model_name, fields },
    { note_id: 456, model_name: config.model_name, fields },
  ]);
  vi.mocked(updateAnkiDeckCard)
    .mockRejectedValueOnce(new Error("Anki is offline"))
    .mockResolvedValueOnce({ note: 123, fields: { Back: "A cat" } });
  render(
    <AnkiExporter
      source={AnkiSource.MINING}
      initialWord="猫"
      initialValues={{ definition: "cat", explanation: "  " }}
      audioFilename="demo.mp3"
    />,
  );
  await screen.findByRole("option", { name: config.name });
  expect(screen.queryByRole("switch")).not.toBeInTheDocument();
  fireEvent.click(screen.getByLabelText("Update existing card"));
  const note = await screen.findByLabelText("Existing note");
  fireEvent.change(note, { target: { value: "123" } });
  const back = screen.getByRole("switch", { name: "Update Back" });
  const gloss = screen.getByRole("switch", { name: "Update Gloss" });
  const example = screen.getByRole("switch", { name: "Update Example" });
  const audio = screen.getByRole("switch", { name: "Update Audio" });
  expect(back).toHaveTextContent(/^Back$/);
  expect(gloss).toHaveTextContent(/^Gloss$/);
  expect(example).toHaveTextContent(/^Example$/);
  expect(back).toBeChecked();
  expect(gloss).toBeChecked();
  expect(example).not.toBeChecked();
  expect(example).toBeDisabled();
  expect(audio).toBeChecked();
  const explanation = screen.getByLabelText("Tutor explanation");
  fireEvent.change(explanation, { target: { value: "A draft example" } });
  expect(example).toBeChecked();
  fireEvent.change(explanation, { target: { value: "  " } });
  expect(example).not.toBeChecked();

  gloss.focus();
  fireEvent.click(gloss);
  expect(gloss).toHaveFocus();
  fireEvent.click(audio);
  fireEvent.click(back);
  const review = within(screen.getByRole("region", { name: "Review changes" }));
  expect(review.queryByRole("heading", { level: 4 })).not.toBeInTheDocument();
  expect(review.getAllByText("Keep current value")).toHaveLength(3);
  expect(review.queryByText("After")).not.toBeInTheDocument();
  const submit = screen.getByRole("button", { name: "Update card" });
  expect(submit).toBeDisabled();
  expect(updateAnkiDeckCard).not.toHaveBeenCalled();
  fireEvent.click(back);
  fireEvent.change(screen.getByLabelText("Word definition"), {
    target: { value: "A cat" },
  });
  expect(gloss).not.toBeChecked();
  expect(screen.getByText("Update 1 field on note #123.")).toBeVisible();
  fireEvent.click(submit);
  expect(await screen.findByRole("alert")).toHaveTextContent("Anki is offline");
  expect(gloss).not.toBeChecked();
  expect(audio).not.toBeChecked();
  fireEvent.click(submit);
  expect(await screen.findByText("Updated Anki note #123")).toBeVisible();
  expect(updateAnkiDeckCard).toHaveBeenLastCalledWith(1, 123, {
    deck_name: "Japanese",
    model_id: 2,
    model_name: "Custom",
    settings: { Back: "definition" },
    values: { definition: "A cat" },
  });
  expect(screen.getByLabelText("Audio file")).toHaveValue("demo.mp3");
  expect(submit).toBeDisabled();

  fireEvent.change(note, { target: { value: "456" } });
  expect(screen.getByRole("switch", { name: "Update Gloss" })).toBeChecked();
  expect(screen.getByRole("switch", { name: "Update Audio" })).toBeChecked();
});

it.each([false, true])(
  "compares full saved values before offering an update (changed suffix: %s)",
  async (changed) => {
    const prefix = "猫".repeat(160);
    const current = prefix + " original";
    const draft = changed ? prefix + " edited" : current;
    vi.mocked(fetchAnkiDeckNotes).mockResolvedValueOnce([
      {
        note_id: 123,
        model_name: "Custom",
        fields: { Front: "猫", Back: current },
      },
    ]);
    vi.mocked(updateAnkiDeckCard).mockResolvedValueOnce({
      note: 123,
      fields: { Back: draft },
    });
    render(
      <AnkiExporter
        source={AnkiSource.MINING}
        initialValues={{ kanji: "猫", definition: draft }}
      />,
    );
    await screen.findByRole("option", { name: config.name });
    fireEvent.click(screen.getByLabelText("Update existing card"));
    fireEvent.change(await screen.findByLabelText("Existing note"), {
      target: { value: "123" },
    });
    const review = within(
      screen.getByRole("region", { name: "Review changes" }),
    );
    expect(review.getByRole("switch", { name: "Update Front" })).toBeDisabled();
    const submit = screen.getByRole("button", { name: "Update card" });
    if (changed) {
      expect(review.getByText(current)).toBeVisible();
      expect(review.getByText(draft)).toBeVisible();
      expect(screen.getByText("Update 1 field on note #123.")).toBeVisible();
      fireEvent.click(submit);
      expect(await screen.findByText("Updated Anki note #123")).toBeVisible();
      expect(updateAnkiDeckCard).toHaveBeenCalledExactlyOnceWith(1, 123, {
        deck_name: "Japanese",
        model_id: 2,
        model_name: "Custom",
        settings: { Back: "definition" },
        values: { definition: draft },
      });
    } else {
      expect(review.queryByText("After")).not.toBeInTheDocument();
      expect(
        screen.getByText("No changes to save on note #123."),
      ).toBeVisible();
      expect(submit).toBeDisabled();
      fireEvent.click(submit);
      expect(updateAnkiDeckCard).not.toHaveBeenCalled();
    }
  },
);

it.each(["<br>", "<br/>", "<br />"])(
  "does not mark a saved multiline definition with %s as changed",
  async (lineBreak) => {
    const first = "unusual occurrence (1)";
    const third = "mutation (3)";
    vi.mocked(fetchAnkiDeckNotes).mockResolvedValueOnce([
      {
        note_id: 123,
        model_name: "Custom",
        fields: { Front: "変異", Back: first + lineBreak + third },
      },
    ]);
    render(
      <AnkiExporter
        source={AnkiSource.MINING}
        initialValues={{ kanji: "変異", definition: first + "\n" + third }}
      />,
    );
    await screen.findByRole("option", { name: config.name });
    fireEvent.click(screen.getByLabelText("Update existing card"));
    await screen.findByRole("option", { name: /#123/ });
    fireEvent.change(screen.getByLabelText("Existing note"), {
      target: { value: "123" },
    });
    const submit = screen.getByRole("button", { name: "Update card" });
    expect(screen.getByText("No changes to save on note #123.")).toBeVisible();
    expect(submit).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Word definition"), {
      target: { value: first + "\nmutation (2)" },
    });
    expect(submit).toBeEnabled();
  },
);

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
  vi.mocked(updateAnkiDeckCard)
    .mockRejectedValueOnce(new Error("Anki is offline"))
    .mockResolvedValueOnce({ note: 123, fields: savedFields });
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
  expect(screen.getByLabelText("Audio file")).toHaveValue("demo.mp3");
  expect(updateAnkiDeckCard).not.toHaveBeenCalled();
  expect(
    screen.getByText(oldFields.Audio, { selector: "dd" }),
  ).toBeInTheDocument();
  const changes = screen.getByRole("region", { name: "Review changes" });
  expect(within(changes).getByText(oldFields.Audio)).toBeVisible();
  expect(within(changes).getByText(/New recording: demo.mp3/)).toBeVisible();
  const submit = screen.getByRole("button", { name: "Update card" });
  fireEvent.click(submit);
  expect(await screen.findByRole("alert")).toHaveTextContent("Anki is offline");
  expect(screen.getByLabelText("Audio file")).toHaveValue("demo.mp3");
  fireEvent.click(submit);

  expect(await screen.findByText("Updated Anki note #123")).toBeInTheDocument();
  expect(updateAnkiDeckCard).toHaveBeenLastCalledWith(1, 123, {
    deck_name: "Japanese",
    model_id: 2,
    model_name: "Custom",
    settings: {
      Definition: "definition",
      Example: "sentence",
      Audio: "sentence_audio",
    },
    values: { definition: "A cat", sentence: "猫がいる" },
    audio_filename: "demo.mp3",
  });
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

it("can clear and reattach the recording independently of the selected note", async () => {
  vi.mocked(fetchAnkiDeckNotes).mockResolvedValueOnce([
    { note_id: 123, model_name: "Custom", fields: { Back: "Old", Audio: "" } },
    {
      note_id: 456,
      model_name: "Custom",
      fields: { Back: "Other", Audio: "[sound:keep.mp3]" },
    },
  ]);
  render(<AnkiExporter source={AnkiSource.MINING} audioFilename="new.mp3" />);
  await screen.findByRole("option", { name: config.name });
  fireEvent.click(screen.getByLabelText("Update existing card"));
  fireEvent.click(screen.getByRole("button", { name: "Find notes" }));
  const note = await screen.findByLabelText("Existing note");
  expect(note).toHaveValue("");
  fireEvent.change(note, { target: { value: "123" } });
  const submit = screen.getByRole("button", { name: "Update card" });
  expect(submit).toBeEnabled();
  fireEvent.click(screen.getByRole("button", { name: "Clear draft audio" }));
  fireEvent.change(note, { target: { value: "456" } });
  expect(screen.getByLabelText("Audio file")).toHaveValue("");
  expect(submit).toBeDisabled();
  fireEvent.click(submit);
  fireEvent.click(screen.getByRole("button", { name: "Attach recording" }));
  expect(screen.getByLabelText("Audio file")).toHaveValue("new.mp3");
  expect(screen.getByText("New recording: new.mp3")).toBeVisible();
  expect(submit).toBeEnabled();
  expect(updateAnkiDeckCard).not.toHaveBeenCalled();
});

it("automatically searches the selected deck whenever the Update configuration changes", async () => {
  const alternate = {
    ...config,
    _id: "alternate",
    name: "Review mapping",
    deck_id: 2,
    model_id: 25,
    deck_name: "Japanese::Reading::Review",
  };
  vi.mocked(fetchAnkiConfigs).mockResolvedValueOnce([config, alternate]);
  vi.mocked(fetchAnkiDeckNotes)
    .mockResolvedValueOnce([
      {
        note_id: 123,
        model_name: config.model_name,
        fields: { Front: "猫", Back: "Old" },
      },
    ])
    .mockResolvedValueOnce([
      {
        note_id: 456,
        model_name: config.model_name,
        fields: { Front: "猫", Back: "Different" },
      },
    ]);
  render(
    <AnkiExporter
      source={AnkiSource.TTS}
      initialWord="猫"
      initialValues={{ definition: "cat" }}
    />,
  );
  await screen.findByRole("option", { name: config.name });
  const mapping = screen.getByLabelText("Anki configuration");
  const deck = screen.getByText("Target deck:").parentElement;
  expect(deck).toHaveTextContent(config.deck_name);
  expect(fetchAnkiDeckNotes).not.toHaveBeenCalled();
  fireEvent.click(screen.getByLabelText("Update existing card"));
  const note = await screen.findByLabelText("Existing note");
  expect(note).toHaveValue("");
  expect(screen.getByRole("button", { name: "Update card" })).toBeDisabled();
  fireEvent.change(note, { target: { value: "123" } });
  expect(screen.getByRole("button", { name: "Update card" })).toBeEnabled();
  fireEvent.click(screen.getByRole("switch", { name: "Update Back" }));
  fireEvent.change(mapping, { target: { value: alternate._id } });
  expect(deck).toHaveTextContent(alternate.deck_name);
  expect(
    await screen.findByRole("option", { name: "#456 · 猫" }),
  ).toBeVisible();
  expect(screen.getByLabelText("Existing note")).toHaveValue("");
  expect(screen.getByRole("button", { name: "Update card" })).toBeDisabled();
  expect(fetchAnkiDeckNotes).toHaveBeenCalledTimes(2);
  expect(fetchAnkiDeckNotes).toHaveBeenNthCalledWith(1, 1, "猫", 2);
  expect(fetchAnkiDeckNotes).toHaveBeenNthCalledWith(2, 2, "猫", 25);
  expect(updateAnkiDeckCard).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText("Existing note"), {
    target: { value: "456" },
  });
  expect(screen.getByRole("switch", { name: "Update Back" })).toBeChecked();
});

it.each(["呑む", ""])(
  "updates the definition without replacing a populated key (saved: %s)",
  async (savedKey) => {
    vi.mocked(fetchAnkiDeckNotes).mockResolvedValueOnce([
      {
        note_id: 123,
        model_name: config.model_name,
        fields: { Front: savedKey, Back: "Old", Audio: "" },
      },
    ]);
    const fields: Record<string, string> = { Back: "to drink" };
    if (!savedKey) fields.Front = "飲む";
    vi.mocked(updateAnkiDeckCard).mockResolvedValueOnce({ note: 123, fields });
    render(
      <AnkiExporter
        source={AnkiSource.MINING}
        initialValues={{ kanji: "飲む", definition: "to drink" }}
      />,
    );
    await screen.findByRole("option", { name: config.name });
    fireEvent.click(screen.getByLabelText("Update existing card"));
    fireEvent.change(await screen.findByLabelText("Existing note"), {
      target: { value: "123" },
    });
    const key = screen.getByRole("switch", { name: "Update Front" });
    if (savedKey) {
      expect(key).toBeDisabled();
      expect(screen.getByText("Keep existing vocabulary key")).toBeVisible();
    } else {
      expect(key).toBeChecked();
    }
    fireEvent.click(screen.getByRole("button", { name: "Update card" }));
    expect(await screen.findByText("Updated Anki note #123")).toBeVisible();
    expect(updateAnkiDeckCard).toHaveBeenCalledExactlyOnceWith(1, 123, {
      deck_name: config.deck_name,
      model_id: config.model_id,
      model_name: config.model_name,
      settings: savedKey
        ? { Back: "definition" }
        : { Front: "kanji", Back: "definition" },
      values: savedKey
        ? { definition: "to drink" }
        : { kanji: "飲む", definition: "to drink" },
    });
  },
);

it("shows a scoped Japanese note after its Anki note type is renamed", async () => {
  const currentModelName = "日本語単語";
  vi.mocked(fetchAnkiDeckNotes).mockResolvedValueOnce([
    {
      note_id: 123,
      model_name: currentModelName,
      fields: { Front: "覆[おお]う", Back: "Old", Audio: "" },
    },
  ]);
  vi.mocked(updateAnkiDeckCard).mockResolvedValueOnce({
    note: 123,
    fields: { Back: "to cover" },
  });
  render(
    <AnkiExporter
      source={AnkiSource.MINING}
      initialWord="覆う"
      initialValues={{ definition: "to cover" }}
    />,
  );
  await screen.findByRole("option", { name: config.name });
  fireEvent.click(screen.getByLabelText("Update existing card"));

  const notes = await screen.findByLabelText("Existing note");
  expect(
    within(notes).getByRole("option", { name: "#123 · 覆[おお]う" }),
  ).toBeVisible();
  expect(notes).toHaveValue("");
  expect(fetchAnkiDeckNotes).toHaveBeenCalledExactlyOnceWith(
    config.deck_id,
    "覆う",
    config.model_id,
  );
  fireEvent.change(notes, { target: { value: "123" } });
  fireEvent.click(screen.getByRole("button", { name: "Update card" }));

  expect(await screen.findByText("Updated Anki note #123")).toBeVisible();
  expect(updateAnkiDeckCard).toHaveBeenCalledExactlyOnceWith(
    config.deck_id,
    123,
    {
      deck_name: config.deck_name,
      model_id: config.model_id,
      model_name: currentModelName,
      settings: { Back: "definition" },
      values: { definition: "to cover" },
    },
  );
});

it("waits for the base vocabulary before searching and follows the next word choice", async () => {
  let finishPreparation!: (
    result: Awaited<ReturnType<typeof prepareAnkiValues>>,
  ) => void;
  vi.mocked(prepareAnkiValues).mockImplementationOnce(
    () => new Promise((resolve) => (finishPreparation = resolve)),
  );
  vi.mocked(fetchAnkiDeckNotes).mockResolvedValue([]);
  render(
    <AnkiExporter
      source={AnkiSource.MINING}
      sentence="水を飲んだ。"
      initialWord="飲んだ"
    />,
  );
  await screen.findByRole("option", { name: config.name });
  fireEvent.click(screen.getByLabelText("Update existing card"));
  expect(fetchAnkiDeckNotes).not.toHaveBeenCalled();
  expect(screen.getByRole("button", { name: "Find notes" })).toBeDisabled();

  finishPreparation({
    sentence_furigana: "",
    translation: null,
    selected_word: "飲む",
    words: [
      { word: "水", values: { kanji: "水", hiragana: "みず" } },
      { word: "飲む", values: { kanji: "飲む", hiragana: "のむ" } },
    ],
    values: { kanji: "飲む", hiragana: "のむ" },
  });
  expect(await screen.findByText("No matching notes.")).toBeVisible();
  expect(screen.getByLabelText("Search notes")).toHaveValue("飲む");
  expect(fetchAnkiDeckNotes).toHaveBeenCalledExactlyOnceWith(
    1,
    "飲む",
    2,
    "のむ",
  );

  fireEvent.change(screen.getByLabelText("Search notes"), {
    target: { value: "manual query" },
  });
  fireEvent.change(screen.getByLabelText("Word from sentence"), {
    target: { value: "水" },
  });
  expect(screen.getByLabelText("Search notes")).toHaveValue("水");
  expect(fetchAnkiDeckNotes).toHaveBeenNthCalledWith(2, 1, "水", 2, "みず");
});

it("exports normalized word fields and uses the same base word after a duplicate", async () => {
  vi.mocked(fetchAnkiConfigs).mockResolvedValueOnce([
    {
      ...config,
      settings: {
        ...config.settings,
        Reading: "hiragana",
        Sentence: "sentence",
        Conjugation: "conjugation",
        WordAudio: "audio",
      },
    },
  ]);
  const values = {
    kanji: "飲む",
    hiragana: "のむ",
    definition: "to drink",
    sentence: "水を飲んだ。",
    conjugation: "飲んだ",
  };
  vi.mocked(prepareAnkiValues).mockResolvedValueOnce({
    sentence_furigana: "",
    translation: null,
    selected_word: "飲む",
    words: [{ word: "飲む", values }],
    word_audio_filename: "anki-word-飲む.mp3",
    values,
  });
  vi.mocked(createAnkiDeckCard).mockRejectedValueOnce(
    new ApiError("Duplicate", { status: 409 }),
  );
  vi.mocked(fetchAnkiDeckNotes).mockResolvedValueOnce([]);
  render(
    <AnkiExporter
      source={AnkiSource.TTS}
      sentence={values.sentence}
      initialWord="飲んだ"
      initialValues={{
        kanji: "飲んだ",
        hiragana: "のんだ",
        definition: "drank",
      }}
      audioFilename="sentence.mp3"
    />,
  );
  await waitFor(() =>
    expect(screen.getByLabelText("Word / Kanji")).toHaveValue("飲む"),
  );
  fireEvent.click(screen.getByRole("button", { name: "Create card" }));
  expect(createAnkiDeckCard).toHaveBeenCalledWith(
    1,
    expect.objectContaining({
      values,
      audio_filename: "sentence.mp3",
      word_audio_filename: "anki-word-飲む.mp3",
    }),
  );
  fireEvent.click(
    await screen.findByRole("button", {
      name: "Find matching card to update",
    }),
  );
  expect(screen.getByLabelText("Search notes")).toHaveValue("飲む");
  expect(fetchAnkiDeckNotes).toHaveBeenCalledExactlyOnceWith(
    1,
    "飲む",
    2,
    "のむ",
  );
});

it("keeps the selected note and skipped fields when a revised sentence prepares the same word", async () => {
  vi.mocked(fetchAnkiConfigs).mockResolvedValueOnce([
    { ...config, settings: { ...config.settings, Sentence: "sentence" } },
  ]);
  const values = { kanji: "飲む", hiragana: "のむ", definition: "to drink" };
  vi.mocked(prepareAnkiValues).mockResolvedValue({
    sentence_furigana: "",
    translation: null,
    selected_word: "飲む",
    words: [{ word: "飲む", values }],
    values,
  });
  vi.mocked(fetchAnkiDeckNotes).mockResolvedValueOnce([
    {
      note_id: 123,
      model_name: config.model_name,
      fields: { Front: "飲[の]む", Back: "drink", Sentence: "水を飲む。" },
    },
  ]);
  render(
    <AnkiExporter
      source={AnkiSource.MINING}
      sentence="水を飲んだ。"
      initialWord="飲んだ"
    />,
  );
  await screen.findByDisplayValue("to drink");
  fireEvent.click(screen.getByLabelText("Update existing card"));
  fireEvent.change(await screen.findByLabelText("Existing note"), {
    target: { value: "123" },
  });
  fireEvent.click(screen.getByRole("switch", { name: "Update Back" }));
  fireEvent.change(screen.getByRole("textbox", { name: "Sentence" }), {
    target: { value: "今日、水を飲んだ。" },
  });
  expect(screen.getByLabelText("Existing note")).toHaveValue("123");
  await waitFor(() => expect(prepareAnkiValues).toHaveBeenCalledTimes(2));
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Update card" })).toBeEnabled(),
  );
  expect(fetchAnkiDeckNotes).toHaveBeenCalledTimes(1);
  expect(screen.getByLabelText("Existing note")).toHaveValue("123");
  expect(screen.getByRole("switch", { name: "Update Back" })).not.toBeChecked();
});

it("leaves lookup manual when the supplied vocabulary cannot be prepared", async () => {
  vi.mocked(prepareAnkiValues).mockRejectedValueOnce(new Error("offline"));
  vi.mocked(fetchAnkiDeckNotes).mockResolvedValueOnce([]);
  render(<AnkiExporter source={AnkiSource.MINING} initialWord="飲んだ" />);
  expect(
    await screen.findByText(/Could not prepare Anki fields/),
  ).toBeVisible();
  fireEvent.click(screen.getByLabelText("Update existing card"));
  const search = screen.getByLabelText("Search notes");
  expect(search).toHaveValue("");
  expect(fetchAnkiDeckNotes).not.toHaveBeenCalled();

  fireEvent.change(search, { target: { value: "飲む" } });
  fireEvent.click(screen.getByRole("button", { name: "Find notes" }));
  expect(await screen.findByText("No matching notes.")).toBeVisible();
  expect(fetchAnkiDeckNotes).toHaveBeenCalledExactlyOnceWith(1, "飲む", 2);
});

it("reports empty and failed note searches without enabling update", async () => {
  vi.mocked(fetchAnkiDeckNotes)
    .mockResolvedValueOnce([])
    .mockRejectedValueOnce(new Error("Anki is offline"));
  render(<AnkiExporter source={AnkiSource.CHAT} initialWord="猫" />);
  await screen.findByRole("option", { name: config.name });
  expect(fetchAnkiConfigs).toHaveBeenCalledExactlyOnceWith(AnkiSource.CHAT);
  fireEvent.click(screen.getByLabelText("Update existing card"));
  const find = screen.getByRole("button", { name: "Find notes" });
  expect(await screen.findByText("No matching notes.")).toBeInTheDocument();
  fireEvent.click(find);
  expect(await screen.findByRole("alert")).toHaveTextContent("Anki is offline");
  expect(fetchAnkiDeckNotes).toHaveBeenCalledTimes(2);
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
    expect(fetchAnkiDeckNotes).toHaveBeenCalledExactlyOnceWith(1, "犬", 2);
    expect(screen.getByRole("button", { name: "Update card" })).toBeDisabled();
    expect(updateAnkiDeckCard).not.toHaveBeenCalled();
  },
);
