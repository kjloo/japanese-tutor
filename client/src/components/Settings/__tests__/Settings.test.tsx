import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  fetchAnkiConfigFields,
  fetchAnkiConfigs,
  fetchAnkiDecks,
  fetchAnkiModelFields,
  fetchAnkiModels,
  saveAnkiConfig,
} from "../../../api/anki";
import {
  deleteLearnerAvatar,
  fetchLearnerAvatarStatus,
  fetchProfiles,
  renameVoiceProfile,
  uploadLearnerAvatar,
} from "../../../api/speech";
import type { Capabilities } from "../../../api/system";
import { AnkiSource } from "../../../types/AnkiTypes";
import Settings from "../Settings";

vi.mock("../../../api/anki");
vi.mock("../../../api/speech", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../../api/speech")>()),
  deleteLearnerAvatar: vi.fn(),
  fetchLearnerAvatarStatus: vi.fn(),
  fetchProfiles: vi.fn(),
  renameVoiceProfile: vi.fn(),
  uploadLearnerAvatar: vi.fn(),
}));
vi.mock("../../Avatar/AvatarCropModal", () => ({
  default: ({ file, onSave }: { file: File; onSave: (file: File) => void }) => (
    <button onClick={() => onSave(file)}>Save photo</button>
  ),
}));

function openSettings(
  initialPath = "/settings",
  capabilities: Capabilities | null = { tts: true },
) {
  render(
    <MemoryRouter initialEntries={[initialPath]}>
      <Routes>
        <Route
          path="/settings/:section?"
          element={<Settings capabilities={capabilities} />}
        />
      </Routes>
    </MemoryRouter>,
  );
}

function categories() {
  return within(
    screen.getByRole("navigation", { name: "Settings categories" }),
  );
}

