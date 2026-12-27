import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import * as speech from "../../../api/speech";
import TutorReplyPlayer from "../TutorReplyPlayer";

vi.mock("../../../api/speech", async (importOriginal) => ({
  ...(await importOriginal<typeof speech>()),
  generateSpeech: vi.fn(),
}));

const text = "よくできましたね。";
const audio = { url: "blob:reply", filename: "reply.mp3" };
const generateSpeech = vi.mocked(speech.generateSpeech);
const revokeObjectURL = vi.fn();

it("offers the same generated audio for playback and download until the reply changes", async () => {
  const { container, rerender } = render(<TutorReplyPlayer text={text} />);
  expect(
    screen.queryByRole("link", { name: "Download" }),
  ).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Listen" }));
  const link = await screen.findByRole("link", { name: "Download" });
  expect(link).toHaveAttribute("href", audio.url);
  expect(link).toHaveAttribute("download", audio.filename);
  expect(container.querySelector("audio")).toHaveAttribute("src", audio.url);
  expect(generateSpeech).toHaveBeenCalledTimes(1);

  rerender(<TutorReplyPlayer text="こんにちは。" />);
  expect(
    screen.queryByRole("link", { name: "Download" }),
  ).not.toBeInTheDocument();
});

it("pauses the other reply before playing or resuming a reply", async () => {
  const events: string[] = [];
  vi.mocked(HTMLMediaElement.prototype.play).mockImplementation(function (
    this: HTMLMediaElement,
  ) {
    events.push(`play ${this.getAttribute("src")}`);
    return Promise.resolve();
  });
  vi.mocked(HTMLMediaElement.prototype.pause).mockImplementation(function (
    this: HTMLMediaElement,
  ) {
    events.push(`pause ${this.getAttribute("src")}`);
  });
  generateSpeech
    .mockResolvedValueOnce({ ...audio, url: "blob:first" })
    .mockResolvedValueOnce({ ...audio, url: "blob:second" });
  render(
    <>
      <section aria-label="First reply">
        <TutorReplyPlayer text={text} />
      </section>
      <section aria-label="Second reply">
        <TutorReplyPlayer text="こんにちは。" />
      </section>
    </>,
  );
  const first = within(screen.getByRole("region", { name: "First reply" }));
  const second = within(screen.getByRole("region", { name: "Second reply" }));
  fireEvent.click(first.getByRole("button", { name: "Listen" }));
  await first.findByRole("button", { name: "Pause" });
  fireEvent.click(second.getByRole("button", { name: "Listen" }));
  await second.findByRole("button", { name: "Pause" });
  fireEvent.click(first.getByRole("button", { name: "Play" }));
  expect(second.getByRole("button", { name: "Play" })).toBeEnabled();
  expect(events).toEqual([
    "play blob:first",
    "pause blob:first",
    "play blob:second",
    "pause blob:second",
    "play blob:first",
  ]);
  expect(generateSpeech).toHaveBeenCalledTimes(2);
});

