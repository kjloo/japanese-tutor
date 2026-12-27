import { afterEach, describe, expect, it, vi } from "vitest";
import { httpClient } from "../../client";
import {
  fetchLlmStatus,
  generateLlmResponse,
  describeVoice,
  sendTutorChat,
  ChatRole,
} from "../index";

describe("api/llm", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("posts prompt to /api/llm/generate and returns response text", async () => {
    const postSpy = vi
      .spyOn(httpClient, "post")
      .mockResolvedValueOnce({ data: { response: "こんにちは" } });

    const text = await generateLlmResponse({
      prompt: "Hello",
      system_prompt: "You are a helpful assistant.",
      max_tokens: 1000,
    });

    expect(text).toBe("こんにちは");
    expect(postSpy).toHaveBeenCalledWith(
      "/api/llm/generate",
      {
        prompt: "Hello",
        system_prompt: "You are a helpful assistant.",
        max_tokens: 1000,
      },
      undefined,
    );
  });

  it("fetches status from /api/llm/status", async () => {
    const status = {
      provider: "ollama",
      available: true,
      config: { temperature: 0.7, max_tokens: 512, timeout: 120 },
    };
    const getSpy = vi
      .spyOn(httpClient, "get")
      .mockResolvedValueOnce({ data: status });

    expect(await fetchLlmStatus()).toEqual(status);
    expect(getSpy).toHaveBeenCalledWith("/api/llm/status", undefined);
  });

  it("posts tutor messages to /api/llm/chat and returns the reply", async () => {
    const postSpy = vi
      .spyOn(httpClient, "post")
      .mockResolvedValueOnce({ data: { response: "こんにちは" } });
    const payload = { messages: [{ role: ChatRole.USER, content: "Hello" }] };

    expect(await sendTutorChat(payload)).toBe("こんにちは");
    expect(postSpy).toHaveBeenCalledWith("/api/llm/chat", payload, undefined);
  });

  it("posts the text to speak and returns the suggested voice description", async () => {
    const postSpy = vi.spyOn(httpClient, "post").mockResolvedValueOnce({
      data: { description: "A bright, lively voice." },
    });

    expect(await describeVoice("日本に行くぞ！")).toBe(
      "A bright, lively voice.",
    );
    expect(postSpy).toHaveBeenCalledWith(
      "/api/llm/describe",
      { text: "日本に行くぞ！" },
      undefined,
    );
  });

  it("includes the spoken language when provided", async () => {
    const postSpy = vi.spyOn(httpClient, "post").mockResolvedValueOnce({
      data: { description: "A bright, lively voice." },
    });

    await describeVoice("Ready to go?", "English");

    expect(postSpy).toHaveBeenCalledWith(
      "/api/llm/describe",
      { text: "Ready to go?", language: "English" },
      undefined,
    );
  });
});
