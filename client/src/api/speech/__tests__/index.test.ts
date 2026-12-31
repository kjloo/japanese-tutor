import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import axios from "axios";
import { ApiError, httpClient } from "../../client";
import {
  fetchDefinition,
  fetchFurigana,
  createSessionVoice,
  fetchProfiles,
  fetchLanguages,
  fetchSpeechStatus,
  generateSpeech,
  transcribeSpeech,
  previewVoiceMood,
  renameVoiceProfile,
  uploadVoiceProfileAvatar,
  deleteVoiceProfileAvatar,
  voiceProfileAvatarUrl,
  fetchLearnerAvatarStatus,
  uploadLearnerAvatar,
  deleteLearnerAvatar,
  learnerAvatarUrl,
  saveVoiceMood,
} from "../index";

describe("api/speech", () => {
  const mockObjectUrl = "blob:http://localhost/fake-audio";

  beforeEach(() => {
    globalThis.URL.createObjectURL = vi.fn().mockReturnValue(mockObjectUrl);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("looks up a word through the speech dictionary endpoint", async () => {
    const definitions = ["cat", "feline"];
    const get = vi
      .spyOn(httpClient, "get")
      .mockResolvedValueOnce({ data: { definition: "cat", definitions } });
    await expect(fetchDefinition("猫")).resolves.toEqual(definitions);
    expect(get).toHaveBeenCalledWith("/api/speech/definition", {
      params: { word: "猫" },
    });
  });

  it("creates a generated session voice with the selected description", async () => {
    const voice = { session_voice_id: "voice-id", transcript: "こんにちは。" };
    const post = vi
      .spyOn(httpClient, "post")
      .mockResolvedValueOnce({ data: voice });
    await expect(createSessionVoice("A calm voice")).resolves.toEqual(voice);
    expect(post).toHaveBeenCalledWith(
      "/api/speech/session-voice",
      { instruct: "A calm voice" },
      undefined,
    );
  });

  it("posts the original text to the furigana endpoint and returns the formatted text", async () => {
    const post = vi.spyOn(httpClient, "post").mockResolvedValueOnce({
      data: { text: "高[たか]く" },
    });
    await expect(fetchFurigana(" 高く ")).resolves.toBe("高[たか]く");
    expect(post).toHaveBeenCalledWith(
      "/api/speech/furigana",
      { text: " 高く " },
      undefined,
    );
  });

  it("sends multipart voiceMood updates and requests WAV previews as blobs", async () => {
    const form = new FormData();
    form.set("recipe", '{"gain_db":-6}');
    const put = vi
      .spyOn(httpClient, "put")
      .mockResolvedValueOnce({ data: { id: "voice" } });
    const wav = new Blob(["audio"], { type: "audio/wav" });
    const post = vi
      .spyOn(httpClient, "post")
      .mockResolvedValueOnce({ data: wav });
    await expect(saveVoiceMood("voice", "voiceMood", form)).resolves.toEqual({
      id: "voice",
    });
    expect(put).toHaveBeenCalledWith(
      "/api/speech/profiles/voice/moods/voiceMood",
      form,
      undefined,
    );
    await expect(previewVoiceMood("voice", "voiceMood", form)).resolves.toBe(
      wav,
    );
    expect(post).toHaveBeenCalledWith(
      "/api/speech/profiles/voice/moods/voiceMood/preview",
      form,
      { responseType: "blob" },
    );
  });

  it("sends both names when renaming a profile", async () => {
    const put = vi.spyOn(httpClient, "put").mockResolvedValue({ data: {} });
    await renameVoiceProfile("profile", "Yui", "ゆい");
    expect(put.mock.calls.map(([, body]) => body)).toEqual([
      { name: "Yui", japanese_name: "ゆい" },
    ]);
  });

  it("uses the local learner and clone avatar endpoints", async () => {
    const put = vi.spyOn(httpClient, "put").mockResolvedValue({ data: {} });
    const remove = vi
      .spyOn(httpClient, "delete")
      .mockResolvedValue({ data: undefined });
    vi.spyOn(httpClient, "get").mockResolvedValue({
      data: { has_avatar: false },
    });
    const file = new File(["image"], "avatar.png", { type: "image/png" });

    await uploadVoiceProfileAvatar("profile/name", file);
    await uploadLearnerAvatar(file);
    expect(
      put.mock.calls.map(([url, body]) => [
        url,
        (body as FormData).get("file"),
      ]),
    ).toEqual([
      ["/api/speech/profiles/profile%2Fname/avatar", file],
      ["/api/speech/learner/avatar", file],
    ]);
    expect(voiceProfileAvatarUrl("profile/name")).toBe(
      "/api/speech/profiles/profile%2Fname/avatar",
    );
    expect(learnerAvatarUrl(1)).toBe("/api/speech/learner/avatar?revision=1");
    await expect(fetchLearnerAvatarStatus()).resolves.toEqual({
      has_avatar: false,
    });
    await deleteVoiceProfileAvatar("profile/name");
    await deleteLearnerAvatar();
    expect(remove.mock.calls.map(([url]) => url)).toEqual([
      "/api/speech/profiles/profile%2Fname/avatar",
      "/api/speech/learner/avatar",
    ]);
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

  it("fetches voice profiles and surfaces request errors", async () => {
    const profiles = [{ id: "profile", name: "Fiora", moods: [] }];
    const getSpy = vi
      .spyOn(httpClient, "get")
      .mockResolvedValueOnce({ data: profiles })
      .mockRejectedValueOnce(new Error("HTTP 500"));

    expect(await fetchProfiles()).toEqual(profiles);
    expect(getSpy).toHaveBeenCalledWith("/api/speech/profiles", undefined);
    await expect(fetchProfiles()).rejects.toThrow("HTTP 500");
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

  it("uploads a recording as multipart audio in its own format", async () => {
    const post = vi
      .spyOn(httpClient, "post")
      .mockResolvedValueOnce({ data: { text: "こんにちは" } });

    const result = await transcribeSpeech(
      new Blob(["x"], { type: "audio/mp4" }),
    );

    expect(result.text).toBe("こんにちは");
    const [url, form] = post.mock.calls[0];
    expect(url).toBe("/api/speech/transcribe");
    const audio = (form as FormData).get("audio") as File;
    expect(audio.name).toBe("recording.mp4");
    expect(audio.type).toBe("audio/mp4");
  });
});
