import { expect, it } from "vitest";
import { editRanges, mergeCuts, peakOfRanges } from "../audioEdits";

it("merges removals and keeps source coordinates across trim changes", () => {
  const cuts = mergeCuts([
    { start: 1, end: 3 },
    { start: 2, end: 4 },
  ]);
  expect(cuts).toEqual([{ start: 1, end: 4 }]);
  const recipe = { start: 2, end: 5, cuts, gain_db: 0 };
  expect(editRanges(recipe, 6).removed).toEqual([{ start: 2, end: 4 }]);
  expect(editRanges(recipe, 6).duration).toBe(1);
  expect(editRanges({ ...recipe, end: 4 }, 6).duration).toBe(0);
  expect(editRanges({ ...recipe, start: 0 }, 6).removed).toEqual(cuts);
});

it("checks every kept sample in every channel without counting removed samples", () => {
  const channels = [
    new Float32Array([1, 0.2, 0.5]),
    new Float32Array([0, -0.75, 0]),
  ];
  expect(peakOfRanges(channels, [{ start: 1, end: 3 }], 1)).toBe(0.75);
});
