import {
  ApiError,
  createDomainClient,
  fetchBlob,
  httpClient,
  toApiError,
} from "../client";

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

export interface VoiceSample {
  id: string;
  mood: string;
  transcript: string;
  recipe: AudioRecipe;
}

export interface VoiceProfile {
  id: string;
  name: string;
  samples: VoiceSample[];
}

function samplePath(profile: string, sample?: string): string {
  return `profiles/${encodeURIComponent(profile)}/samples${sample ? `/${encodeURIComponent(sample)}` : ""}`;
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
): Promise<VoiceProfile> {
  return speechClient.put(`profiles/${encodeURIComponent(id)}`, { name });
}

export function saveVoiceSample(
  profile: string,
  sample: string,
  form: FormData,
): Promise<VoiceProfile> {
  const path = samplePath(profile, sample);
  return sample ? speechClient.put(path, form) : speechClient.post(path, form);
}

export function voiceSampleAudio(profile: string, sample: string): string {
  return `${speechClient.url(samplePath(profile, sample) + "/audio")}?original=true`;
}

export async function previewVoiceSample(
  profile: string,
  sample: string,
  form: FormData,
): Promise<Blob> {
  try {
    const result = await httpClient.post<Blob>(
      speechClient.url(samplePath(profile, sample) + "/preview"),
      form,
      { responseType: "blob" },
    );
    return result.data;
  } catch (error) {
    const failure = toApiError(error);
    if (
      failure.cause &&
      typeof failure.cause === "object" &&
      "response" in failure.cause
    ) {
      const data = (failure.cause.response as { data?: unknown } | undefined)
        ?.data;
      if (data instanceof Blob && data.type.includes("json")) {
        const { error: message } = await new Response(data).json();
        if (typeof message === "string")
          throw new ApiError(message, { status: failure.status });
      }
    }
    throw failure;
  }
}

export interface TTSCharacter {
  name: string;
  refs: string[];
}

export interface GenerateSpeechPayload {
  mode: "clone" | "generate";
  text: string;
  lang: string;
  filename: string;
  name?: string;
  ref?: string;
  instruct?: string;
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

export async function fetchLanguages(): Promise<string[]> {
  try {
    const data = await speechClient.get<{ languages?: string[] }>("languages");
    return data.languages ?? [];
  } catch {
    return [];
  }
}

export async function fetchCharacters(): Promise<TTSCharacter[]> {
  try {
    const data = await speechClient.get<{ characters?: TTSCharacter[] }>(
      "characters",
    );
    return data.characters ?? [];
  } catch {
    return [];
  }
}

export async function fetchSpeechStatus(): Promise<SpeechStatus> {
  return speechClient.get<SpeechStatus>("status");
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
