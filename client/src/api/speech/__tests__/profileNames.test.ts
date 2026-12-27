import { describe, expect, it } from "vitest";
import { validEnglishName, validJapaneseName } from "../profileNames";

describe("clone profile name scripts", () => {
  it.each(["Kyoko", "Mary", "Connor"])(
    "allows %s in the English field",
    (name) => expect(validEnglishName(name)).toBe(true),
  );
  it.each([
    "",
    "   ",
    "123",
    "京子",
    "Kyoko123",
    "Kyokoあ",
    "Mary-Jane",
    "O'Connor",
    "O’Connor",
    "Dr.Mary",
    "Mary Jane",
    "Kyoko ",
    " Mary",
    "Mary\tJane",
    "Kyoko\n",
    "Kyoko!",
  ])("rejects %s in the English field", (name) =>
    expect(validEnglishName(name)).toBe(false),
  );
  it.each(["さくら", "京子", "タロウヤマダ", "タロー", "佐々木", "𠮷田"])(
    "allows %s in the Japanese field",
    (name) => expect(validJapaneseName(name)).toBe(true),
  );
  it.each([
    "",
    "   ",
    "123",
    "Kyoko",
    "Kyokoあ",
    "Ｋｙｏｋｏあ",
    "タロウ・ヤマダ",
    "タロー-ヤマダ",
    "山田 太郎",
    "山田　太郎",
    " 京子",
    "京子\n",
    "山田\t太郎",
    "京子☆",
    "㍿",
    "ー々",
  ])("rejects %s in the Japanese field", (name) =>
    expect(validJapaneseName(name)).toBe(false),
  );
});
