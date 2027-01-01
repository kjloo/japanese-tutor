import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useEffect } from "react";
import {
  confirmAvatarCrop,
  croppedAvatar,
  mockAvatarCrop,
} from "../../../../test/avatarCrop";
import * as api from "../../../api/speech";
import VoiceProfileEditor from "../VoiceProfileEditor";

vi.mock("../../../api/speech", async (importOriginal) => ({
  ...(await importOriginal<typeof api>()),
  saveVoiceProfile: vi.fn(),
  renameVoiceProfile: vi.fn(),
  uploadVoiceProfileAvatar: vi.fn(),
  deleteVoiceProfileAvatar: vi.fn(),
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
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("loads the selected mood and can switch to adding a new voice", async () => {
    const recipe = { start: 0, end: null, cuts: [], gain_db: 0 };
    const profiles = [
      {
        id: "profile",
        name: "Yui",
        japanese_name: "ゆい",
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
    expect(screen.getByLabelText("English name")).toHaveValue("");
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
    expect(screen.getByPlaceholderText("Kyoko")).toBeRequired();
    expect(screen.getByPlaceholderText("きょうこ")).toBeRequired();
    fireEvent.change(screen.getByLabelText("English name"), {
      target: { value: "Yui" },
    });
    fireEvent.change(
      screen.getByLabelText("Japanese name (Japanese characters)"),
      {
        target: { value: "ゆい" },
      },
    );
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
    expect(form.get("japanese_name")).toBe("ゆい");
  });

  it("shows both profile names and saves a Japanese-only rename", async () => {
    const onSaved = vi.fn();
    const profile = {
      id: "profile",
      name: "Yui",
      japanese_name: "ゆい",
      moods: [],
    };
    const next = { ...profile, japanese_name: "結衣" };
    vi.mocked(api.renameVoiceProfile).mockResolvedValue(next);
    render(
      <VoiceProfileEditor
        profiles={[profile]}
        initialProfileId={profile.id}
        onSaved={onSaved}
      />,
    );
    expect(
      screen.getByRole("option", { name: "Yui (ゆい)" }),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Rename profile" }));
    const japaneseName = screen.getByLabelText(
      "Japanese name (Japanese characters)",
    );
    expect(japaneseName).toHaveValue("ゆい");
    const saveName = screen.getByRole("button", { name: "Save profile name" });
    expect(saveName).toBeDisabled();
    fireEvent.change(japaneseName, { target: { value: "結衣" } });
    fireEvent.click(saveName);
    await waitFor(() => expect(onSaved).toHaveBeenCalledWith(next, ""));
    expect(api.renameVoiceProfile).toHaveBeenCalledWith(
      "profile",
      "Yui",
      "結衣",
    );
  });

  it("opens incomplete profiles in repair mode and keeps the selected recording", async () => {
    const profile = {
      id: "profile",
      name: "",
      moods: [
        {
          id: "calm",
          mood: "Calm",
          transcript: "Keep these words",
          recipe: api.EMPTY_RECIPE,
        },
      ],
    };
    const repaired = { ...profile, name: "Kyoko", japanese_name: "京子" };
    const onSaved = vi.fn();
    vi.mocked(api.renameVoiceProfile).mockResolvedValue(repaired);
    render(
      <VoiceProfileEditor
        profiles={[profile]}
        initialProfileId="profile"
        onSaved={onSaved}
      />,
    );
    expect(
      screen.getByText(/existing recordings will be kept/i),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Transcript")).toHaveValue("Keep these words");
    const save = screen.getByRole("button", { name: "Save profile name" });
    fireEvent.change(screen.getByLabelText("English name"), {
      target: { value: "Kyoko" },
    });
    fireEvent.change(
      screen.getByLabelText("Japanese name (Japanese characters)"),
      { target: { value: "Kyoko" } },
    );
    expect(save).toBeDisabled();
    expect(
      screen.getByText(/use hiragana, katakana, or kanji/i),
    ).toBeInTheDocument();
    fireEvent.change(
      screen.getByLabelText("Japanese name (Japanese characters)"),
      { target: { value: "京子" } },
    );
    fireEvent.click(save);
    await waitFor(() => expect(onSaved).toHaveBeenCalledWith(repaired, "calm"));
    expect(api.renameVoiceProfile).toHaveBeenCalledWith(
      "profile",
      "Kyoko",
      "京子",
    );
  });

  it("uploads, previews, and removes a saved clone picture", async () => {
    mockAvatarCrop();
    const profile = {
      id: "profile",
      name: "Arima",
      japanese_name: "有馬",
      moods: [],
    };
    const withAvatar = { ...profile, has_avatar: true };
    const file = new File(["image"], "photo.png", { type: "image/png" });
    const onSaved = vi.fn();
    vi.mocked(api.uploadVoiceProfileAvatar).mockResolvedValue(withAvatar);
    vi.mocked(api.deleteVoiceProfileAvatar).mockResolvedValue(undefined);
    const view = render(
      <VoiceProfileEditor
        profiles={[profile]}
        initialProfileId="profile"
        onSaved={onSaved}
      />,
    );
    expect(
      screen.getByRole("img", { name: "Clone profile picture preview" }),
    ).toHaveTextContent("有");
    const control = screen.getByLabelText("Clone profile picture");
    expect(
      screen.getByRole("group", { name: "Arima (有馬)" }),
    ).toContainElement(control);
    fireEvent.change(control, { target: { files: [file] } });
    expect(api.uploadVoiceProfileAvatar).not.toHaveBeenCalled();
    confirmAvatarCrop();
    await waitFor(() => expect(onSaved).toHaveBeenCalledWith(withAvatar, ""));
    expect(api.uploadVoiceProfileAvatar).toHaveBeenCalledWith(
      "profile",
      croppedAvatar(),
    );
    view.rerender(
      <VoiceProfileEditor
        profiles={[withAvatar]}
        initialProfileId="profile"
        onSaved={onSaved}
      />,
    );
    expect(
      screen.getByAltText("Clone profile picture preview"),
    ).toHaveAttribute("src", "/api/speech/profiles/profile/avatar?revision=1");
    fireEvent.error(screen.getByAltText("Clone profile picture preview"));
    expect(
      screen.getByRole("img", { name: "Clone profile picture preview" }),
    ).toHaveTextContent("有");
    fireEvent.click(
      screen.getByRole("button", { name: "Remove clone profile picture" }),
    );
    await waitFor(() =>
      expect(onSaved).toHaveBeenLastCalledWith(
        { ...withAvatar, has_avatar: false },
        "",
      ),
    );
  });

  it("reports a clone picture upload error without saving the profile", async () => {
    mockAvatarCrop();
    const profile = { id: "profile", name: "Yui", moods: [] };
    const onSaved = vi.fn();
    vi.mocked(api.uploadVoiceProfileAvatar).mockRejectedValue(
      new Error("Invalid image"),
    );
    render(
      <VoiceProfileEditor
        profiles={[profile]}
        initialProfileId="profile"
        onSaved={onSaved}
      />,
    );
    expect(
      screen.getByRole("img", { name: "Clone profile picture preview" }),
    ).toHaveTextContent("Y");
    fireEvent.change(screen.getByLabelText("Clone profile picture"), {
      target: {
        files: [new File(["invalid"], "bad.png", { type: "image/png" })],
      },
    });
    confirmAvatarCrop();
    expect(await screen.findByText("Invalid image")).toBeInTheDocument();
    expect(onSaved).not.toHaveBeenCalled();
  });
});
