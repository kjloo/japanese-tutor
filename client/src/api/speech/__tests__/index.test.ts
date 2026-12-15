import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import axios from "axios";
import { ApiError, httpClient } from "../../client";
import {
  fetchCharacters,
  fetchLanguages,
  fetchSpeechStatus,
  generateSpeech,
  previewVoiceSample,
  saveVoiceSample,
} from "../index";

describe("api/speech", () => {
  const mockObjectUrl = "blob:http://localhost/fake-audio";

  beforeEach(() => {
    globalThis.URL.createObjectURL = vi.fn().mockReturnValue(mockObjectUrl);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("sends multipart sample updates and requests WAV previews as blobs", async () => {
    const form = new FormData();
    form.set("recipe", '{"gain_db":-6}');
    const put = vi
      .spyOn(httpClient, "put")
      .mockResolvedValueOnce({ data: { id: "voice" } });
    const wav = new Blob(["audio"], { type: "audio/wav" });
    const post = vi
      .spyOn(httpClient, "post")
      .mockResolvedValueOnce({ data: wav });
    await expect(saveVoiceSample("voice", "sample", form)).resolves.toEqual({
      id: "voice",
    });
    expect(put).toHaveBeenCalledWith(
      "/api/speech/profiles/voice/samples/sample",
      form,
      undefined,
    );
    await expect(previewVoiceSample("voice", "sample", form)).resolves.toBe(
      wav,
    );
    expect(post).toHaveBeenCalledWith(
      "/api/speech/profiles/voice/samples/sample/preview",
      form,
      { responseType: "blob" },
    );
  });

  it("fetches languages from /api/speech/languages and falls back to [] on error", async () => {
    const getSpy = vi
      .spyOn(httpClient, "get")
      .mockResolvedValueOnce({ data: { languages: ["Japanese", "English"] } })
      .mockRejectedValueOnce(new Error("ECONNREFUSED"));

    expect(await fetchLanguages()).toEqual(["Japanese", "English"]);
    expect(getSpy).toHaveBeenCalledWith("/api/speech/languages", undefined);
    expect(await fetchLanguages()).toEqual([]);
  });

  it("fetches characters from /api/speech/characters and falls back to [] on error", async () => {
    const characters = [{ name: "Fiora", refs: ["normal", "happy"] }];
    const getSpy = vi
      .spyOn(httpClient, "get")
      .mockResolvedValueOnce({ data: { characters } })
      .mockRejectedValueOnce(new Error("HTTP 500"));

    expect(await fetchCharacters()).toEqual(characters);
    expect(getSpy).toHaveBeenCalledWith("/api/speech/characters", undefined);
    expect(await fetchCharacters()).toEqual([]);
  });

  it("fetches status from /api/speech/status", async () => {
    const getSpy = vi
      .spyOn(httpClient, "get")
      .mockResolvedValueOnce({ data: { provider: "mlx", available: true } });

    expect(await fetchSpeechStatus()).toEqual({
      provider: "mlx",
      available: true,
    });
    expect(getSpy).toHaveBeenCalledWith("/api/speech/status", undefined);
  });

  it("posts to /api/speech/generate and fetches the generated MP3 blob", async () => {
    const mockFilepath = "/api/speech/output/Fiora_test_01.mp3";
    const mockBlob = new Blob(["audio"], { type: "audio/mpeg" });

    const postSpy = vi.spyOn(httpClient, "post").mockResolvedValueOnce({
      data: { filepath: mockFilepath, filename: "Fiora_test_01.mp3" },
    });
    const getSpy = vi
      .spyOn(httpClient, "get")
      .mockResolvedValueOnce({ data: mockBlob });

    const result = await generateSpeech({
      mode: "clone",
      text: "Hello",
      lang: "English",
      filename: "test",
      name: "Fiora",
      ref: "normal",
    });

    expect(postSpy).toHaveBeenCalledWith(
      "/api/speech/generate",
      {
        mode: "clone",
        text: "Hello",
        lang: "English",
        filename: "test",
        name: "Fiora",
        ref: "normal",
      },
      undefined,
    );
    expect(getSpy).toHaveBeenCalledWith(mockFilepath, { responseType: "blob" });
    expect(result).toEqual({
      url: mockObjectUrl,
      filename: "Fiora_test_01.mp3",
    });
  });

  it("throws ApiError with server message when speech generation fails", async () => {
    vi.spyOn(axios, "isAxiosError").mockReturnValue(true);
    const axiosError = Object.assign(new Error("Request failed"), {
      isAxiosError: true,
      response: { status: 400, data: { error: "Missing required fields" } },
    });
    vi.spyOn(httpClient, "post").mockRejectedValueOnce(axiosError);

    await expect(
      generateSpeech({
        mode: "generate",
        text: "",
        lang: "English",
        filename: "bad",
      }),
    ).rejects.toThrow(ApiError);
  });
});
