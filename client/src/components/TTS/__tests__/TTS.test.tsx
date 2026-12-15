import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { fetchCharacters, fetchLanguages } from "../../../api/speech";
import TTS from "../TTS";

vi.mock("../../../api/speech");
vi.mock("../VoiceProfileEditor", () => ({
  default: ({ onSaved }: { onSaved: (name: string, mood: string) => void }) => (
    <button onClick={() => onSaved("Yui", "Calm")}>Mock save</button>
  ),
}));

it("refreshes clone options when a profile is saved", async () => {
  vi.mocked(fetchLanguages).mockResolvedValue(["English"]);
  vi.mocked(fetchCharacters)
    .mockResolvedValueOnce([])
    .mockResolvedValueOnce([{ name: "Yui", refs: ["Calm"] }]);
  render(<TTS />);
  fireEvent.click(
    await screen.findByRole("button", { name: "Manage voice profiles" }),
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
