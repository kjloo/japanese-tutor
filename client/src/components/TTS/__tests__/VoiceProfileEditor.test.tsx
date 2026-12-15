import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../../api/speech";
import VoiceProfileEditor from "../VoiceProfileEditor";

vi.mock("../../../api/speech");
vi.mock("../WaveformEditor", () => ({ default: () => <div>Waveform</div> }));

describe("VoiceProfileEditor", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(api.fetchProfiles).mockResolvedValue([]);
    vi.stubGlobal(
      "URL",
      Object.assign(class extends URL {}, {
        createObjectURL: vi.fn().mockReturnValue("blob:waveform"),
        revokeObjectURL: vi.fn(),
      }),
    );
  });
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("creates a persona with its first WAV, transcript and mood", async () => {
    const onSaved = vi.fn();
    vi.mocked(api.saveVoiceProfile).mockResolvedValue({
      id: "profile",
      name: "Yui",
      samples: [
        {
          id: "sample",
          mood: "Calm",
          transcript: "こんにちは",
          recipe: { start: 0, end: null, cuts: [], gain_db: 0 },
        },
      ],
    });
    render(<VoiceProfileEditor onSaved={onSaved} />);
    const save = await screen.findByRole("button", {
      name: "Save voice profile",
    });
    await waitFor(() => expect(save).toBeEnabled());
    expect(screen.getByText(/No voice profiles yet/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Profile name"), {
      target: { value: "Yui" },
    });
    fireEvent.change(screen.getByLabelText("Mood"), {
      target: { value: "Calm" },
    });
    fireEvent.change(screen.getByLabelText("Reference transcript"), {
      target: { value: "こんにちは" },
    });
    const wav = new File(["wav"], "voice.wav", { type: "audio/wav" });
    fireEvent.change(screen.getByLabelText("Reference WAV"), {
      target: { files: [wav] },
    });
    fireEvent.submit(save.closest("form")!);
    await waitFor(() => expect(onSaved).toHaveBeenCalledWith("Yui", "Calm"));
    const [form] = vi.mocked(api.saveVoiceProfile).mock.calls[0];
    expect([
      form.get("name"),
      form.get("mood"),
      form.get("transcript"),
      form.get("wav"),
    ]).toEqual(["Yui", "Calm", "こんにちは", wav]);
  });
});
