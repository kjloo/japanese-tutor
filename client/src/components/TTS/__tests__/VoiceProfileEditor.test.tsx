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

  it("loads the selected mood and can switch to adding a new voice", async () => {
    const recipe = { start: 0, end: null, cuts: [], gain_db: 0 };
    const profiles = [
      {
        id: "profile",
        name: "Yui",
        moods: [
          { id: "calm", mood: "Calm", transcript: "Calm words", recipe },
          { id: "happy", mood: "Happy", transcript: "Happy words", recipe },
        ],
      },
    ];
    render(
      <VoiceProfileEditor
        profiles={profiles}
        initialProfileId="profile"
        initialMoodId="happy"
        onSaved={vi.fn()}
      />,
    );
    await waitFor(() =>
      expect(screen.getByLabelText("Transcript")).toHaveValue("Happy words"),
    );
    expect(screen.getByLabelText("Saved mood")).toHaveValue("happy");
    fireEvent.click(screen.getByRole("button", { name: "Add voice profile" }));
    expect(screen.getByLabelText("Profile name")).toHaveValue("");
    expect(screen.queryByLabelText("Saved mood")).not.toBeInTheDocument();
  });

  it("creates a voice profile with its first WAV, transcript and mood", async () => {
    const onSaved = vi.fn();
    vi.mocked(api.saveVoiceProfile).mockResolvedValue({
      id: "profile",
      name: "Yui",
      moods: [
        {
          id: "voiceMood",
          mood: "Calm",
          transcript: "こんにちは",
          recipe: { start: 0, end: null, cuts: [], gain_db: 0 },
        },
      ],
    });
    render(<VoiceProfileEditor profiles={[]} onSaved={onSaved} />);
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
    fireEvent.change(screen.getByLabelText("Transcript"), {
      target: { value: "こんにちは" },
    });
    const wav = new File(["wav"], "voice.wav", { type: "audio/wav" });
    fireEvent.change(screen.getByLabelText("Reference audio (WAV)"), {
      target: { files: [wav] },
    });
    fireEvent.submit(save.closest("form")!);
    await waitFor(() =>
      expect(onSaved).toHaveBeenCalledWith(
        expect.objectContaining({ id: "profile", name: "Yui" }),
        "voiceMood",
      ),
    );
    const [form] = vi.mocked(api.saveVoiceProfile).mock.calls[0];
    expect([
      form.get("name"),
      form.get("mood"),
      form.get("transcript"),
      form.get("wav"),
    ]).toEqual(["Yui", "Calm", "こんにちは", wav]);
  });
});
