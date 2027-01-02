import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { forwardRef, useImperativeHandle, useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  confirmAvatarCrop,
  croppedAvatar,
  mockAvatarCrop,
} from "../../../../test/avatarCrop";
import { ApiError } from "../../../api/client";
import {
  ChatRole,
  explainPartnerReply,
  JLPTLevel,
  sendTutorChat,
  TutorMode,
  TutorRegister,
  type TutorLessonResponse,
} from "../../../api/llm";
import {
  EMPTY_RECIPE,
  createSessionVoice,
  fetchLearnerAvatarStatus,
  uploadLearnerAvatar,
  deleteLearnerAvatar,
  fetchProfiles,
  generateSpeech,
  transcribeSpeech,
  TTSMode,
} from "../../../api/speech";
import { fetchCapabilities } from "../../../api/system";
import { AnkiSource } from "../../../types/AnkiTypes";
import AnkiExporter from "../../AnkiExporter/AnkiExporter";
import type { AudioRecorderHandle } from "../../AudioRecorder/AudioRecorder";
import Chat from "../Chat";

vi.mock("../../../api/llm", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../../api/llm")>()),
  explainPartnerReply: vi.fn(),
  sendTutorChat: vi.fn(),
}));

vi.mock("../../../api/speech", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../../api/speech")>()),
  fetchProfiles: vi.fn(),
  createSessionVoice: vi.fn(),
  fetchLearnerAvatarStatus: vi.fn(),
  uploadLearnerAvatar: vi.fn(),
  deleteLearnerAvatar: vi.fn(),
  generateSpeech: vi.fn(),
  transcribeSpeech: vi.fn(),
}));

vi.mock("../../../api/system", () => ({ fetchCapabilities: vi.fn() }));
vi.mock("../../AnkiExporter/AnkiExporter", () => ({
  default: vi.fn(() => <button>Export to Anki</button>),
}));

vi.mock("../../AudioRecorder/AudioRecorder", () => ({
  MAX_RECORDING_MS: 60_000,
  default: forwardRef<
    AudioRecorderHandle,
    {
      onStart?: () => void;
      onRecorded: (audio: Blob) => void;
      onError: (message: string) => void;
      onCancel?: () => void;
      onElapsedChange?: (seconds: number) => void;
      disabled?: boolean;
    }
  >(function MockAudioRecorder(props, ref) {
    const [recording, setRecording] = useState(false);

    const start = () => {
      if (props.disabled) return;
      setRecording(true);
      props.onElapsedChange?.(0);
      props.onStart?.();
    };

    const stop = () => {
      setRecording(false);
      props.onRecorded(new Blob(["a"]));
    };

    const cancel = () => {
      if (!recording) return;
      setRecording(false);
      props.onCancel?.();
    };

    useImperativeHandle(ref, () => ({
      toggle: () => {
        if (recording) stop();
        else start();
      },
      cancel,
    }));

    return (
      <>
        {recording ? (
          <button type="button" onClick={stop}>
            Stop recording
          </button>
        ) : (
          <button type="button" disabled={props.disabled} onClick={start}>
            Start recording
          </button>
        )}
        <button
          type="button"
          onClick={() => {
            setRecording(false);
            props.onError("Mic denied");
          }}
        >
          Fail recording
        </button>
      </>
    );
  }),
}));

const send = vi.mocked(sendTutorChat);
const explain = vi.mocked(explainPartnerReply);
const speak = vi.mocked(generateSpeech);
const profiles = vi.mocked(fetchProfiles);
const transcribe = vi.mocked(transcribeSpeech);
const capabilities = vi.mocked(fetchCapabilities);

function lesson(context: string): TutorLessonResponse {
  return { context, sentences: [], grammar: [], expressions: [] };
}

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

function selectOption(groupName: string, optionName: string) {
  const group = screen.getByRole("radiogroup", { name: groupName });
  fireEvent.click(within(group).getByRole("radio", { name: optionName }));
}

