import { AudioRecipe, TimeRange } from "../../api/speech";

export function mergeCuts(cuts: TimeRange[]): TimeRange[] {
  const result: TimeRange[] = [];
  for (const cut of [...cuts].sort((a, b) => a.start - b.start)) {
    const previous = result[result.length - 1];
    if (previous && cut.start <= previous.end) {
      previous.end = Math.max(previous.end, cut.end);
    } else {
      result.push({ ...cut });
    }
  }
  return result;
}

export function editRanges(
  recipe: AudioRecipe,
  sourceDuration: number,
  rate = 1,
) {
  const start = Math.round(recipe.start * rate);
  const end = Math.round((recipe.end ?? sourceDuration) * rate);
  const removed = recipe.cuts
    .map((cut) => ({
      start: Math.max(start, Math.round(cut.start * rate)),
      end: Math.min(end, Math.round(cut.end * rate)),
    }))
    .filter((cut) => cut.start < cut.end);
  const kept: TimeRange[] = [];
  let cursor = start;
  for (const cut of mergeCuts(removed)) {
    if (cursor < cut.start)
      kept.push({ start: cursor / rate, end: cut.start / rate });
    cursor = cut.end;
  }
  if (cursor < end) kept.push({ start: cursor / rate, end: end / rate });
  return {
    kept,
    removed: removed.map((cut) => ({
      start: cut.start / rate,
      end: cut.end / rate,
    })),
    duration: kept.reduce((sum, range) => sum + range.end - range.start, 0),
  };
}

export function peakOfRanges(
  channels: Float32Array[],
  kept: TimeRange[],
  rate: number,
) {
  let peak = 0;
  for (const channel of channels) {
    for (const range of kept) {
      const end = Math.min(channel.length, Math.round(range.end * rate));
      for (let index = Math.round(range.start * rate); index < end; index++) {
        peak = Math.max(peak, Math.abs(channel[index]));
      }
    }
  }
  return peak;
}

export function wavSampleRate(data: ArrayBuffer) {
  const view = new DataView(data);
  for (let offset = 12; offset + 16 <= view.byteLength; ) {
    if (view.getUint32(offset) === 0x666d7420)
      return view.getUint32(offset + 12, true);
    const size = view.getUint32(offset + 4, true);
    offset += 8 + size + (size % 2);
  }
  throw new Error("Could not read WAV sample rate.");
}
