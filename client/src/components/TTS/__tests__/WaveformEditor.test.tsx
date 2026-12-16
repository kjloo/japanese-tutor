import { act, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { AudioRecipe, EMPTY_RECIPE } from "../../../api/speech";
import WaveformEditor from "../WaveformEditor";

const audio = new Float32Array(8000).fill(0.5);
const renderAudio = vi.fn();

beforeEach(() => {
  const data = new ArrayBuffer(36);
  const header = new DataView(data);
  header.setUint32(12, 0x666d7420);
  header.setUint32(24, 8000, true);
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue({ ok: true, arrayBuffer: async () => data }),
  );
  vi.stubGlobal(
    "OfflineAudioContext",
    class {
      async decodeAudioData() {
        return {
          duration: 1,
          length: audio.length,
          sampleRate: 8000,
          numberOfChannels: 1,
          getChannelData: () => audio,
        };
      }
    },
  );
  vi.stubGlobal("URL", {
    createObjectURL: vi.fn().mockReturnValue("blob:edited"),
    revokeObjectURL: vi.fn(),
  });
  vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(
    () => undefined,
  );
  vi.spyOn(HTMLMediaElement.prototype, "load").mockImplementation(
    () => undefined,
  );
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  renderAudio.mockReset();
});

function Example({ initial = EMPTY_RECIPE }: { initial?: AudioRecipe }) {
  const [recipe, setRecipe] = useState(initial);
  const [valid, setValid] = useState(false);
  return (
    <>
      <textarea aria-label="Transcript" />
      <WaveformEditor
        source="/test.wav"
        recipe={recipe}
        onChange={setRecipe}
        onValid={setValid}
        savedRecipe={initial}
        renderAudio={renderAudio}
      />
      <button disabled={!valid}>Save mood</button>
    </>
  );
}

it("blocks empty results and lets keyboard users remove and restore an interior selection", async () => {
  render(<Example />);
  await screen.findByRole("img");
  fireEvent.click(screen.getByText("Set exact times"));
  const start = screen.getByLabelText("Selection start (s)");
  const end = screen.getByLabelText("Selection end (s)");
  const remove = screen.getByRole("button", { name: "Remove selection" });
  fireEvent.change(start, { target: { value: "0.2" } });
  fireEvent.change(start, { target: { value: "0" } });
  fireEvent.click(remove);
  expect(
    screen.getByText("Leave some audio after trimming and cutting."),
  ).toBeInTheDocument();
  fireEvent.change(start, { target: { value: "0.25" } });
  fireEvent.change(end, { target: { value: "0.75" } });
  fireEvent.click(remove);
  expect(remove).toBeDisabled();
  expect(
    screen.getByText("Removed 0.50 s. The two sides now play together."),
  ).toBeInTheDocument();
  expect(
    screen.getByText("0.50 s after edits · 1.00 s original"),
  ).toBeInTheDocument();
  fireEvent.click(
    screen.getByRole("button", { name: "Restore 0.25 to 0.75 s" }),
  );
  expect(
    screen.getByText("1.00 s after edits · 1.00 s original"),
  ).toBeInTheDocument();
});

it("keeps Undo scoped to the waveform and blocks clipping", async () => {
  render(<Example />);
  const handle = await screen.findByRole("slider", { name: "Trim start" });
  fireEvent.keyDown(handle, { key: "ArrowRight" });
  fireEvent.keyDown(screen.getByLabelText("Transcript"), {
    key: "z",
    ctrlKey: true,
  });
  expect(handle).toHaveAttribute("aria-valuenow", "0.05");
  fireEvent.keyDown(handle, { key: "z", ctrlKey: true });
  expect(handle).toHaveAttribute("aria-valuenow", "0");
  fireEvent.change(screen.getByRole("slider", { name: "Clip volume (dB)" }), {
    target: { value: "12" },
  });
  expect(screen.getByRole("alert")).toHaveTextContent("Volume is too high");
  expect(screen.getByRole("button", { name: "Save mood" })).toBeDisabled();
});

it("ignores an obsolete edited render after a new trim", async () => {
  let resolve!: (blob: Blob) => void;
  renderAudio.mockReturnValue(
    new Promise<Blob>((done) => {
      resolve = done;
    }),
  );
  render(<Example initial={{ ...EMPTY_RECIPE, gain_db: -20 }} />);
  const handle = await screen.findByRole("slider", { name: "Trim start" });
  expect(screen.getByText("-20 dB")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Play edited" }));
  expect(renderAudio.mock.calls[0][0].gain_db).toBe(-20);
  fireEvent.keyDown(handle, { key: "ArrowRight" });
  expect(renderAudio.mock.calls[0][1].aborted).toBe(true);
  await act(async () => resolve(new Blob(["old"])));
  expect(URL.createObjectURL).not.toHaveBeenCalled();
  expect(HTMLMediaElement.prototype.play).not.toHaveBeenCalled();
});
