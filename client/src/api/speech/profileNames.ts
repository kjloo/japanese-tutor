import type { VoiceProfile } from "./index";

const japaneseCharacter =
  /[\u3041-\u3096\u30a1-\u30fa\u3400-\u4dbf\u4e00-\u9fff\u{20000}-\u{323af}]/u;
const nonJapaneseNameCharacter = new RegExp(
  `[^${japaneseCharacter.source.slice(1, -1)}ー々]`,
  "u",
);

export const CLONE_NAMES_REQUIRED =
  "Add both an English and a Japanese name using only letters in the correct script in Voice Profiles before using this clone.";

export function validEnglishName(value?: string): boolean {
  return !!value && value.length <= 100 && !/[^A-Za-z]/.test(value);
}

export function validJapaneseName(value?: string): value is string {
  return (
    !!value &&
    Array.from(value).length <= 100 &&
    japaneseCharacter.test(value) &&
    !nonJapaneseNameCharacter.test(value)
  );
}

export function hasCloneNames(
  profile?: VoiceProfile,
): profile is VoiceProfile & { japanese_name: string } {
  return (
    !!profile &&
    validEnglishName(profile.name) &&
    validJapaneseName(profile.japanese_name)
  );
}

export function cloneProfileLabel(profile: VoiceProfile): string {
  if (hasCloneNames(profile))
    return `${profile.name} (${profile.japanese_name})`;
  return `${profile.name.trim() || profile.japanese_name?.trim() || "Unnamed profile"} — needs names`;
}
