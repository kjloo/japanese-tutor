import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { fetchProfiles, fetchLanguages } from "../../../api/speech";
import TTS from "../TTS";

vi.mock("../../../api/speech");
vi.mock("../VoiceProfileEditor", () => ({
  default: ({
    onSaved,
    initialName,
    initialMood,
  }: {
    onSaved: (name: string, mood: string) => void;
    initialName: string;
    initialMood: string;
  }) => (
    <>
      <p>
        {initialName}/{initialMood}
      </p>
      <button onClick={() => onSaved("Yui", "Calm")}>Mock save</button>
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

it("refreshes clone options when a profile is saved", async () => {
  vi.mocked(fetchProfiles)
    .mockResolvedValueOnce([])
    .mockResolvedValueOnce([profile]);
  render(<TTS />);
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
  expect(within(dialog).getByText("Yui/Happy")).toBeInTheDocument();
  expect(
    within(dialog).getByRole("button", { name: "Close voice profiles" }),
  ).toHaveFocus();
  fireEvent(dialog, new Event("cancel", { cancelable: true }));
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(trigger).toHaveFocus();
});
