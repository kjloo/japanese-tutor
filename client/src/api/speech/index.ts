import { ApiError, createDomainClient, fetchBlob } from "../client";

const speechClient = createDomainClient("speech");

export interface TimeRange {
  start: number;
  end: number;
}

export interface AudioRecipe {
  start: number;
  end: number | null;
  cuts: TimeRange[];
  gain_db: number;
}

export const EMPTY_RECIPE: AudioRecipe = {
  start: 0,
  end: null,
  cuts: [],
  gain_db: 0,
};

export interface VoiceMood {
  id: string;
  mood: string;
  transcript: string;
  recipe: AudioRecipe;
}

export interface VoiceProfile {
  id: string;
  name: string;
  japanese_name?: string;
  has_avatar?: boolean;
  moods: VoiceMood[];
}

interface LearnerAvatarStatus {
  has_avatar: boolean;
}

const learnerAvatarPath = "learner/avatar";

function profileAvatarPath(id: string): string {
  return `profiles/${encodeURIComponent(id)}/avatar`;
}

function avatarUrl(path: string, revision?: number): string {
  return speechClient.url(path + (revision ? `?revision=${revision}` : ""));
}

function avatarForm(file: File): FormData {
  const form = new FormData();
  form.set("file", file);
  return form;
}

export function voiceProfileAvatarUrl(id: string, revision?: number): string {
  return avatarUrl(profileAvatarPath(id), revision);
}

export function uploadVoiceProfileAvatar(
  id: string,
  file: File,
): Promise<VoiceProfile> {
  return speechClient.put(profileAvatarPath(id), avatarForm(file));
}

export function deleteVoiceProfileAvatar(id: string): Promise<void> {
  return speechClient.delete(profileAvatarPath(id));
}

export function learnerAvatarUrl(revision?: number): string {
  return avatarUrl(learnerAvatarPath, revision);
}

export function fetchLearnerAvatarStatus(): Promise<LearnerAvatarStatus> {
  return speechClient.get(`${learnerAvatarPath}/status`);
}

export function uploadLearnerAvatar(file: File): Promise<LearnerAvatarStatus> {
  return speechClient.put(learnerAvatarPath, avatarForm(file));
}

export function deleteLearnerAvatar(): Promise<void> {
  return speechClient.delete(learnerAvatarPath);
}

function moodPath(profile: string, voiceMood?: string): string {
  return `profiles/${encodeURIComponent(profile)}/moods${voiceMood ? `/${encodeURIComponent(voiceMood)}` : ""}`;
}

export function fetchProfiles(): Promise<VoiceProfile[]> {
  return speechClient.get("profiles");
}

export function saveVoiceProfile(form: FormData): Promise<VoiceProfile> {
  return speechClient.post("profiles", form);
}

export function renameVoiceProfile(
  id: string,
  name: string,
  japaneseName: string,
): Promise<VoiceProfile> {
  return speechClient.put(`profiles/${encodeURIComponent(id)}`, {
    name,
    japanese_name: japaneseName,
  });
}

export function saveVoiceMood(
  profile: string,
  voiceMood: string,
  form: FormData,
): Promise<VoiceProfile> {
  const path = moodPath(profile, voiceMood);
  return voiceMood
    ? speechClient.put(path, form)
    : speechClient.post(path, form);
}

export function voiceMoodAudio(profile: string, voiceMood: string): string {
  return `${speechClient.url(moodPath(profile, voiceMood) + "/audio")}?original=true`;
}

export function previewVoiceMood(
  profile: string,
  voiceMood: string,
  form: FormData,
  signal?: AbortSignal,
): Promise<Blob> {
  return speechClient.post<Blob>(
    voiceMood ? moodPath(profile, voiceMood) + "/preview" : "profiles/preview",
    form,
    { responseType: "blob", ...(signal ? { signal } : {}) },
  );
}

export enum TTSMode {
  CLONE = "clone",
  GENERATE = "generate",
}

export function createSessionVoice(instruct: string): Promise<{
  session_voice_id: string;
  transcript: string;
}> {
  return speechClient.post("session-voice", { instruct });
}

export interface GenerateSpeechPayload {
  mode: "clone" | "generate";
  text: string;
  lang: string;
  filename: string;
  name?: string;
  ref?: string;
  instruct?: string;
  session_voice_id?: string;
  temperature?: number;
  top_k?: number;
  top_p?: number;
  repetition_penalty?: number;
  max_tokens?: number;
}

export interface GenerateSpeechResult {
  url: string;
  filename: string;
}

export interface SpeechStatus {
  provider: string;
  available: boolean;
  model?: string;
}

interface GenerateSpeechApiResponse {
  filepath?: string;
  filename?: string;
  mode?: string;
}

export interface Transcription {
  text: string;
  language: string;
  duration: number;
  latency_ms: number;
  provider: string;
  model: string;
}

export function transcribeSpeech(audio: Blob): Promise<Transcription> {
  const extension = audio.type.split(";")[0].split("/")[1] || "webm";
  const form = new FormData();
  form.append("audio", audio, `recording.${extension}`);
  return speechClient.post("transcribe", form);
}

export async function fetchLanguages(): Promise<string[]> {
  try {
    const data = await speechClient.get<{ languages?: string[] }>("languages");
    return data.languages ?? [];
  } catch {
    return [];
  }
}

export async function fetchSpeechStatus(): Promise<SpeechStatus> {
  return speechClient.get<SpeechStatus>("status");
}

export async function fetchFurigana(text: string): Promise<string> {
  const data = await speechClient.post<{ text: string }>("furigana", { text });
  return data.text;
}

export async function fetchSentenceWords(
  text: string,
  signal?: AbortSignal,
): Promise<string[]> {
  const data = await speechClient.post<{ words: string[] }>(
    "words",
    { text },
    { signal },
  );
  return data.words;
}

export async function translateSentence(
  text: string,
  signal?: AbortSignal,
): Promise<string> {
  const data = await speechClient.post<{ translation: string }>(
    "translate",
    { text },
    { signal },
  );
  return data.translation;
}

export async function fetchDefinition(word: string): Promise<string | null> {
  const data = await speechClient.get<{ definition: string | null }>(
    "definition",
    { params: { word } },
  );
  return data.definition;
}

export async function generateSpeech(
  payload: GenerateSpeechPayload,
): Promise<GenerateSpeechResult> {
  const data = await speechClient.post<
    GenerateSpeechApiResponse,
    GenerateSpeechPayload
  >("generate", payload);
  if (!data.filepath) {
    throw new ApiError("No filepath in generation response");
  }
  const blob = await fetchBlob(data.filepath);
  return {
    url: URL.createObjectURL(blob),
    filename: data.filename || data.filepath.split("/").pop() || "output.mp3",
  };
}
