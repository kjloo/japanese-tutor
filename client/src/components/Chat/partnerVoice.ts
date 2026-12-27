import {
  createSessionVoice,
  TTSMode,
  type VoiceProfile,
} from "../../api/speech";
import {
  cloneProfileLabel,
  hasCloneNames,
} from "../../api/speech/profileNames";

interface GeneratedVoice {
  japaneseName: string;
  englishName: string;
  instruct: string;
}

const GENERATED_VOICES: GeneratedVoice[] = [
  {
    japaneseName: "さくら",
    englishName: "Sakura",
    instruct:
      "A warm, expressive Japanese woman with a clear mid-high voice and an easy, conversational pace.",
  },
  {
    japaneseName: "れん",
    englishName: "Ren",
    instruct:
      "A calm Japanese man with a low, resonant voice, measured pacing, and gentle delivery.",
  },
  {
    japaneseName: "あおい",
    englishName: "Aoi",
    instruct:
      "A Japanese woman with a low, mellow voice, crisp articulation, and a relaxed cadence.",
  },
  {
    japaneseName: "はると",
    englishName: "Haruto",
    instruct:
      "A cheerful Japanese man with a bright mid-high voice, lively intonation, and natural pacing.",
  },
];

export type PartnerVoice = { japaneseName: string; displayName: string } & (
  | { mode: TTSMode.GENERATE; instruct: string }
  | {
      mode: TTSMode.CLONE;
      profileId: string;
      profileName: string;
      mood: string;
    }
);

export function pickGeneratedVoice(previous?: GeneratedVoice): GeneratedVoice {
  const options = GENERATED_VOICES.filter((voice) => voice !== previous);
  return options[Math.floor(Math.random() * options.length)];
}

export function makeSessionVoice(previous?: GeneratedVoice) {
  const voice = pickGeneratedVoice(previous);
  let pending: Promise<string> | undefined;
  return {
    voice,
    getSessionVoiceId: () =>
      (pending ??= createSessionVoice(voice.instruct)
        .then(({ session_voice_id }) => session_voice_id)
        .catch((error: unknown) => {
          pending = undefined;
          throw error;
        })),
  };
}

export function resolvePartnerVoice(
  mode: TTSMode,
  generated: GeneratedVoice,
  profile?: VoiceProfile,
  moodId?: string,
): PartnerVoice | undefined {
  if (mode === TTSMode.GENERATE) {
    return {
      mode,
      japaneseName: generated.japaneseName,
      displayName: `${generated.japaneseName} (${generated.englishName})`,
      instruct: generated.instruct,
    };
  }

  const mood =
    profile?.moods.find((item) => item.id === moodId) ?? profile?.moods[0];
  if (!hasCloneNames(profile) || !mood) return undefined;

  return {
    mode,
    japaneseName: profile.japanese_name,
    displayName: cloneProfileLabel(profile),
    profileName: profile.name,
    profileId: profile.id,
    mood: mood.mood,
  };
}
