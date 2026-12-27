import { useState, FunctionComponent, useRef, useEffect } from "react";
import {
  ChatRole,
  JLPTLevel,
  sendTutorChat,
  TutorMode,
  TutorRegister,
  type TutorMessage,
} from "../../api/llm";
import { toApiError } from "../../api/client";
import { transcribeSpeech } from "../../api/speech";
import { fetchCapabilities } from "../../api/system";
import AudioRecorder from "../AudioRecorder/AudioRecorder";
import TutorReplyPlayer from "../TTS/TutorReplyPlayer";
import styles from "./Chat.module.css";

type ChatEntry = TutorMessage | { error: string };

enum VoiceStatus {
  IDLE = "idle",
  RECORDING = "recording",
  TRANSCRIBING = "transcribing",
}

const Chat: FunctionComponent = () => {
  const [entries, setEntries] = useState<ChatEntry[]>([]);
  const [jlptLevel, setJlptLevel] = useState(JLPTLevel.N5);
  const [register, setRegister] = useState(TutorRegister.CASUAL);
  const [mode, setMode] = useState(TutorMode.EVERYDAY);
  const [targetItem, setTargetItem] = useState("");
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [canSpeak, setCanSpeak] = useState(false);
  const [voiceStatus, setVoiceStatus] = useState(VoiceStatus.IDLE);
  const messagesRef = useRef<HTMLDivElement>(null);
  const isBusy = isLoading || voiceStatus !== VoiceStatus.IDLE;

  useEffect(() => {
    void fetchCapabilities().then(({ stt }) => setCanSpeak(stt === true));
  }, []);

  useEffect(() => {
    const container = messagesRef.current;
    if (container) container.scrollTop = container.scrollHeight;
  }, [entries]);

  const addError = (message: string) => {
    setEntries((prev) => [...prev, { error: `Error: ${message}` }]);
  };

  const sendMessage = async (text: string) => {
    const nextEntries: ChatEntry[] = [
      ...entries,
      { role: ChatRole.USER, content: text },
    ];
    setEntries(nextEntries);
    setIsLoading(true);

    try {
      const content = await sendTutorChat({
        messages: nextEntries.filter(
          (entry): entry is TutorMessage => "role" in entry,
        ),
        jlpt_level: jlptLevel,
        register,
        mode,
        ...(mode !== TutorMode.EVERYDAY && targetItem.trim()
          ? { target_item: targetItem.trim() }
          : {}),
      });
      setEntries((prev) => [...prev, { role: ChatRole.ASSISTANT, content }]);
    } catch (error: unknown) {
      const message =
        error instanceof Error ? error.message : "An unexpected error occurred";
      addError(message);
    } finally {
      setIsLoading(false);
    }
  };

  // The recorder keeps the callbacks from when recording started.
  const sendRef = useRef(sendMessage);
  sendRef.current = sendMessage;

  const handleRecorded = async (audio: Blob) => {
    setVoiceStatus(VoiceStatus.TRANSCRIBING);
    try {
      const { text } = await transcribeSpeech(audio);
      void sendRef.current(text);
    } catch (error: unknown) {
      addError(toApiError(error, "Transcription failed").message);
    } finally {
      setVoiceStatus(VoiceStatus.IDLE);
    }
  };

  const handleSendMessage = () => {
    const text = input.trim();
    if (!text || isBusy) return;
    setInput("");
    void sendMessage(text);
  };

  const handleKeyPress = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" && !e.nativeEvent.isComposing) {
      handleSendMessage();
    }
  };

  return (
    <div className={styles.chatArea}>
      <h1 className={styles.header}>Japanese Tutor</h1>

      <div className={styles.controls}>
        <label>
          JLPT Level
          <select
            value={jlptLevel}
            onChange={(e) => setJlptLevel(e.target.value as JLPTLevel)}
          >
            {Object.values(JLPTLevel).map((level) => (
              <option key={level} value={level}>
                {level}
              </option>
            ))}
          </select>
        </label>
        <label>
          Register
          <select
            value={register}
            onChange={(e) => setRegister(e.target.value as TutorRegister)}
          >
            <option value={TutorRegister.CASUAL}>Casual</option>
            <option value={TutorRegister.PROFESSIONAL}>Professional</option>
          </select>
        </label>
        <label>
          Mode
          <select
            value={mode}
            onChange={(e) => {
              setMode(e.target.value as TutorMode);
              setTargetItem("");
            }}
          >
            <option value={TutorMode.EVERYDAY}>Everyday</option>
            <option value={TutorMode.VOCABULARY}>Vocabulary</option>
            <option value={TutorMode.GRAMMAR}>Grammar</option>
          </select>
        </label>
        {mode !== TutorMode.EVERYDAY && (
          <label>
            Target (optional)
            <input
              value={targetItem}
              onChange={(e) => setTargetItem(e.target.value)}
            />
          </label>
        )}
        <button
          type="button"
          disabled={isBusy || (!entries.length && !input)}
          onClick={() => {
            setEntries([]);
            setInput("");
          }}
        >
          New Session
        </button>
      </div>

      <div
        ref={messagesRef}
        className={styles.chatMessages}
        role="log"
        aria-label="Tutor conversation"
      >
        {entries.length === 0 && (
          <div className={styles.emptyState}>
            <p>Start a conversation!</p>
          </div>
        )}
        {entries.map((entry, index) => (
          <div
            key={index}
            className={`${styles.message} ${"role" in entry && entry.role === ChatRole.USER ? styles.user : styles.assistant}`}
          >
            <div className={styles.messageContent}>
              {"error" in entry ? (
                <p role="alert">{entry.error}</p>
              ) : (
                <>
                  <p>{entry.content}</p>
                  {entry.role === ChatRole.ASSISTANT && (
                    <TutorReplyPlayer
                      className={styles.replyAudio}
                      text={entry.content}
                      autoPlay={index === entries.length - 1}
                      disabled={voiceStatus === VoiceStatus.RECORDING}
                    />
                  )}
                </>
              )}
            </div>
          </div>
        ))}
        {isLoading && (
          <div className={`${styles.message} ${styles.assistant}`}>
            <div className={styles.messageContent}>
              <div className={styles.loadingDots}>
                <span></span>
                <span></span>
                <span></span>
              </div>
            </div>
          </div>
        )}
      </div>

      {voiceStatus === VoiceStatus.TRANSCRIBING && (
        <p className={styles.voiceStatus} role="status">
          Transcribing...
        </p>
      )}

      <div className={styles.chatInputArea}>
        {canSpeak && (
          <AudioRecorder
            onStart={() => setVoiceStatus(VoiceStatus.RECORDING)}
            onRecorded={(audio) => void handleRecorded(audio)}
            onError={(message) => {
              setVoiceStatus(VoiceStatus.IDLE);
              addError(message);
            }}
            disabled={isBusy}
          />
        )}
        <input
          aria-label="Message"
          className={styles.chatInput}
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyPress}
          placeholder="Type your message..."
          disabled={isLoading}
        />
        <button
          className={styles.sendButton}
          onClick={handleSendMessage}
          disabled={!input.trim() || isBusy}
        >
          {isLoading ? "..." : "Send"}
        </button>
      </div>
    </div>
  );
};

export default Chat;
