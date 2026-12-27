import { describe, expect, it } from "vitest";
import { EMPTY_RECIPE, TTSMode } from "../../../api/speech";
import { pickGeneratedVoice, resolvePartnerVoice } from "../partnerVoice";

describe("partner voice", () => {
  const generated = pickGeneratedVoice();

  it("always rerolls a different generated voice", () => {
    const next = pickGeneratedVoice(generated);
    expect(next.japaneseName).not.toBe(generated.japaneseName);
    expect(next.instruct).not.toBe(generated.instruct);
    expect(resolvePartnerVoice(TTSMode.GENERATE, next)).toEqual({
      japaneseName: next.japaneseName,
      displayName: `${next.japaneseName} (${next.englishName})`,
      mode: TTSMode.GENERATE,
      instruct: next.instruct,
    });
  });

  it("uses English for audio lookup and Japanese for identity; rejects incomplete profiles", () => {
    const profile = {
      id: "yui",
      name: "Yui",
      moods: [
        {
          id: "calm",
          mood: "Calm",
          transcript: "こんにちは",
          recipe: EMPTY_RECIPE,
        },
      ],
    };
    expect(
      resolvePartnerVoice(TTSMode.CLONE, generated, profile),
    ).toBeUndefined();
    expect(
      resolvePartnerVoice(TTSMode.CLONE, generated, {
        ...profile,
        japanese_name: "Yui",
      }),
    ).toBeUndefined();
    expect(
      resolvePartnerVoice(TTSMode.CLONE, generated, {
        ...profile,
        name: "",
        japanese_name: "ゆい",
      }),
    ).toBeUndefined();
    expect(
      resolvePartnerVoice(TTSMode.CLONE, generated, {
        ...profile,
        japanese_name: "ゆい",
      }),
    ).toMatchObject({
      japaneseName: "ゆい",
      displayName: "Yui (ゆい)",
      profileName: "Yui",
    });
  });

  it("does not resolve a clone without a profile and mood", () => {
    expect(resolvePartnerVoice(TTSMode.CLONE, generated)).toBeUndefined();
    expect(
      resolvePartnerVoice(TTSMode.CLONE, generated, {
        id: "yui",
        name: "Yui",
        japanese_name: "ゆい",
        moods: [],
      }),
    ).toBeUndefined();
  });
});
