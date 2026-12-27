import { useState, FunctionComponent, useRef, useEffect } from "react";
import {
  ChatRole,
  JLPTLevel,
  sendTutorChat,
  TutorMode,
  TutorRegister,
  type TutorMessage,
} from "../../api/llm";
import styles from "./Chat.module.css";

type ChatEntry = TutorMessage | { error: string };

const Chat: FunctionComponent = () => {
  const [entries, setEntries] = useState<ChatEntry[]>([]);
  const [jlptLevel, setJlptLevel] = useState(JLPTLevel.N5);
  const [register, setRegister] = useState(TutorRegister.CASUAL);
  const [mode, setMode] = useState(TutorMode.EVERYDAY);
  const [targetItem, setTargetItem] = useState("");
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const messagesRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const container = messagesRef.current;
    if (container) container.scrollTop = container.scrollHeight;
  }, [entries]);

  const handleSendMessage = async () => {
    const text = input.trim();
    if (!text || isLoading) return;

    const nextEntries: ChatEntry[] = [
      ...entries,
      { role: ChatRole.USER, content: text },
    ];
    setEntries(nextEntries);
    setInput("");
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
      setEntries((prev) => [...prev, { error: `Error: ${message}` }]);
    } finally {
      setIsLoading(false);
    }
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
          disabled={isLoading || (!entries.length && !input)}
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
                <p>{entry.content}</p>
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

      <div className={styles.chatInputArea}>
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
          disabled={!input.trim() || isLoading}
        >
          {isLoading ? "..." : "Send"}
        </button>
      </div>
    </div>
  );
};

export default Chat;
