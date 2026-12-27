import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../../../api/client";
import {
  ChatRole,
  JLPTLevel,
  sendTutorChat,
  TutorMode,
  TutorRegister,
} from "../../../api/llm";
import { generateSpeech, transcribeSpeech } from "../../../api/speech";
import { fetchCapabilities } from "../../../api/system";
import Chat from "../Chat";

vi.mock("../../../api/llm", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../../api/llm")>()),
  sendTutorChat: vi.fn(),
}));

vi.mock("../../../api/speech", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../../api/speech")>()),
  generateSpeech: vi.fn(),
  transcribeSpeech: vi.fn(),
}));

vi.mock("../../../api/system", () => ({ fetchCapabilities: vi.fn() }));

vi.mock("../../AudioRecorder/AudioRecorder", () => ({
  default: (props: {
    onStart: () => void;
    onRecorded: (audio: Blob) => void;
    onError: (message: string) => void;
    disabled: boolean;
  }) => (
    <>
      <button type="button" disabled={props.disabled} onClick={props.onStart}>
        Start recording
      </button>
      <button type="button" onClick={() => props.onRecorded(new Blob(["a"]))}>
        Stop recording
      </button>
      <button type="button" onClick={() => props.onError("Mic denied")}>
        Fail recording
      </button>
    </>
  ),
}));

const send = vi.mocked(sendTutorChat);
const speak = vi.mocked(generateSpeech);
const transcribe = vi.mocked(transcribeSpeech);
const capabilities = vi.mocked(fetchCapabilities);

function transcription(text: string) {
  return {
    text,
    language: "ja",
    duration: 1,
    latency_ms: 1,
    provider: "faster-whisper",
    model: "small",
  };
}

