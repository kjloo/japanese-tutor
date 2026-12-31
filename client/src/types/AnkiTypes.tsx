export enum AnkiSource {
  TTS = "tts",
  MINING = "mining",
  CHAT = "chat",
}

export enum AnkiExportMode {
  CREATE = "create",
  UPDATE = "update",
}

export type AnkiNotePreview = {
  note_id: number;
  model_name: string;
  fields: Record<string, string>;
};

export type AnkiConfig = {
  _id: string;
  name: string;
  deck_id: number;
  deck_name: string;
  model_id: number;
  model_name: string;
  settings: Record<string, string>;
  source?: AnkiSource;
  is_default?: boolean;
};

export type AnkiCardValues = Partial<Record<string, string>>;

export type AnkiWordCandidate = { word: string; values: AnkiCardValues };

export type PreparedAnkiValues = {
  sentence_furigana: string;
  translation: string | null;
  selected_word: string | null;
  words: AnkiWordCandidate[];
  values: AnkiCardValues;
  word_audio_filename?: string | null;
};

export type CreateAnkiCardPayload = Pick<
  AnkiConfig,
  "deck_name" | "model_id" | "model_name" | "settings"
> & {
  values?: AnkiCardValues;
  audio_filename?: string;
  word_audio_filename?: string;
};

export const ankiFieldLabels: Record<string, string> = {
  audio: "Word audio",
  conjugation: "Conjugation",
  definition: "Word definition",
  explanation: "Tutor explanation",
  hiragana: "Hiragana",
  kanji: "Word / Kanji",
  part_of_speech: "Part of speech",
  pitch_accent: "Pitch accent",
  romaji: "Romaji",
  sentence: "Sentence",
  sentence_audio: "Sentence audio",
  sentence_furigana: "Sentence with furigana",
  translation: "Sentence translation",
};
