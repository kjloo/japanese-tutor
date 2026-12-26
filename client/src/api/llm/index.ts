import { createDomainClient } from "../client";

const llmClient = createDomainClient("llm");

export interface GenerateLlmPayload {
  prompt: string;
  system_prompt?: string;
  max_tokens?: number;
}

export interface GenerateLlmResponse {
  response: string;
}

export interface LlmStatus {
  provider: string;
  available: boolean;
  config: {
    temperature: number;
    max_tokens: number;
    timeout: number;
  };
}

export async function generateLlmResponse(
  payload: GenerateLlmPayload,
): Promise<string> {
  const data = await llmClient.post<GenerateLlmResponse, GenerateLlmPayload>(
    "generate",
    payload,
  );
  return data.response || "No response received";
}

export async function describeVoice(
  text: string,
  language?: string,
): Promise<string> {
  const data = await llmClient.post<
    { description: string },
    { text: string; language?: string }
  >("describe", language === undefined ? { text } : { text, language });
  return data.description;
}

export async function fetchLlmStatus(): Promise<LlmStatus> {
  return llmClient.get<LlmStatus>("status");
}