async function record() {
  fireEvent.click(
    await screen.findByRole("button", { name: "Start recording" }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Stop recording" }));
}

function submit(content: string) {
  fireEvent.change(screen.getByRole("textbox", { name: "Message" }), {
    target: { value: content },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
}

describe("Chat", () => {
  beforeEach(() => {
    send.mockReset();
    transcribe.mockReset();
    speak.mockReset();
    speak.mockResolvedValue({ url: "blob:reply", filename: "reply.mp3" });
    capabilities.mockResolvedValue({ chat: true, tts: true, stt: false });
    vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
    vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
    URL.revokeObjectURL = vi.fn();
  });

  it("shows defaults, keeps the target out of everyday mode, and skips blank messages", () => {
    render(<Chat />);
    expect(screen.getByLabelText("JLPT Level")).toHaveValue(JLPTLevel.N5);
    expect(screen.getByLabelText("Register")).toHaveValue(TutorRegister.CASUAL);
    expect(screen.getByLabelText("Mode")).toHaveValue(TutorMode.EVERYDAY);
    expect(
      screen.queryByLabelText("Target (optional)"),
    ).not.toBeInTheDocument();

    submit(" ");
    expect(send).not.toHaveBeenCalled();
  });

  it("sends the selected settings, optional target, and complete thread", async () => {
    send
      .mockResolvedValueOnce("駅で忘れ物をしたの？")
      .mockResolvedValueOnce("そうなんだ。");
    render(<Chat />);
    fireEvent.change(screen.getByLabelText("JLPT Level"), {
      target: { value: JLPTLevel.N4 },
    });
    fireEvent.change(screen.getByLabelText("Register"), {
      target: { value: TutorRegister.PROFESSIONAL },
    });
    fireEvent.change(screen.getByLabelText("Mode"), {
      target: { value: TutorMode.VOCABULARY },
    });
    fireEvent.change(screen.getByLabelText("Target (optional)"), {
      target: { value: " 忘れ物 " },
    });
    submit("駅で練習したいです");
    await screen.findByText("駅で忘れ物をしたの？");

    submit("はい");
    await screen.findByText("そうなんだ。");
    expect(send).toHaveBeenLastCalledWith({
      messages: [
        { role: ChatRole.USER, content: "駅で練習したいです" },
        { role: ChatRole.ASSISTANT, content: "駅で忘れ物をしたの？" },
        { role: ChatRole.USER, content: "はい" },
      ],
      jlpt_level: JLPTLevel.N4,
      register: TutorRegister.PROFESSIONAL,
      mode: TutorMode.VOCABULARY,
      target_item: "忘れ物",
    });
  });

  it("keeps errors out of model history and clears the thread on New Session", async () => {
    send
      .mockRejectedValueOnce(new Error("Unavailable"))
      .mockResolvedValue("こんにちは");
    render(<Chat />);
    fireEvent.change(screen.getByLabelText("Mode"), {
      target: { value: TutorMode.GRAMMAR },
    });
    expect(screen.getByLabelText("Target (optional)")).toHaveValue("");
    submit("はじめまして");
    await screen.findByRole("alert");

    submit("元気ですか");
    await screen.findByText("こんにちは");
    expect(send.mock.calls[1][0].messages).toEqual([
      { role: ChatRole.USER, content: "はじめまして" },
      { role: ChatRole.USER, content: "元気ですか" },
    ]);
    expect(send.mock.calls[1][0]).not.toHaveProperty("target_item");

    fireEvent.click(screen.getByRole("button", { name: "New Session" }));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.queryByText("元気ですか")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Mode")).toHaveValue(TutorMode.GRAMMAR);
    submit("新しい話");
    await screen.findByText("こんにちは");
    expect(send.mock.calls[2][0].messages).toEqual([
      { role: ChatRole.USER, content: "新しい話" },
    ]);
  });

  it("offers no microphone without speech recognition", async () => {
    render(<Chat />);
    await vi.waitFor(() => expect(capabilities).toHaveBeenCalled());
    expect(
      screen.queryByRole("button", { name: "Start recording" }),
    ).not.toBeInTheDocument();
  });

  it("holds a spoken conversation and voices each reply", async () => {
    capabilities.mockResolvedValue({ chat: true, tts: true, stt: true });
    transcribe
      .mockResolvedValueOnce(transcription("駅はどこですか"))
      .mockResolvedValueOnce(transcription("ありがとう"));
    send
      .mockResolvedValueOnce("あそこだよ。")
      .mockResolvedValueOnce("どういたしまして。");
    render(<Chat />);
    fireEvent.change(screen.getByRole("textbox", { name: "Message" }), {
      target: { value: "下書き" },
    });

    await record();
    await screen.findByText("あそこだよ。");
    await record();
    await screen.findByText("どういたしまして。");

    expect(send.mock.calls[1][0].messages).toEqual([
      { role: ChatRole.USER, content: "駅はどこですか" },
      { role: ChatRole.ASSISTANT, content: "あそこだよ。" },
      { role: ChatRole.USER, content: "ありがとう" },
    ]);
    await vi.waitFor(() => expect(speak).toHaveBeenCalledTimes(2));
    expect(speak.mock.calls.map(([payload]) => payload.text)).toEqual([
      "あそこだよ。",
      "どういたしまして。",
    ]);
    const downloads = await vi.waitFor(() => {
      const links = screen.getAllByRole("link", { name: "Download" });
      expect(links).toHaveLength(2);
      return links;
    });
    expect(downloads[1]).toHaveAttribute("href", "blob:reply");
    expect(downloads[1]).toHaveAttribute("download", "reply.mp3");
    expect(screen.getByRole("textbox", { name: "Message" })).toHaveValue(
      "下書き",
    );
  });

  it("uses the settings chosen while recording", async () => {
    capabilities.mockResolvedValue({ chat: true, tts: true, stt: true });
    transcribe.mockResolvedValue(transcription("はい"));
    send.mockResolvedValue("うん。");
    render(<Chat />);

    fireEvent.click(
      await screen.findByRole("button", { name: "Start recording" }),
    );
    fireEvent.change(screen.getByLabelText("JLPT Level"), {
      target: { value: JLPTLevel.N2 },
    });
    fireEvent.click(screen.getByRole("button", { name: "Stop recording" }));
    await screen.findByText("うん。");

    expect(send.mock.calls[0][0].jlpt_level).toBe(JLPTLevel.N2);
  });

  it("does not play a reply that becomes ready while recording", async () => {
    capabilities.mockResolvedValue({ chat: true, tts: true, stt: true });
    send.mockResolvedValue("こんにちは。");
    let resolve!: (audio: { url: string; filename: string }) => void;
    speak.mockReturnValue(
      new Promise((done) => {
        resolve = done;
      }),
    );
    render(<Chat />);
    submit("こんにちは");
    await vi.waitFor(() => expect(speak).toHaveBeenCalled());

    fireEvent.click(
      await screen.findByRole("button", { name: "Start recording" }),
    );
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
    resolve({ url: "blob:reply", filename: "reply.mp3" });

    expect(await screen.findByRole("button", { name: "Play" })).toBeDisabled();
    expect(HTMLMediaElement.prototype.play).not.toHaveBeenCalled();
  });

  it("reports microphone and transcription failures without sending", async () => {
    capabilities.mockResolvedValue({ chat: true, tts: true, stt: true });
    transcribe.mockRejectedValue(new ApiError("No speech was detected."));
    render(<Chat />);

    fireEvent.click(
      await screen.findByRole("button", { name: "Start recording" }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Fail recording" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Mic denied");

    await record();
    expect(
      await screen.findByText("Error: No speech was detected."),
    ).toBeInTheDocument();
    expect(send).not.toHaveBeenCalled();
    expect(
      screen.getByRole("button", { name: "Start recording" }),
    ).toBeEnabled();
  });
});