beforeEach(() => {
  vi.clearAllMocks();
  generateSpeech.mockResolvedValue(audio);
  vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  vi.stubGlobal(
    "URL",
    Object.assign(class extends URL {}, { revokeObjectURL }),
  );
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

it.each(["", "   "])("disables listening for blank text %j", (blank) => {
  render(<TutorReplyPlayer text={blank} autoPlay />);
  expect(screen.getByRole("button", { name: "Listen" })).toBeDisabled();
  expect(generateSpeech).not.toHaveBeenCalled();
});

it("disables manual and automatic playback when disabled", () => {
  render(<TutorReplyPlayer text={text} disabled autoPlay />);
  expect(screen.getByRole("button", { name: "Listen" })).toBeDisabled();
  expect(generateSpeech).not.toHaveBeenCalled();
});

it("synthesizes on demand and pauses, resumes, and replays cached audio", async () => {
  const { container } = render(<TutorReplyPlayer text={text} />);
  fireEvent.click(screen.getByRole("button", { name: "Listen" }));
  expect(
    screen.getByRole("button", { name: "Generating audio…" }),
  ).toBeDisabled();
  const pause = await screen.findByRole("button", { name: "Pause" });
  const media = container.querySelector("audio")!;
  expect(media).toHaveAttribute("src", audio.url);
  expect(generateSpeech).toHaveBeenCalledWith({
    text,
    lang: "Japanese",
    mode: speech.TTSMode.GENERATE,
    filename: "tutor_reply",
    instruct:
      "A warm, clear female Japanese language tutor speaking at a natural pace.",
  });
  expect(media.play).toHaveBeenCalledTimes(1);

  media.currentTime = 1;
  fireEvent.click(pause);
  expect(media.pause).toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Play" }));
  expect(media.currentTime).toBe(1);
  fireEvent.ended(media);
  fireEvent.click(screen.getByRole("button", { name: "Replay" }));
  expect(media.currentTime).toBe(0);
  expect(media.play).toHaveBeenCalledTimes(3);
  expect(generateSpeech).toHaveBeenCalledTimes(1);
});

it("shows a synthesis failure and retries", async () => {
  generateSpeech.mockRejectedValueOnce(new Error("Sidecar unavailable"));
  render(<TutorReplyPlayer text={text} />);
  fireEvent.click(screen.getByRole("button", { name: "Listen" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Sidecar unavailable",
  );
  fireEvent.click(screen.getByRole("button", { name: "Retry" }));
  expect(await screen.findByRole("button", { name: "Pause" })).toBeEnabled();
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  expect(generateSpeech).toHaveBeenCalledTimes(2);
});

it("offers manual playback if the browser blocks play()", async () => {
  vi.mocked(HTMLMediaElement.prototype.play).mockRejectedValueOnce(
    new Error("Playback blocked"),
  );
  render(<TutorReplyPlayer text={text} autoPlay />);
  fireEvent.click(await screen.findByRole("button", { name: "Play" }));
  expect(screen.getByRole("button", { name: "Pause" })).toBeEnabled();
  expect(generateSpeech).toHaveBeenCalledTimes(1);
});

it("revokes cached audio when text changes and on unmount", async () => {
  const next = { ...audio, url: "blob:next" };
  generateSpeech.mockResolvedValueOnce(audio).mockResolvedValueOnce(next);
  const { rerender, unmount } = render(<TutorReplyPlayer text={text} />);
  fireEvent.click(screen.getByRole("button", { name: "Listen" }));
  await screen.findByRole("button", { name: "Pause" });
  rerender(<TutorReplyPlayer text="こんにちは。" />);
  expect(revokeObjectURL).toHaveBeenCalledWith(audio.url);
  fireEvent.click(screen.getByRole("button", { name: "Listen" }));
  await screen.findByRole("button", { name: "Pause" });
  unmount();
  expect(revokeObjectURL).toHaveBeenCalledWith(next.url);
});

it.each(["change", "unmount"])(
  "discards an in-flight result after %s",
  async (action) => {
    let resolve!: (result: speech.GenerateSpeechResult) => void;
    generateSpeech.mockReturnValueOnce(
      new Promise((onResolve) => {
        resolve = onResolve;
      }),
    );
    const { rerender, unmount } = render(<TutorReplyPlayer text={text} />);
    fireEvent.click(screen.getByRole("button", { name: "Listen" }));
    if (action === "change")
      rerender(<TutorReplyPlayer text={text} mood="Calm" />);
    else unmount();
    await act(async () => resolve(audio));
    expect(revokeObjectURL).toHaveBeenCalledWith(audio.url);
    expect(HTMLMediaElement.prototype.play).not.toHaveBeenCalled();
  },
);

it("automatically synthesizes and plays a clone with the selected voice profile and mood", async () => {
  render(
    <TutorReplyPlayer
      text={text}
      lang="Japanese"
      mode={speech.TTSMode.CLONE}
      profileName="Yui"
      mood="Calm"
      autoPlay
    />,
  );
  await waitFor(() => expect(generateSpeech).toHaveBeenCalledOnce());
  expect(generateSpeech).toHaveBeenCalledWith({
    text,
    lang: "Japanese",
    mode: speech.TTSMode.CLONE,
    filename: "tutor_reply",
    name: "Yui",
    ref: "Calm",
  });
  expect(await screen.findByRole("button", { name: "Pause" })).toBeEnabled();
});
