import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import {
  fetchProfiles,
  fetchLanguages,
  VoiceProfile,
} from "../../../api/speech";
import TTS from "../TTS";

vi.mock("../../../api/speech");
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
  moods: ["Calm", "Happy"].map((mood) => ({
    id: mood,
    mood,
    transcript: "Words",
    recipe: { start: 0, end: null, cuts: [], gain_db: 0 },
  })),
};

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(fetchLanguages).mockResolvedValue(["English"]);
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
  expect(await screen.findByRole("option", { name: "Yui" })).toHaveProperty(
    "selected",
    true,
  );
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

  const dialog = screen.getByRole("dialog", { name: "Voice profiles" });
  expect(within(dialog).getByText("yui/Happy")).toBeInTheDocument();
  expect(
    within(dialog).getByRole("button", { name: "Close voice profiles" }),
  ).toHaveFocus();
  fireEvent(dialog, new Event("cancel", { cancelable: true }));
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(trigger).toHaveFocus();
  fireEvent.click(trigger);
  fireEvent.click(screen.getByRole("button", { name: "Mock save" }));
  expect(screen.getByRole("option", { name: "Renamed" })).toHaveProperty(
    "selected",
    true,
  );
  expect(screen.queryByRole("option", { name: "Yui" })).not.toBeInTheDocument();
  expect(fetchProfiles).toHaveBeenCalledTimes(1);
});