function expectSelected(groupName: string, optionName: string) {
  const group = screen.getByRole("radiogroup", { name: groupName });
  expect(
    within(group).getByRole("radio", { name: optionName }),
  ).toHaveAttribute("aria-checked", "true");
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
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  beforeEach(() => {
    send.mockReset();
    explain.mockReset();
    transcribe.mockReset();
    speak.mockReset();
    speak.mockResolvedValue({ url: "blob:reply", filename: "reply.mp3" });
    vi.mocked(createSessionVoice).mockReset().mockResolvedValue({
      session_voice_id: "session-id",
      transcript: "こんにちは。",
    });
    profiles.mockReset().mockResolvedValue([]);
    vi.mocked(fetchLearnerAvatarStatus)
      .mockReset()
      .mockResolvedValue({ has_avatar: false });
    vi.mocked(uploadLearnerAvatar)
      .mockReset()
      .mockResolvedValue({ has_avatar: true });
    vi.mocked(deleteLearnerAvatar).mockReset().mockResolvedValue(undefined);
    capabilities.mockResolvedValue({ chat: true, tts: true, stt: false });
    vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
    vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
    URL.revokeObjectURL = vi.fn();
  });

  it("exports a partner reply with its available recording and Tutor context", async () => {
    send.mockResolvedValueOnce("雨が降る。");
    explain.mockResolvedValueOnce(lesson("Talking about rain"));
    render(<Chat />);
    expect(
      screen.queryByRole("button", { name: "Export to Anki" }),
    ).not.toBeInTheDocument();
    submit("How is the weather?");
    await screen.findByRole("button", { name: "Export to Anki" });
    expect(vi.mocked(AnkiExporter).mock.lastCall?.[0]).toMatchObject({
      source: AnkiSource.CHAT,
      sentence: "雨が降る。",
    });
    await screen.findByRole("link", { name: "Download audio" });
    fireEvent.click(screen.getByRole("button", { name: "Study with Tutor" }));
    await screen.findByText("Talking about rain");
    expect(vi.mocked(AnkiExporter).mock.lastCall?.[0]).toMatchObject({
      trigger: true,
      source: AnkiSource.CHAT,
      sentence: "雨が降る。",
      audioFilename: "reply.mp3",
      initialValues: { explanation: "Talking about rain" },
    });
  });

  it("studies an earlier reply while Chat continues and reuses cached lessons", async () => {
    send
      .mockResolvedValueOnce("えっ、ほんと？")
      .mockResolvedValueOnce("いいね！")
      .mockResolvedValueOnce("それは楽しみだね。");
    explain
      .mockResolvedValueOnce(lesson("The first reply shows surprise."))
      .mockResolvedValueOnce(lesson("The second reply shows approval."));
    render(<Chat />);
    expect(
      screen.getByRole("log", { name: "Conversation Partner chat" }),
    ).toBeVisible();
    expect(
      screen.getByPlaceholderText("Message your conversation partner..."),
    ).toBeVisible();
    const tutorToggle = screen.getByRole("button", { name: "Tutor" });
    expect(tutorToggle).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(tutorToggle);
    expect(
      screen.getByText(/choose a conversation partner reply/i),
    ).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Hide tutor" }));

    submit("聞いて！");
    await screen.findByText("えっ、ほんと？");
    submit("明日行くよ。");
    await screen.findByText("いいね！");

    const [first, second] = screen.getAllByRole("button", {
      name: "Study with Tutor",
    });
    fireEvent.click(first);
    expect(explain).toHaveBeenNthCalledWith(1, {
      messages: [
        { role: ChatRole.USER, content: "聞いて！" },
        { role: ChatRole.ASSISTANT, content: "えっ、ほんと？" },
      ],
      jlpt_level: JLPTLevel.N5,
      register: TutorRegister.CASUAL,
      mode: TutorMode.EVERYDAY,
    });
    const tutor = within(screen.getByRole("complementary", { name: "Tutor" }));
    expect(
      await tutor.findByText("The first reply shows surprise."),
    ).toBeVisible();
    expect(tutor.getByText("えっ、ほんと？")).toBeVisible();

    submit("楽しみ！");
    await screen.findByText("それは楽しみだね。");
    expect(tutor.getByText("The first reply shows surprise.")).toBeVisible();
    fireEvent.click(second);
    expect(
      await screen.findByText("The second reply shows approval."),
    ).toBeVisible();
    fireEvent.click(
      screen.getAllByRole("button", { name: "Study with Tutor" })[0],
    );
    expect(screen.getByText("The first reply shows surprise.")).toBeVisible();
    expect(explain).toHaveBeenCalledTimes(2);

    fireEvent.click(screen.getByRole("button", { name: "Hide tutor" }));
    expect(
      screen.queryByRole("complementary", { name: "Tutor" }),
    ).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Tutor" }));
    expect(screen.getByText("The first reply shows surprise.")).toBeVisible();
    expect(explain).toHaveBeenCalledTimes(2);
  });

  it("retries a lesson and ignores an earlier session's in-flight lesson", async () => {
    send.mockResolvedValue("そうなんだ。");
    let resolveOldLesson!: (result: TutorLessonResponse) => void;
    explain
      .mockRejectedValueOnce(new ApiError("Model unavailable"))
      .mockReturnValueOnce(
        new Promise((resolve) => {
          resolveOldLesson = resolve;
        }),
      )
      .mockResolvedValueOnce(lesson("The new session's lesson."));
    render(<Chat />);
    submit("最初");
    fireEvent.click(
      await screen.findByRole("button", { name: "Study with Tutor" }),
    );

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Model unavailable",
    );
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(screen.getByText("Preparing your lesson…")).toBeVisible();
    expect(explain).toHaveBeenNthCalledWith(2, explain.mock.calls[0][0]);

    fireEvent.click(screen.getByRole("button", { name: "New Session" }));
    expect(
      screen.getByText(/choose a conversation partner reply/i),
    ).toBeVisible();
    submit("次");
    fireEvent.click(
      await screen.findByRole("button", { name: "Study with Tutor" }),
    );
    expect(await screen.findByText("The new session's lesson.")).toBeVisible();

    await act(async () => resolveOldLesson(lesson("Outdated lesson")));
    expect(screen.queryByText("Outdated lesson")).not.toBeInTheDocument();
    expect(screen.getByText("The new session's lesson.")).toBeVisible();
    expect(explain).toHaveBeenCalledTimes(3);
  });

  it("shows the session title at the top, defaults in setup, and skips blank messages", () => {
    render(<Chat />);
    expect(
      screen.getByRole("heading", { level: 1, name: "Casual Everyday · N5" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("What do you want to practice?"),
    ).toBeInTheDocument();
    expectSelected("JLPT Level", JLPTLevel.N5);
    expectSelected("Register", "Casual");
    expectSelected("Mode", "Everyday");
    expect(
      screen.queryByLabelText("Target (optional)"),
    ).not.toBeInTheDocument();

    submit(" ");
    expect(send).not.toHaveBeenCalled();
  });

  it("lets the user hide and reopen session setup and updates the session title", () => {
    render(<Chat />);
    const toggle = screen.getByRole("button", { name: "Hide setup" });
    expect(toggle).toHaveAttribute("aria-expanded", "true");

    fireEvent.click(toggle);
    expect(
      screen.queryByText("What do you want to practice?"),
    ).not.toBeInTheDocument();

    const reopen = screen.getByRole("button", { name: "Session setup" });
    expect(reopen).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(reopen);
    expect(
      screen.getByText("What do you want to practice?"),
    ).toBeInTheDocument();

    selectOption("JLPT Level", JLPTLevel.N4);
    selectOption("Mode", "Vocabulary");
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "Vocabulary Practice · N4",
      }),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Target (optional)"), {
      target: { value: "忘れ物" },
    });
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "Vocabulary: 忘れ物 · N4",
      }),
    ).toBeInTheDocument();
  });

  it("sends the selected settings, optional target, complete thread, and collapses setup on first send", async () => {
    send
      .mockResolvedValueOnce("駅で忘れ物をしたの？")
      .mockResolvedValueOnce("そうなんだ。");
    render(<Chat />);
    selectOption("JLPT Level", JLPTLevel.N4);
    selectOption("Register", "Professional");
    selectOption("Mode", "Vocabulary");
    fireEvent.change(screen.getByLabelText("Target (optional)"), {
      target: { value: " 忘れ物 " },
    });
    submit("駅で練習したいです");
    await screen.findByText("駅で忘れ物をしたの？");
    expect(
      screen.queryByText("What do you want to practice?"),
    ).not.toBeInTheDocument();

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
      partner_name: expect.any(String),
    });
  });

  it("keeps errors out of model history and clears the thread on New Session", async () => {
    send
      .mockRejectedValueOnce(new Error("Unavailable"))
      .mockResolvedValue("こんにちは");
    render(<Chat />);
    selectOption("Mode", "Grammar");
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
    expect(
      screen.getByRole("heading", { level: 1, name: "Grammar Practice · N5" }),
    ).toBeInTheDocument();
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
    const [firstTurn, nextTurn] = send.mock.calls.map(
      ([payload]) => payload.partner_name,
    );
    expect(firstTurn).toBeTruthy();
    expect(nextTurn).toBe(firstTurn);
    const [firstVoice, nextVoice] = speak.mock.calls.map(
      ([payload]) => payload,
    );
    expect(firstVoice).toMatchObject({
      mode: TTSMode.CLONE,
      session_voice_id: "session-id",
    });
    expect(nextVoice.session_voice_id).toBe(firstVoice.session_voice_id);
    expect(createSessionVoice).toHaveBeenCalledExactlyOnceWith(
      expect.any(String),
    );
    const downloads = await vi.waitFor(() => {
      const links = screen.getAllByRole("link", { name: "Download audio" });
      expect(links).toHaveLength(2);
      return links;
    });
    expect(downloads[1]).toHaveAttribute("href", "blob:reply");
    expect(downloads[1]).toHaveAttribute("download", "reply.mp3");
    expect(screen.getByRole("textbox", { name: "Message" })).toHaveValue(
      "下書き",
    );
  });

  it("rerolls generated identity for a new voice and a new session", async () => {
    send.mockResolvedValue("こんにちは。");
    vi.mocked(createSessionVoice)
      .mockResolvedValueOnce({
        session_voice_id: "first",
        transcript: "こんにちは。",
      })
      .mockResolvedValueOnce({
        session_voice_id: "reroll",
        transcript: "こんにちは。",
      })
      .mockResolvedValueOnce({
        session_voice_id: "new-session",
        transcript: "こんにちは。",
      });
    render(<Chat />);
    const header = screen.getByRole("banner");
    const original = header.textContent;
    submit("名前は何？");
    await vi.waitFor(() => expect(speak).toHaveBeenCalledTimes(1));
    fireEvent.click(screen.getByRole("button", { name: "Session setup" }));
    fireEvent.click(screen.getByRole("button", { name: "New voice" }));
    expect(header.textContent).not.toBe(original);
    const rerolled = header.textContent;
    submit("名前は何？");
    await vi.waitFor(() => expect(speak).toHaveBeenCalledTimes(2));
    fireEvent.click(screen.getByRole("button", { name: "New Session" }));
    expect(header.textContent).not.toBe(rerolled);
    expect(screen.queryByText("こんにちは。")).not.toBeInTheDocument();
    submit("名前は何？");
    await vi.waitFor(() => expect(speak).toHaveBeenCalledTimes(3));
    expect(
      speak.mock.calls.map(([payload]) => payload.session_voice_id),
    ).toEqual(["first", "reroll", "new-session"]);
  });

  it("keeps the reply visible and retries session voice creation if it fails", async () => {
    send.mockResolvedValue("こんにちは。");
    vi.mocked(createSessionVoice).mockRejectedValueOnce(
      new Error("Could not design the voice"),
    );
    render(<Chat />);
    expect(createSessionVoice).not.toHaveBeenCalled();
    submit("名前は何？");
    expect(await screen.findByText("こんにちは。")).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not design the voice",
    );
    expect(speak).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Retry audio" }));
    await screen.findByRole("link", { name: "Download audio" });
    expect(createSessionVoice).toHaveBeenCalledTimes(2);
    expect(speak).toHaveBeenCalledTimes(1);
  });

  it.each([
    ["ゆい", "Yui (ゆい)", "ゆい"],
    ["結衣", "Yui (結衣)", "結衣"],
  ])(
    "carries a saved clone's identity (%s) and selected mood across replies",
    async (japanese_name, displayName, partnerName) => {
      profiles.mockResolvedValue([
        {
          id: "yui",
          name: "Yui",
          japanese_name,
          moods: [
            { id: "calm", mood: "Calm", transcript: "", recipe: EMPTY_RECIPE },
            {
              id: "happy",
              mood: "Happy",
              transcript: "",
              recipe: EMPTY_RECIPE,
            },
          ],
        },
      ]);
      send
        .mockResolvedValueOnce("私だよ。")
        .mockResolvedValueOnce("そうだよ。");
      render(<Chat />);
      selectOption("Partner voice", "Saved clone profile");
      await screen.findByRole("option", { name: displayName });
      expect(screen.getByLabelText("Mood")).toHaveValue("calm");
      expect(
        within(screen.getByRole("banner")).getByText(displayName),
      ).toBeInTheDocument();
      fireEvent.change(screen.getByLabelText("Mood"), {
        target: { value: "happy" },
      });
      submit("名前は何？");
      await screen.findByText("私だよ。");
      await screen.findByRole("link", { name: "Download audio" });
      submit("本当？");
      await screen.findByText("そうだよ。");
      expect(send.mock.calls.map(([payload]) => payload.partner_name)).toEqual([
        partnerName,
        partnerName,
      ]);
      await vi.waitFor(() => expect(speak).toHaveBeenCalledTimes(2));
      for (const [payload] of speak.mock.calls) {
        expect(payload).toMatchObject({
          mode: TTSMode.CLONE,
          name: "Yui",
          ref: "Happy",
        });
      }
    },
  );

  it("lists incomplete clones as unavailable and blocks Chat until one is repaired", async () => {
    const profile = {
      id: "old",
      name: "Kyoko",
      moods: [
        { id: "calm", mood: "Calm", transcript: "", recipe: EMPTY_RECIPE },
      ],
    };
    profiles.mockResolvedValue([profile]);
    const view = render(<Chat />);
    selectOption("Partner voice", "Saved clone profile");
    expect(
      await screen.findByRole("option", { name: /Kyoko.*needs names/ }),
    ).toBeDisabled();
    expect(
      screen.getByText(/add both an English and a Japanese name/i),
    ).toBeInTheDocument();
    submit("こんにちは");
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
    expect(send).not.toHaveBeenCalled();
    view.unmount();
    profiles.mockResolvedValue([{ ...profile, japanese_name: "京子" }]);
    send.mockResolvedValue("京子だよ。");
    explain.mockResolvedValue(lesson("The partner introduces herself."));
    render(<Chat />);
    selectOption("Partner voice", "Saved clone profile");
    await screen.findByRole("option", { name: "Kyoko (京子)" });
    submit("こんにちは");
    await screen.findByText("京子だよ。");
    expect(send).toHaveBeenCalledWith(
      expect.objectContaining({ partner_name: "京子" }),
    );
    await vi.waitFor(() =>
      expect(speak).toHaveBeenCalledWith(
        expect.objectContaining({
          mode: TTSMode.CLONE,
          name: "Kyoko",
          ref: "Calm",
        }),
      ),
    );
    fireEvent.click(screen.getByRole("button", { name: "Study with Tutor" }));
    const tutor = within(screen.getByRole("complementary", { name: "Tutor" }));
    expect(
      await tutor.findByText("The partner introduces herself."),
    ).toBeVisible();
    expect(explain).toHaveBeenCalledWith(
      expect.objectContaining({
        messages: [
          { role: ChatRole.USER, content: "こんにちは" },
          { role: ChatRole.ASSISTANT, content: "京子だよ。" },
        ],
      }),
    );
  });

  it("explains when no saved profiles are available", async () => {
    render(<Chat />);
    selectOption("Partner voice", "Saved clone profile");
    expect(
      await screen.findByText(/No saved clone profiles/),
    ).toBeInTheDocument();
  });

  it("shows the uploaded learner picture and saved clone picture beside messages", async () => {
    mockAvatarCrop();
    const file = new File(["image"], "photo.webp", { type: "image/webp" });
    profiles.mockResolvedValue([
      {
        id: "yui",
        name: "Yui",
        japanese_name: "ゆい",
        has_avatar: true,
        moods: [
          { id: "calm", mood: "Calm", transcript: "", recipe: EMPTY_RECIPE },
        ],
      },
    ]);
    send.mockResolvedValue("ゆいだよ。");
    render(<Chat />);
    const control = await screen.findByLabelText("Your profile picture");
    await vi.waitFor(() => expect(control).toBeEnabled());
    fireEvent.change(control, { target: { files: [file] } });
    confirmAvatarCrop();
    expect(
      await screen.findByAltText("Your profile picture preview"),
    ).toHaveAttribute("src", "/api/speech/learner/avatar?revision=1");
    expect(uploadLearnerAvatar).toHaveBeenCalledWith(croppedAvatar());
    selectOption("Partner voice", "Saved clone profile");
    await screen.findByRole("option", { name: "Yui (ゆい)" });
    submit("名前は何？");
    await screen.findByText("ゆいだよ。");
    const thread = screen.getByRole("log");
    expect(within(thread).getByAltText("Your avatar")).toHaveAttribute(
      "src",
      "/api/speech/learner/avatar?revision=1",
    );
    expect(within(thread).getByAltText("Yui (ゆい) avatar")).toHaveAttribute(
      "src",
      "/api/speech/profiles/yui/avatar",
    );
    fireEvent.click(screen.getByRole("button", { name: "Session setup" }));
    fireEvent.click(
      screen.getByRole("button", { name: "Remove your profile picture" }),
    );
    await vi.waitFor(() =>
      expect(
        within(thread).queryByAltText("Your avatar"),
      ).not.toBeInTheDocument(),
    );
    expect(deleteLearnerAvatar).toHaveBeenCalledOnce();
  });

  it("keeps generated and learner avatars as badges when no photo is present", async () => {
    mockAvatarCrop();
    vi.mocked(uploadLearnerAvatar).mockRejectedValue(
      new Error("Invalid image"),
    );
    send.mockResolvedValue("こんにちは。");
    render(<Chat />);
    const control = await screen.findByLabelText("Your profile picture");
    await vi.waitFor(() => expect(control).toBeEnabled());
    fireEvent.change(control, {
      target: { files: [new File(["bad"], "bad.png")] },
    });
    confirmAvatarCrop();
    expect(await screen.findByText("Invalid image")).toBeInTheDocument();
    submit("こんばんは");
    await screen.findByText("こんにちは。");
    const thread = screen.getByRole("log");
    expect(
      within(thread).getByRole("img", { name: "Your avatar" }).tagName,
    ).toBe("SPAN");
    expect(within(thread).getAllByRole("img")).toHaveLength(2);
    expect(within(thread).queryByAltText(/avatar/)).not.toBeInTheDocument();
  });

  it("reports profile fetch errors without blocking generated voices", async () => {
    profiles.mockRejectedValue(new Error("Unavailable"));
    send.mockResolvedValue("こんにちは。");
    render(<Chat />);
    selectOption("Partner voice", "Saved clone profile");
    expect(
      await screen.findByText(/Could not load saved clone profiles/),
    ).toBeInTheDocument();
    selectOption("Partner voice", "Generated voice");
    submit("名前は何？");
    await screen.findByText("こんにちは。");
    expect(send).toHaveBeenCalledWith(
      expect.objectContaining({ partner_name: expect.any(String) }),
    );
  });

  it("shows listening feedback and supports Alt+M, Space, and Escape shortcuts", async () => {
    capabilities.mockResolvedValue({ chat: true, tts: true, stt: true });
    transcribe.mockResolvedValue(transcription("こんにちは"));
    send.mockResolvedValue("こんにちは！");
    await act(async () => {
      render(<Chat />);
    });
    await screen.findByRole("button", { name: "Start recording" });

    // Alt+M starts recording even when focus is inside the message input
    const input = screen.getByRole("textbox", { name: "Message" });
    input.focus();
    fireEvent.keyDown(input, { code: "KeyM", key: "m", altKey: true });
    expect(screen.getByRole("status")).toHaveTextContent("Listening");
    expect(screen.getByRole("status")).toHaveTextContent("0:00");

    // Space while typing inside the message input should NOT toggle recording
    fireEvent.keyDown(input, { code: "Space", key: " " });
    expect(screen.getByRole("status")).toHaveTextContent("Listening");

    // Escape cancels recording without transcribing or sending
    fireEvent.keyDown(window, { code: "Escape", key: "Escape" });
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(transcribe).not.toHaveBeenCalled();

    // Space outside inputs toggles recording on and off to send
    input.blur();
    fireEvent.keyDown(document.body, { code: "Space", key: " " });
    expect(screen.getByRole("status")).toHaveTextContent("Listening");
    fireEvent.keyDown(document.body, { code: "Space", key: " " });

    await screen.findByText("こんにちは！");
    expect(transcribe).toHaveBeenCalledTimes(1);
    expect(send).toHaveBeenCalledTimes(1);
  });

  it("ignores keyboard shortcuts while IME composition is active", async () => {
    capabilities.mockResolvedValue({ chat: true, tts: true, stt: true });
    await act(async () => {
      render(<Chat />);
    });
    await screen.findByRole("button", { name: "Start recording" });

    fireEvent.keyDown(window, {
      code: "KeyM",
      key: "m",
      altKey: true,
      isComposing: true,
    });
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("uses the settings chosen while recording", async () => {
    capabilities.mockResolvedValue({ chat: true, tts: true, stt: true });
    transcribe.mockResolvedValue(transcription("はい"));
    send.mockResolvedValue("うん。");
    render(<Chat />);

    fireEvent.click(
      await screen.findByRole("button", { name: "Start recording" }),
    );
    selectOption("JLPT Level", JLPTLevel.N2);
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

    expect(
      await screen.findByRole("button", { name: "Play reply" }),
    ).toBeDisabled();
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
