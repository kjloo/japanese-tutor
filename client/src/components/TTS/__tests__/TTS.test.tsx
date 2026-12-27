import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { describeVoice } from "../../../api/llm";
import {
  fetchFurigana,
  fetchProfiles,
  fetchLanguages,
  VoiceProfile,
} from "../../../api/speech";
import TTS from "../TTS";

vi.mock("../../../api/speech");
vi.mock("../../../api/llm");
vi.mock("../VoiceProfileEditor", () => ({
  default: ({
    onSaved,
    initialProfileId,
    initialMoodId,
    profiles,
  }: {
    onSaved: (profile: VoiceProfile, moodId: string) => void;
    initialProfileId: string;
    initialMoodId: string;
    profiles: VoiceProfile[];
  }) => (
    <>
      <p>
        {initialProfileId}/{initialMoodId}
      </p>
      <button
        onClick={() =>
          onSaved(
            { ...profile, name: profiles.length ? "Renamed" : "Yui" },
            "Calm",
          )
        }
      >
        Mock save
      </button>
    </>
  ),
}));

const profile = {
  id: "yui",
  name: "Yui",
  japanese_name: "ゆい",
  moods: ["Calm", "Happy"].map((mood) => ({
    id: mood,
    mood,
    transcript: "Words",
    recipe: { start: 0, end: null, cuts: [], gain_db: 0 },
  })),
};

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(fetchLanguages).mockResolvedValue(["Japanese", "English"]);
  Object.defineProperty(HTMLDialogElement.prototype, "showModal", {
    configurable: true,
    value(this: HTMLDialogElement) {
      this.open = true;
    },
  });
  Object.defineProperty(HTMLDialogElement.prototype, "close", {
    configurable: true,
    value(this: HTMLDialogElement) {
      this.open = false;
    },
  });
});

it("updates clone options from the saved profile without refetching", async () => {
  vi.mocked(fetchProfiles).mockResolvedValue([]);
  render(<TTS />);
  await screen.findByRole("option", { name: "English" });
  expect(
    screen.getByRole("button", { name: "Add voice profile" }),
  ).toBeEnabled();
  fireEvent.click(
    await screen.findByRole("button", { name: "Add voice profile" }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Mock save" }));
  expect(
    await screen.findByRole("option", { name: "Yui (ゆい)" }),
  ).toHaveProperty("selected", true);
  expect(screen.getByRole("option", { name: "Calm" })).toHaveProperty(
    "selected",
    true,
  );
  expect(fetchProfiles).toHaveBeenCalledTimes(1);
});

it("opens on the selected voice and mood, then restores focus on close", async () => {
  vi.mocked(fetchProfiles).mockResolvedValue([profile]);
  render(<TTS />);
  await screen.findByRole("option", { name: "Happy" });
  const trigger = screen.getByRole("button", { name: "Edit voice profile" });
  fireEvent.change(screen.getByLabelText("Mood"), {
    target: { value: "Happy" },
  });
  trigger.focus();
  fireEvent.click(trigger);

  const dialog = screen.getByRole("dialog", { name: "Edit Yui" });
  expect(within(dialog).getByText("yui/Happy")).toBeInTheDocument();
  expect(
    within(dialog).getByRole("button", { name: "Close voice profiles" }),
  ).toHaveFocus();
  fireEvent(dialog, new Event("cancel", { cancelable: true }));
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(trigger).toHaveFocus();
  fireEvent.click(trigger);
  fireEvent.click(screen.getByRole("button", { name: "Mock save" }));
  expect(screen.getByRole("option", { name: "Renamed (ゆい)" })).toHaveProperty(
    "selected",
    true,
  );
  expect(
    screen.queryByRole("option", { name: "Yui (ゆい)" }),
  ).not.toBeInTheDocument();
  expect(fetchProfiles).toHaveBeenCalledTimes(1);
});

it("lets an incomplete clone be selected for repair but not used for speech", async () => {
  vi.mocked(fetchProfiles).mockResolvedValue([{ ...profile, name: "" }]);
  render(<TTS />);
  await screen.findByRole("option", { name: /ゆい.*needs names/ });
  expect(
    screen.getByText(/add both an English and a Japanese name/i),
  ).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Clone Voice" })).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "Edit voice profile" }));
  expect(
    within(screen.getByRole("dialog")).getByText("yui/Calm"),
  ).toBeInTheDocument();
});

async function openGenerateVoice() {
  vi.mocked(fetchProfiles).mockResolvedValue([profile]);
  render(<TTS />);
  await screen.findByRole("option", { name: "Happy" });
  expect(
    screen.queryByRole("button", { name: "Suggest voice description" }),
  ).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Generate Voice" }));
  return screen.getByRole("button", { name: "Suggest voice description" });
}

it("copies the formatted reading without editing the text to speak", async () => {
  vi.mocked(fetchProfiles).mockResolvedValue([]);
  vi.mocked(fetchFurigana).mockResolvedValueOnce(
    "テンション 高[たか]くスマホに",
  );
  const writeText = vi.fn().mockResolvedValue(undefined);
  const clipboard = Object.getOwnPropertyDescriptor(navigator, "clipboard");
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: { writeText },
  });
  try {
    render(<TTS />);
    await screen.findByRole("option", { name: "English" });
    const field = screen.getByLabelText("Text to speak:");
    const button = screen.getByRole("button", { name: "Copy with furigana" });
    expect(button).toBeDisabled();
    fireEvent.change(field, { target: { value: " \t　" } });
    expect(button).toBeDisabled();

    const source = "テンション高く\n スマホに　";
    fireEvent.change(field, { target: { value: source } });
    fireEvent.click(button);
    expect(button).toBeDisabled();
    expect(fetchFurigana).toHaveBeenCalledWith(source);
    expect(
      await screen.findByText("Copied with furigana."),
    ).toBeInTheDocument();
    expect(writeText).toHaveBeenCalledWith("テンション 高[たか]くスマホに");
    expect(field).toHaveValue(source);
    expect(button).toBeEnabled();
  } finally {
    if (clipboard) Object.defineProperty(navigator, "clipboard", clipboard);
    else Reflect.deleteProperty(navigator, "clipboard");
  }
});