describe("Settings", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(fetchLearnerAvatarStatus).mockResolvedValue({
      has_avatar: false,
    });
    vi.mocked(fetchProfiles).mockResolvedValue([]);
    vi.mocked(fetchAnkiConfigs).mockResolvedValue([]);
    vi.mocked(fetchAnkiDecks).mockResolvedValue({ Japanese: 10 });
    vi.mocked(fetchAnkiModels).mockResolvedValue({ Custom: 20 });
    vi.mocked(fetchAnkiModelFields).mockResolvedValue(["Expression"]);
    vi.mocked(fetchAnkiConfigFields).mockResolvedValue(["sentence"]);
  });

  afterEach(() => vi.unstubAllGlobals());

  it("defaults to My Profile on desktop and keeps the list when switching sections", async () => {
    openSettings();
    expect(
      screen.getByRole("heading", { name: "My Profile" }),
    ).toBeInTheDocument();
    expect(await screen.findByLabelText("Your profile picture")).toBeEnabled();
    expect(
      categories().getByRole("link", { name: /my profile/i }),
    ).toHaveAttribute("aria-current", "page");
    fireEvent.click(
      categories().getByRole("link", { name: /voice profiles/i }),
    );
    expect(
      await screen.findByText(/no voice profiles yet/i),
    ).toBeInTheDocument();
    expect(
      categories().getByRole("link", { name: /voice profiles/i }),
    ).toHaveAttribute("aria-current", "page");
    expect(
      screen.queryByLabelText("Your profile picture"),
    ).not.toBeInTheDocument();
  });

  it("shows only the category list on mobile, then one editor and a back link", async () => {
    vi.stubGlobal("matchMedia", () => ({
      matches: true,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }));
    openSettings();
    expect(
      screen.queryByRole("heading", { name: "My Profile" }),
    ).not.toBeInTheDocument();
    expect(fetchLearnerAvatarStatus).not.toHaveBeenCalled();
    fireEvent.click(categories().getByRole("link", { name: /my profile/i }));
    expect(await screen.findByLabelText("Your profile picture")).toBeEnabled();
    expect(
      screen.queryByRole("navigation", { name: "Settings categories" }),
    ).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("link", { name: /settings/i }));
    expect(categories().getAllByRole("link")).toHaveLength(3);
    expect(
      screen.queryByLabelText("Your profile picture"),
    ).not.toBeInTheDocument();
  });

  it("edits the shared learner avatar and handles a failed replacement", async () => {
    vi.mocked(uploadLearnerAvatar)
      .mockResolvedValueOnce({ has_avatar: true })
      .mockRejectedValueOnce(new Error("Upload failed"));
    openSettings("/settings/profile");
    const input = await screen.findByLabelText("Your profile picture");
    await waitFor(() => expect(input).toBeEnabled());
    const file = new File(["photo"], "avatar.png", { type: "image/png" });
    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: "Save photo" }));
    const remove = await screen.findByRole("button", {
      name: "Remove your profile picture",
    });
    expect(uploadLearnerAvatar).toHaveBeenCalledWith(file);
    expect(
      screen.getByRole("img", { name: "Your profile picture preview" }),
    ).toHaveAttribute(
      "src",
      expect.stringContaining("/api/speech/learner/avatar"),
    );

    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: "Save photo" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Upload failed");
    fireEvent.click(remove);
    await waitFor(() => expect(remove).not.toBeInTheDocument());
    expect(deleteLearnerAvatar).toHaveBeenCalledOnce();
  });

  it("edits voice profiles using the existing editor and reflects the returned profile", async () => {
    const profile = {
      id: "voice-1",
      name: "Kyoko",
      japanese_name: "京子",
      moods: [],
    };
    vi.mocked(fetchProfiles).mockResolvedValue([profile]);
    vi.mocked(renameVoiceProfile).mockResolvedValue({
      ...profile,
      name: "Hanako",
    });
    openSettings("/settings/voice-profiles");
    const select = await screen.findByRole("combobox", {
      name: "Voice profile",
    });
    fireEvent.change(select, { target: { value: profile.id } });
    fireEvent.click(screen.getByRole("button", { name: /rename/i }));
    fireEvent.change(screen.getByRole("textbox", { name: "English name" }), {
      target: { value: "Hanako" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save profile name" }));
    expect(
      await screen.findByRole("option", { name: /Hanako/ }),
    ).toBeInTheDocument();
    expect(renameVoiceProfile).toHaveBeenCalledWith(
      profile.id,
      "Hanako",
      "京子",
    );
  });

  it("uses the TTS setup message without fetching profiles when TTS is disabled", () => {
    openSettings("/settings/voice-profiles", { tts: false });
    expect(screen.getByText(/TTS is not enabled/)).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Set up an LLM provider" }),
    ).toHaveAttribute("href", expect.stringContaining("#choosing-an-llm-mode"));
    expect(fetchProfiles).not.toHaveBeenCalled();
  });

  it.each([
    ["switching categories on desktop", false],
    ["tapping Back on mobile", true],
  ])("guards a voice transcript draft when %s", async (_, mobile) => {
    HTMLDialogElement.prototype.showModal = function () {
      this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
      this.open = false;
    };
    vi.stubGlobal("matchMedia", () => ({
      matches: mobile,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }));
    openSettings("/settings/voice-profiles");
    const transcript = await screen.findByRole("textbox", {
      name: "Transcript",
    });
    const leave = () =>
      mobile
        ? screen.getByRole("link", { name: "Settings" })
        : categories().getByRole("link", { name: /my profile/i });
    const confirmation = () =>
      screen.queryByRole("alertdialog", {
        name: /discard unsaved changes/i,
      });

    fireEvent.change(transcript, { target: { value: "Unsaved transcript" } });
    fireEvent.click(leave());
    expect(confirmation()).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Keep editing" }));
    expect(confirmation()).not.toBeInTheDocument();
    expect(transcript).toBeInTheDocument();
    expect(transcript).toHaveValue("Unsaved transcript");

    fireEvent.click(leave());
    fireEvent.click(screen.getByRole("button", { name: "Discard changes" }));
    expect(transcript).not.toBeInTheDocument();
    if (mobile) {
      expect(categories().getAllByRole("link")).toHaveLength(3);
    } else {
      expect(
        await screen.findByLabelText("Your profile picture"),
      ).toBeEnabled();
    }

    fireEvent.click(
      categories().getByRole("link", { name: /voice profiles/i }),
    );
    expect(
      await screen.findByRole("textbox", { name: "Transcript" }),
    ).toHaveValue("");
    fireEvent.click(leave());
    expect(confirmation()).not.toBeInTheDocument();
    expect(
      screen.queryByRole("textbox", { name: "Transcript" }),
    ).not.toBeInTheDocument();
    if (!mobile) {
      expect(
        await screen.findByLabelText("Your profile picture"),
      ).toBeEnabled();
    }
  });

  it("reports a failed voice profile load without showing an empty editor", async () => {
    vi.mocked(fetchProfiles).mockRejectedValue(new Error("Offline"));
    openSettings("/settings/voice-profiles");
    expect(await screen.findByRole("alert")).toHaveTextContent("Offline");
    expect(
      screen.queryByRole("region", { name: "Voice profile editor" }),
    ).not.toBeInTheDocument();
  });

  it("saves an Anki configuration through the shared editor", async () => {
    vi.mocked(saveAnkiConfig).mockResolvedValue({ message: "Saved" });
    openSettings("/settings/anki");
    const source = screen.getByRole("combobox", { name: "Source" });
    await screen.findByRole("textbox", { name: "Configuration Name" });
    fireEvent.change(source, { target: { value: AnkiSource.CHAT } });
    fireEvent.change(
      await screen.findByRole("textbox", { name: "Configuration Name" }),
      { target: { value: "Chat notes" } },
    );
    fireEvent.click(screen.getByRole("button", { name: "Select Model" }));
    fireEvent.change(
      await screen.findByRole("combobox", { name: "Expression" }),
      { target: { value: "sentence" } },
    );
    fireEvent.click(screen.getByRole("button", { name: "Save Configuration" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Saved");
    expect(saveAnkiConfig).toHaveBeenCalledWith(
      expect.objectContaining({
        name: "Chat notes",
        source: AnkiSource.CHAT,
        settings: { Expression: "sentence" },
      }),
    );
    expect(
      screen.queryByRole("button", { name: "Cancel" }),
    ).not.toBeInTheDocument();
  });
});
