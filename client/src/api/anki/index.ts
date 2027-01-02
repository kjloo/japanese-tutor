import { createDomainClient } from "../client";
import type { GenerateSpeechPayload } from "../speech";
import type {
  AnkiConfig,
  AnkiNotePreview,
  AnkiSource,
  CreateAnkiCardPayload,
  PreparedAnkiValues,
} from "../../types/AnkiTypes";

const ankiClient = createDomainClient("anki");

export type AnkiWordAudioVoice = Omit<
  GenerateSpeechPayload,
  "text" | "filename"
>;

export interface SaveAnkiConfigPayload {
  id?: string;
  name: string | null;
  deck_id: number;
  deck_name: string;
  model_id: number;
  model_name: string;
  settings: Record<string, string>;
  source?: AnkiSource;
  is_default?: boolean;
}

export function prepareAnkiValues(payload: {
  sentence?: string;
  word?: string;
  include_translation?: boolean;
  include_word_audio?: boolean;
  word_audio_voice?: AnkiWordAudioVoice;
}): Promise<PreparedAnkiValues> {
  return ankiClient.post("prepare", payload);
}

export async function fetchAnkiDecks(): Promise<Record<string, number>> {
  const data = await ankiClient.get<{ decks?: Record<string, number> }>(
    "decks",
  );
  return data.decks ?? {};
}

export async function fetchAnkiModels(): Promise<Record<string, number>> {
  const data = await ankiClient.get<{ models?: Record<string, number> }>(
    "models",
  );
  return data.models ?? {};
}

export async function fetchAnkiModelFields(modelId: number): Promise<string[]> {
  const data = await ankiClient.get<{ fields?: string[] }>(
    `models/${modelId}/fields`,
  );
  return data.fields ?? [];
}

export async function fetchAnkiConfigFields(
  source?: AnkiSource,
): Promise<string[]> {
  const data = await ankiClient.get<{ fields?: string[] }>(
    "configs/fields",
    source ? { params: { source } } : undefined,
  );
  return data.fields ?? [];
}

export async function fetchAnkiConfigs(
  source?: AnkiSource,
): Promise<AnkiConfig[]> {
  const data = await ankiClient.get<{ configs?: AnkiConfig[] }>(
    "configs",
    source ? { params: { source } } : undefined,
  );
  return data.configs ?? [];
}

export async function fetchAnkiConfig(configId: string): Promise<AnkiConfig> {
  const data = await ankiClient.get<{ config: AnkiConfig }>(
    `configs/${encodeURIComponent(configId)}`,
  );
  return data.config;
}

export async function saveAnkiConfig(
  payload: SaveAnkiConfigPayload,
): Promise<{ message: string; config?: AnkiConfig }> {
  return ankiClient.post<
    { message: string; config?: AnkiConfig },
    SaveAnkiConfigPayload
  >("configs", payload);
}

export async function fetchAnkiDeckCards(deckId: number): Promise<string[]> {
  const data = await ankiClient.get<{ cards?: string[] }>(
    `decks/${deckId}/cards`,
  );
  return data.cards ?? [];
}

export async function createAnkiDeckCard(
  deckId: number,
  payload: CreateAnkiCardPayload,
): Promise<{ note: number }> {
  return ankiClient.post<{ note: number }, CreateAnkiCardPayload>(
    `decks/${deckId}/cards`,
    payload,
  );
}

export async function fetchAnkiDeckNotes(
  deckId: number,
  query: string,
  modelId?: number,
  reading?: string,
): Promise<AnkiNotePreview[]> {
  const data = await ankiClient.get<{ notes: AnkiNotePreview[] }>(
    `decks/${deckId}/notes`,
    {
      params: {
        query,
        ...(modelId !== undefined ? { model_id: modelId } : {}),
        ...(reading ? { reading } : {}),
      },
    },
  );
  return data.notes;
}

export async function updateAnkiDeckCard(
  deckId: number,
  noteId: number,
  payload: CreateAnkiCardPayload,
): Promise<{ note: number; fields: Record<string, string> }> {
  return ankiClient.put(`decks/${deckId}/cards/${noteId}`, payload);
}