it("reports a copy failure and keeps the original text", async () => {
  vi.mocked(fetchFurigana).mockRejectedValueOnce(new Error("Network error"));
  await openGenerateVoice();
  const field = screen.getByLabelText("Text to speak:");
  fireEvent.change(field, { target: { value: "高く" } });
  const button = screen.getByRole("button", { name: "Copy with furigana" });
  fireEvent.click(button);

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Could not copy with furigana.",
  );
  expect(field).toHaveValue("高く");
  expect(button).toBeEnabled();
});

it("suggests an editable voice description from the text to speak in Generate Voice only", async () => {
  const description = "An excited, energetic, lively voice.";
  let finish!: (value: string) => void;
  vi.mocked(describeVoice).mockReturnValueOnce(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  const button = await openGenerateVoice();
  expect(button).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Text to speak:"), {
    target: { value: " 日本に行くぞ！ " },
  });
  fireEvent.click(button);

  expect(button).toBeDisabled();
  expect(describeVoice).toHaveBeenCalledWith("日本に行くぞ！", "Japanese");
  await act(async () => finish(description));
  const field = screen.getByLabelText("Voice description:");
  expect(field).toHaveValue(description);
  expect(button).toBeEnabled();
  fireEvent.change(field, { target: { value: "A softer voice." } });
  expect(field).toHaveValue("A softer voice.");
});

it("preserves the current voice description when a suggestion fails", async () => {
  vi.mocked(describeVoice).mockRejectedValueOnce(
    new Error("Could not suggest a voice description"),
  );
  const button = await openGenerateVoice();
  fireEvent.change(screen.getByLabelText("Text to speak:"), {
    target: { value: "日本に行くぞ！" },
  });
  const field = screen.getByLabelText("Voice description:");
  fireEvent.change(field, { target: { value: "My voice description" } });
  fireEvent.click(button);

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Could not suggest a voice description",
  );
  expect(field).toHaveValue("My voice description");
  await waitFor(() => expect(button).toBeEnabled());
});

it("does not overwrite manual edits made while a suggestion is pending", async () => {
  let finish!: (value: string) => void;
  vi.mocked(describeVoice).mockReturnValueOnce(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  const button = await openGenerateVoice();
  fireEvent.change(screen.getByLabelText("Text to speak:"), {
    target: { value: "日本に行くぞ！" },
  });
  fireEvent.click(button);
  const field = screen.getByLabelText("Voice description:");
  fireEvent.change(field, { target: { value: "A voice of my own." } });
  await act(async () => finish("The late suggestion."));

  expect(field).toHaveValue("A voice of my own.");
});

it("discards a pending suggestion when switching back to Voice Clone", async () => {
  let finish!: (value: string) => void;
  vi.mocked(describeVoice).mockReturnValueOnce(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  const suggest = await openGenerateVoice();
  const selector = within(
    screen.getByRole("group", { name: "Generation mode" }),
  );
  const voiceClone = selector.getByRole("button", { name: "Voice Clone" });
  const generateVoice = selector.getByRole("button", {
    name: "Generate Voice",
  });
  fireEvent.change(screen.getByLabelText("Text to speak:"), {
    target: { value: "日本に行くぞ！" },
  });
  fireEvent.change(screen.getByLabelText("Voice description:"), {
    target: { value: "Keep this description." },
  });
  fireEvent.click(suggest);
  fireEvent.click(generateVoice);
  expect(suggest).toBeDisabled();

  fireEvent.click(voiceClone);
  expect(screen.queryByLabelText("Voice description:")).not.toBeInTheDocument();
  expect(screen.getByLabelText("Mood")).toBeInTheDocument();
  fireEvent.click(generateVoice);
  await act(async () => finish("The late suggestion."));

  expect(screen.getByLabelText("Voice description:")).toHaveValue(
    "Keep this description.",
  );
  expect(
    screen.getByRole("button", { name: "Suggest voice description" }),
  ).toBeEnabled();
});

it("uses the selected language and discards suggestions for a previous language", async () => {
  let finish!: (value: string) => void;
  vi.mocked(describeVoice)
    .mockReturnValueOnce(
      new Promise((resolve) => {
        finish = resolve;
      }),
    )
    .mockResolvedValueOnce("A bright English-speaking voice.");
  const suggest = await openGenerateVoice();
  fireEvent.change(screen.getByLabelText("Text to speak:"), {
    target: { value: "Ready to go?" },
  });
  fireEvent.click(suggest);

  fireEvent.change(screen.getByLabelText("Language:"), {
    target: { value: "English" },
  });
  await act(async () => finish("A late Japanese-speaking voice."));
  expect(screen.getByLabelText("Voice description:")).toHaveValue("");

  fireEvent.click(suggest);
  expect(describeVoice).toHaveBeenLastCalledWith("Ready to go?", "English");
  await waitFor(() => {
    expect(screen.getByLabelText("Voice description:")).toHaveValue(
      "A bright English-speaking voice.",
    );
  });
});
