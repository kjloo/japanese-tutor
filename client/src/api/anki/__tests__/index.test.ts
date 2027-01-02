import { afterEach, describe, expect, it, vi } from "vitest";
import { httpClient } from "../../client";
import {
  createAnkiDeckCard,
  fetchAnkiConfig,
  fetchAnkiConfigFields,
  fetchAnkiConfigs,
  fetchAnkiDeckCards,
  fetchAnkiDeckNotes,
  fetchAnkiDecks,
  fetchAnkiModelFields,
  fetchAnkiModels,
  prepareAnkiValues,
  saveAnkiConfig,
  updateAnkiDeckCard,
} from "../index";
import { AnkiConfig, AnkiSource } from "../../../types/AnkiTypes";

const sampleConfig: AnkiConfig = {
  _id: "cfg-1",
  name: "Default",
  deck_id: 10,
  deck_name: "Japanese",
  model_id: 20,
  model_name: "Basic",
  settings: { Front: "word" },
};

describe("api/anki", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("searches a deck and updates only the specified note", async () => {
    const notes = [
      { note_id: 123, model_name: "Basic", fields: { Front: "猫" } },
    ];
    const get = vi
      .spyOn(httpClient, "get")
      .mockResolvedValueOnce({ data: { notes } });
    const put = vi
      .spyOn(httpClient, "put")
      .mockResolvedValueOnce({ data: { note: 123, fields: { Front: "犬" } } });
    expect(await fetchAnkiDeckNotes(10, "猫", 20)).toEqual(notes);
    expect(get).toHaveBeenCalledWith("/api/anki/decks/10/notes", {
      params: { query: "猫", model_id: 20 },
    });
    expect(await updateAnkiDeckCard(10, 123, sampleConfig)).toEqual({
      note: 123,
      fields: { Front: "犬" },
    });
    expect(put).toHaveBeenCalledWith(
      "/api/anki/decks/10/cards/123",
      sampleConfig,
      undefined,
    );
  });

  it("sends the exact reading when looking up a prepared word", async () => {
    const get = vi
      .spyOn(httpClient, "get")
      .mockResolvedValue({ data: { notes: [] } });
    expect(await fetchAnkiDeckNotes(10, "飲む", 20, "のむ")).toEqual([]);
    expect(get).toHaveBeenCalledWith("/api/anki/decks/10/notes", {
      params: { query: "飲む", model_id: 20, reading: "のむ" },
    });
  });

  it("prepares editable fields for a sentence and an exact word", async () => {
    const data = {
      sentence_furigana: "猫[ねこ]がいる",
      translation: null,
      words: [],
      selected_word: "猫",
      values: { kanji: "猫", definition: "cat" },
    };
    const post = vi.spyOn(httpClient, "post").mockResolvedValueOnce({ data });
    const payload = {
      sentence: "猫がいる",
      word: "猫",
      include_translation: false,
    };
    expect(await prepareAnkiValues(payload)).toEqual(data);
    expect(post).toHaveBeenCalledWith("/api/anki/prepare", payload, undefined);
  });

  it("fetches decks, models, fields, configs, and cards via /api/anki/*", async () => {
    const getSpy = vi
      .spyOn(httpClient, "get")
      .mockResolvedValueOnce({ data: { decks: { Japanese: 10 } } })
      .mockResolvedValueOnce({ data: { models: { Basic: 20 } } })
      .mockResolvedValueOnce({ data: { fields: ["Front", "Back"] } })
      .mockResolvedValueOnce({ data: { fields: ["word", "reading"] } })
      .mockResolvedValueOnce({ data: { configs: [sampleConfig] } })
      .mockResolvedValueOnce({ data: { config: sampleConfig } })
      .mockResolvedValueOnce({ data: { cards: ["猫"] } });

    expect(await fetchAnkiDecks()).toEqual({ Japanese: 10 });
    expect(await fetchAnkiModels()).toEqual({ Basic: 20 });
    expect(await fetchAnkiModelFields(20)).toEqual(["Front", "Back"]);
    expect(await fetchAnkiConfigFields()).toEqual(["word", "reading"]);
    expect(await fetchAnkiConfigs()).toEqual([sampleConfig]);
    expect(await fetchAnkiConfig("cfg-1")).toEqual(sampleConfig);
    expect(await fetchAnkiDeckCards(10)).toEqual(["猫"]);

    expect(getSpy.mock.calls.map(([url]) => url)).toEqual([
      "/api/anki/decks",
      "/api/anki/models",
      "/api/anki/models/20/fields",
      "/api/anki/configs/fields",
      "/api/anki/configs",
      "/api/anki/configs/cfg-1",
      "/api/anki/decks/10/cards",
    ]);
  });

  it("posts configs and deck cards via /api/anki/*", async () => {
    const postSpy = vi
      .spyOn(httpClient, "post")
      .mockResolvedValueOnce({ data: { message: "Saved" } })
      .mockResolvedValueOnce({ data: { note: 123 } });

    const payload = {
      name: "Default",
      deck_id: 10,
      deck_name: "Japanese",
      model_id: 20,
      model_name: "Basic",
      settings: { Front: "word" },
    };

    expect(await saveAnkiConfig(payload)).toEqual({ message: "Saved" });
    expect(await createAnkiDeckCard(10, sampleConfig)).toEqual({ note: 123 });

    expect(postSpy).toHaveBeenNthCalledWith(
      1,
      "/api/anki/configs",
      payload,
      undefined,
    );
    expect(postSpy).toHaveBeenNthCalledWith(
      2,
      "/api/anki/decks/10/cards",
      sampleConfig,
      undefined,
    );
  });

  it("filters configs and fields by source and preserves export values", async () => {
    const getSpy = vi
      .spyOn(httpClient, "get")
      .mockResolvedValueOnce({ data: {} })
      .mockResolvedValueOnce({ data: {} });
    const postSpy = vi
      .spyOn(httpClient, "post")
      .mockResolvedValueOnce({ data: { note: 123 } });
    expect(await fetchAnkiConfigs(AnkiSource.TTS)).toEqual([]);
    expect(await fetchAnkiConfigFields(AnkiSource.CHAT)).toEqual([]);
    expect(getSpy).toHaveBeenNthCalledWith(1, "/api/anki/configs", {
      params: { source: "tts" },
    });
    expect(getSpy).toHaveBeenNthCalledWith(2, "/api/anki/configs/fields", {
      params: { source: "chat" },
    });
    const payload = {
      deck_name: "Japanese",
      model_id: 20,
      model_name: "Custom",
      settings: { Expression: "sentence", Clip: "audio" },
      values: { sentence: "猫" },
      audio_filename: "demo.mp3",
    };
    expect(await createAnkiDeckCard(10, payload)).toEqual({ note: 123 });
    expect(postSpy).toHaveBeenCalledWith(
      "/api/anki/decks/10/cards",
      payload,
      undefined,
    );
  });
});
