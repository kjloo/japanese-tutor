import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useEffect } from "react";
import * as api from "../../../api/speech";
import VoiceProfileEditor from "../VoiceProfileEditor";

vi.mock("../../../api/speech", async (importOriginal) => ({
  ...(await importOriginal<typeof api>()),
  saveVoiceProfile: vi.fn(),
  voiceMoodAudio: vi.fn(() => "/mood.wav"),
}));
vi.mock("../WaveformEditor", () => ({
  default: function MockWaveform({
    onValid,
  }: {
    onValid: (value: boolean) => void;
  }) {
    useEffect(() => onValid(true), [onValid]);
    return <div>Waveform</div>;
  },
}));

describe("VoiceProfileEditor", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    HTMLDialogElement.prototype.showModal = function () {
      this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
      this.open = false;
    };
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
    expect(screen.getByLabelText("Moods")).toHaveValue("happy");
    fireEvent.change(screen.getByLabelText("Transcript"), {
      target: { value: "Edited words" },
    });
    fireEvent.change(screen.getByLabelText("Moods"), {
      target: { value: "calm" },
    });
    expect(screen.getByRole("alertdialog")).toHaveAccessibleName(
      "Discard unsaved changes to Happy?",
    );
    fireEvent.click(screen.getByRole("button", { name: "Keep editing" }));
    expect(screen.getByLabelText("Transcript")).toHaveValue("Edited words");
    fireEvent.click(screen.getByRole("button", { name: "Add voice profile" }));
    fireEvent.click(screen.getByRole("button", { name: "Discard changes" }));
    expect(screen.getByLabelText("Profile name")).toHaveValue("");
    expect(screen.queryByLabelText("Moods")).not.toBeInTheDocument();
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
      name: "Create voice profile",
    });
    expect(save).toBeDisabled();
    expect(screen.getByText(/No voice profiles yet/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Profile name"), {
      target: { value: "Yui" },
    });
    fireEvent.change(screen.getByLabelText("Mood name"), {
      target: { value: "Calm" },
    });
    fireEvent.change(screen.getByLabelText("Transcript"), {
      target: { value: "こんにちは" },
    });
    const wav = new File(["wav"], "voice.wav", { type: "audio/wav" });
    fireEvent.change(screen.getByLabelText("Upload WAV"), {
      target: { files: [wav] },
    });
    await waitFor(() => expect(save).toBeEnabled());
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
