import { createDomainClient } from "../client";

const llmClient = createDomainClient("llm");

export enum JLPTLevel {
  N5 = "N5",
  N4 = "N4",
  N3 = "N3",
  N2 = "N2",
  N1 = "N1",
}

export enum TutorRegister {
  CASUAL = "casual",
  PROFESSIONAL = "professional",
}

export enum TutorMode {
  EVERYDAY = "everyday",
  VOCABULARY = "vocabulary",
  GRAMMAR = "grammar",
}

export enum ChatRole {
  USER = "user",
  ASSISTANT = "assistant",
}

export interface TutorMessage {
  role: ChatRole;
  content: string;
}

export interface TutorChatPayload {
  partner_name?: string | null;
  messages: TutorMessage[];
  jlpt_level?: JLPTLevel;
  register?: TutorRegister;
  mode?: TutorMode;
  target_item?: string | null;
  known_words?: string[];
  max_tokens?: number;
}

export interface TutorChatResponse {
  response: string;
}

export async function sendTutorChat(
  payload: TutorChatPayload,
): Promise<string> {
  const data = await llmClient.post<TutorChatResponse, TutorChatPayload>(
    "chat",
    payload,
  );
  return data.response;
}

export interface SentenceBreakdown {
  sentence: string;
  reading: string;
  translation: string;
  explanation: string;
}

export interface GrammarNote {
  point: string;
  meaning: string;
  usage: string;
}

export interface ExpressionNote {
  expression: string;
  reading: string;
  meaning: string;
  nuance: string;
}

export interface TutorLessonPayload {
  messages: TutorMessage[];
  jlpt_level?: JLPTLevel;
  register?: TutorRegister;
  mode?: TutorMode;
  target_item?: string | null;
  max_tokens?: number;
}

export interface TutorLessonResponse {
  context: string;
  sentences: SentenceBreakdown[];
  grammar: GrammarNote[];
  expressions: ExpressionNote[];
}

export function explainPartnerReply(
  payload: TutorLessonPayload,
): Promise<TutorLessonResponse> {
  return llmClient.post<TutorLessonResponse, TutorLessonPayload>(
    "explain",
    payload,
  );
}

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

export async function translateSentence(
  text: string,
  signal?: AbortSignal,
): Promise<string> {
  const data = await llmClient.post<{ translation: string }>(
    "translate",
    { text },
    { signal },
  );
  return data.translation;
}

export async function fetchLlmStatus(): Promise<LlmStatus> {
  return llmClient.get<LlmStatus>("status");
}
