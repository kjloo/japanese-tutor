import {
  useState,
  FunctionComponent,
  useRef,
  useEffect,
  useCallback,
} from "react";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import {
  faBookOpen,
  faChevronDown,
  faChevronUp,
  faPaperPlane,
  faRotateRight,
  faSliders,
} from "@fortawesome/free-solid-svg-icons";
import {
  ChatRole,
  explainPartnerReply,
  JLPTLevel,
  sendTutorChat,
  TutorMode,
  TutorRegister,
  type TutorMessage,
} from "../../api/llm";
import { toApiError } from "../../api/client";
import {
  deleteLearnerAvatar,
  fetchLearnerAvatarStatus,
  fetchProfiles,
  learnerAvatarUrl,
  transcribeSpeech,
  TTSMode,
  uploadLearnerAvatar,
  voiceProfileAvatarUrl,
  type VoiceProfile,
} from "../../api/speech";
import {
  CLONE_NAMES_REQUIRED,
  cloneProfileLabel,
  hasCloneNames,
} from "../../api/speech/profileNames";
import { fetchCapabilities } from "../../api/system";
import AudioRecorder, {
  AudioRecorderHandle,
  MAX_RECORDING_MS,
} from "../AudioRecorder/AudioRecorder";
import { Avatar, AvatarUpload } from "../Avatar/Avatar";
import { AnkiSource } from "../../types/AnkiTypes";
import AnkiExporter from "../AnkiExporter/AnkiExporter";
import TutorReplyPlayer from "../TTS/TutorReplyPlayer";
import TutorPanel, { type TutorLessonState } from "./TutorPanel";
import {
  makeSessionVoice,
  resolvePartnerVoice,
  type PartnerVoice,
} from "./partnerVoice";
import styles from "./Chat.module.css";

type ChatEntry =
  | { role: ChatRole.USER; content: string }
  | {
      role: ChatRole.ASSISTANT;
      content: string;
      voice: PartnerVoice;
      getSessionVoiceId?: () => Promise<string>;
    }
  | { error: string };

const VOICE_OPTIONS = [
  { value: TTSMode.GENERATE, label: "Generated voice" },
  { value: TTSMode.CLONE, label: "Saved clone profile" },
];

enum VoiceStatus {
  IDLE = "idle",
  RECORDING = "recording",
  TRANSCRIBING = "transcribing",
}

const MODE_OPTIONS: {
  value: TutorMode;
  label: string;
  description: string;
}[] = [
  {
    value: TutorMode.EVERYDAY,
    label: "Everyday",
    description: "Natural conversation at your level",
  },
  {
    value: TutorMode.VOCABULARY,
    label: "Vocabulary",
    description: "Weave new words into conversation",
  },
  {
    value: TutorMode.GRAMMAR,
    label: "Grammar",
    description: "Practice a pattern in context",
  },
];

const REGISTER_OPTIONS: { value: TutorRegister; label: string }[] = [
  { value: TutorRegister.CASUAL, label: "Casual" },
  { value: TutorRegister.PROFESSIONAL, label: "Professional" },
];

const MAX_RECORDING_SECONDS = Math.floor(MAX_RECORDING_MS / 1000);

function formatDuration(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  return `${mins}:${secs.toString().padStart(2, "0")}`;
}

function formatSessionTitle(
  mode: TutorMode,
  register: TutorRegister,
  jlptLevel: JLPTLevel,
  targetItem: string,
): string {
  const trimmedTarget = targetItem.trim();
  if (mode === TutorMode.EVERYDAY) {
    const registerLabel =
      register === TutorRegister.PROFESSIONAL ? "Professional" : "Casual";
    return `${registerLabel} Everyday · ${jlptLevel}`;
  }
  const modeLabel = mode === TutorMode.VOCABULARY ? "Vocabulary" : "Grammar";
  if (trimmedTarget) {
    return `${modeLabel}: ${trimmedTarget} · ${jlptLevel}`;
  }
  return `${modeLabel} Practice · ${jlptLevel}`;
}

function toTutorMessages(entries: ChatEntry[]): TutorMessage[] {
  return entries.flatMap((entry) =>
    "role" in entry ? [{ role: entry.role, content: entry.content }] : [],
  );
}

function isInteractiveTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable) return true;
  const tag = target.tagName;
  return (
    tag === "INPUT" ||
    tag === "TEXTAREA" ||
    tag === "SELECT" ||
    tag === "BUTTON" ||
    tag === "A"
  );
}

const Chat: FunctionComponent = () => {
  const [entries, setEntries] = useState<ChatEntry[]>([]);
  const [jlptLevel, setJlptLevel] = useState(JLPTLevel.N5);
  const [register, setRegister] = useState(TutorRegister.CASUAL);
  const [mode, setMode] = useState(TutorMode.EVERYDAY);
  const [targetItem, setTargetItem] = useState("");
  const [isSetupOpen, setIsSetupOpen] = useState(true);
  const [isTutorOpen, setIsTutorOpen] = useState(false);
  const [selectedReplyIndex, setSelectedReplyIndex] = useState<number>();
  const [lessons, setLessons] = useState<
    Record<number, TutorLessonState | undefined>
  >({});
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [canSpeak, setCanSpeak] = useState(false);
  const [voiceStatus, setVoiceStatus] = useState(VoiceStatus.IDLE);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [voiceMode, setVoiceMode] = useState(TTSMode.GENERATE);
  const [generated, setGenerated] = useState(() => makeSessionVoice());
  const [profiles, setProfiles] = useState<VoiceProfile[]>();
  const [profileLoadFailed, setProfileLoadFailed] = useState(false);
  const [profileId, setProfileId] = useState("");
  const [moodId, setMoodId] = useState("");
  const [hasLearnerAvatar, setHasLearnerAvatar] = useState(false);
  const [learnerAvatarRevision, setLearnerAvatarRevision] = useState(0);
  const [learnerAvatarBusy, setLearnerAvatarBusy] = useState(true);
  const [learnerAvatarError, setLearnerAvatarError] = useState("");
  const learnerPicture = hasLearnerAvatar
    ? learnerAvatarUrl(learnerAvatarRevision)
    : undefined;
  const messagesRef = useRef<HTMLDivElement>(null);
  const recorderRef = useRef<AudioRecorderHandle>(null);
  const sessionVersion = useRef(0);
  const isBusy = isLoading || voiceStatus !== VoiceStatus.IDLE;
  const isRecording = voiceStatus === VoiceStatus.RECORDING;
  const selectedReply =
    selectedReplyIndex === undefined ? undefined : entries[selectedReplyIndex];

  const target = mode !== TutorMode.EVERYDAY ? targetItem.trim() : "";
  const usableProfiles = profiles?.filter(hasCloneNames);
  const profile =
    usableProfiles?.find((item) => item.id === profileId) ??
    usableProfiles?.[0];
  const hasIncompleteProfiles = profiles?.some((item) => !hasCloneNames(item));
  const mood =
    profile?.moods.find((item) => item.id === moodId) ?? profile?.moods[0];
  const partner = resolvePartnerVoice(
    voiceMode,
    generated.voice,
    profile,
    mood?.id,
  );
  const hasPartner = !!partner;

  useEffect(() => {
    void fetchCapabilities().then(({ stt }) => setCanSpeak(stt === true));
  }, []);

  useEffect(() => {
    let active = true;
    void fetchProfiles().then(
      (saved) => {
        if (active) setProfiles(saved);
      },
      () => {
        if (active) setProfileLoadFailed(true);
      },
    );
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const container = messagesRef.current;
    if (container) container.scrollTop = container.scrollHeight;
  }, [entries]);

  useEffect(() => {
    let active = true;
    void fetchLearnerAvatarStatus()
      .then(
        ({ has_avatar }) => {
          if (active) setHasLearnerAvatar(has_avatar);
        },
        () => {
          if (active)
            setLearnerAvatarError("Could not load your profile picture.");
        },
      )
      .finally(() => {
        if (active) setLearnerAvatarBusy(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function changeLearnerAvatar(file?: File) {
    setLearnerAvatarBusy(true);
    setLearnerAvatarError("");
    try {
      if (file) {
        const { has_avatar } = await uploadLearnerAvatar(file);
        setHasLearnerAvatar(has_avatar);
        setLearnerAvatarRevision((value) => value + 1);
      } else {
        await deleteLearnerAvatar();
        setHasLearnerAvatar(false);
      }
    } catch (failure) {
      setLearnerAvatarError(
        toApiError(failure, "Could not update your profile picture.").message,
      );
    } finally {
      setLearnerAvatarBusy(false);
    }
  }

  const addError = (message: string) => {
    setEntries((prev) => [...prev, { error: `Error: ${message}` }]);
  };

  const sendMessage = async (text: string) => {
    if (!partner) return;
    const isFirstMessage = entries.length === 0;
    const nextEntries: ChatEntry[] = [
      ...entries,
      { role: ChatRole.USER, content: text },
    ];
    setEntries(nextEntries);
    if (isFirstMessage) {
      setIsSetupOpen(false);
    }
    setIsLoading(true);

    try {
      const content = await sendTutorChat({
        messages: toTutorMessages(nextEntries),
        jlpt_level: jlptLevel,
        register,
        mode,
        partner_name: partner.japaneseName,
        ...(target ? { target_item: target } : {}),
      });
      setEntries((prev) => [
        ...prev,
        {
          role: ChatRole.ASSISTANT,
          content,
          voice: partner,
          getSessionVoiceId:
            partner.mode === TTSMode.GENERATE
              ? generated.getSessionVoiceId
              : undefined,
        },
      ]);
    } catch (error: unknown) {
      const message =
        error instanceof Error ? error.message : "An unexpected error occurred";
      addError(message);
    } finally {
      setIsLoading(false);
    }
  };

  const fetchLesson = async (index: number) => {
    const version = sessionVersion.current;
    const setLesson = (state: TutorLessonState) => {
      if (sessionVersion.current === version) {
        setLessons((current) => ({ ...current, [index]: state }));
      }
    };
    setLesson({ status: "loading" });
    try {
      const lesson = await explainPartnerReply({
        messages: toTutorMessages(entries.slice(0, index + 1)),
        jlpt_level: jlptLevel,
        register,
        mode,
        ...(target ? { target_item: target } : {}),
      });
      setLesson({ status: "ready", lesson });
    } catch (error: unknown) {
      setLesson({
        status: "error",
        message: toApiError(error, "Lesson unavailable").message,
      });
    }
  };

  const studyReply = (index: number) => {
    setSelectedReplyIndex(index);
    setIsTutorOpen(true);
    if (!lessons[index]) void fetchLesson(index);
  };

  const startNewSession = () => {
    sessionVersion.current++;
    setEntries([]);
    setInput("");
    setSelectedReplyIndex(undefined);
    setLessons({});
    setGenerated((previous) => makeSessionVoice(previous.voice));
  };

  // The recorder keeps the callbacks from when recording started.
  const sendRef = useRef(sendMessage);
  sendRef.current = sendMessage;

  const handleRecorded = async (audio: Blob) => {
    setVoiceStatus(VoiceStatus.TRANSCRIBING);
    setElapsedSeconds(0);
    try {
      const { text } = await transcribeSpeech(audio);
      void sendRef.current(text);
    } catch (error: unknown) {
      addError(toApiError(error, "Transcription failed").message);
    } finally {
      setVoiceStatus(VoiceStatus.IDLE);
    }
  };

  const handleRecordingCancelled = useCallback(() => {
    setVoiceStatus(VoiceStatus.IDLE);
    setElapsedSeconds(0);
  }, []);

  useEffect(() => {
    if (!canSpeak) return;

    const handleGlobalKeyDown = (event: KeyboardEvent) => {
      if (event.isComposing || event.repeat) return;

      if (event.code === "Escape" && isRecording) {
        event.preventDefault();
        recorderRef.current?.cancel();
        return;
      }

      const isAltM =
        event.code === "KeyM" &&
        event.altKey &&
        !event.ctrlKey &&
        !event.metaKey &&
        !event.shiftKey;

      const isSpaceOutsideInputs =
        event.code === "Space" &&
        !event.altKey &&
        !event.ctrlKey &&
        !event.metaKey &&
        !event.shiftKey &&
        !isInteractiveTarget(event.target) &&
        !isInteractiveTarget(document.activeElement);

      if (isAltM || isSpaceOutsideInputs) {
        if (!isRecording && (isBusy || !hasPartner)) return;
        event.preventDefault();
        recorderRef.current?.toggle();
      }
    };

    window.addEventListener("keydown", handleGlobalKeyDown);
    return () => window.removeEventListener("keydown", handleGlobalKeyDown);
  }, [canSpeak, hasPartner, isBusy, isRecording]);

  const handleSendMessage = () => {
    const text = input.trim();
    if (!text || isBusy || !partner) return;
    setInput("");
    void sendMessage(text);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" && !e.nativeEvent.isComposing) {
      handleSendMessage();
    }
  };

  const sessionTitle = formatSessionTitle(
    mode,
    register,
    jlptLevel,
    targetItem,
  );
  const targetPlaceholder =
    mode === TutorMode.VOCABULARY
      ? "e.g. 忘れ物 — or leave blank"
      : "e.g. 〜てみる — or leave blank";

  return (
    <div
      className={`${styles.chatArea} ${isTutorOpen ? styles.chatAreaWithTutor : ""}`}
    >
      <header className={styles.header}>
        <div className={styles.titleGroup}>
          <span className={styles.eyebrow}>
            Conversation Partner
            {partner ? (
              <>
                {" "}
                · <span>{partner.displayName}</span>
              </>
            ) : null}
          </span>
          <h1 className={styles.sessionTitle}>{sessionTitle}</h1>
        </div>

        <div className={styles.headerActions}>
          <button
            type="button"
            className={`${styles.headerButton} ${isTutorOpen ? styles.headerButtonActive : ""}`}
            aria-expanded={isTutorOpen}
            aria-controls="tutor-lesson-panel"
            onClick={() => setIsTutorOpen((open) => !open)}
          >
            <FontAwesomeIcon icon={faBookOpen} />
            <span>{isTutorOpen ? "Hide tutor" : "Tutor"}</span>
          </button>
          <button
            type="button"
            className={`${styles.headerButton} ${isSetupOpen ? styles.headerButtonActive : ""}`}
            aria-expanded={isSetupOpen}
            aria-controls="session-setup-panel"
            onClick={() => setIsSetupOpen((open) => !open)}
          >
            <FontAwesomeIcon icon={faSliders} />
            <span>{isSetupOpen ? "Hide setup" : "Session setup"}</span>
            <FontAwesomeIcon icon={isSetupOpen ? faChevronUp : faChevronDown} />
          </button>
          <button
            type="button"
            className={styles.headerButton}
            disabled={isBusy || (!entries.length && !input)}
            onClick={startNewSession}
          >
            <FontAwesomeIcon icon={faRotateRight} />
            <span>New Session</span>
          </button>
        </div>
      </header>

      {isSetupOpen && (
        <section
          id="session-setup-panel"
          className={styles.setupPanel}
          aria-label="Session setup"
        >
          <h2 className={styles.setupPrompt}>What do you want to practice?</h2>

          <div className={styles.modeGrid} role="radiogroup" aria-label="Mode">
            {MODE_OPTIONS.map((option) => {
              const selected = mode === option.value;
              return (
                <button
                  key={option.value}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  aria-label={option.label}
                  className={`${styles.modeCard} ${selected ? styles.modeCardSelected : ""}`}
                  onClick={() => {
                    setMode(option.value);
                    setTargetItem("");
                  }}
                >
                  <span className={styles.modeTitle}>{option.label}</span>
                  <span className={styles.modeDescription}>
                    {option.description}
                  </span>
                </button>
              );
            })}
          </div>

          <div className={styles.setupOptionsRow}>
            <div className={styles.optionGroup}>
              <span className={styles.optionLabel} id="jlpt-level-label">
                JLPT Level
              </span>
              <div
                className={styles.pillGroup}
                role="radiogroup"
                aria-labelledby="jlpt-level-label"
              >
                {Object.values(JLPTLevel).map((level) => {
                  const selected = jlptLevel === level;
                  return (
                    <button
                      key={level}
                      type="button"
                      role="radio"
                      aria-checked={selected}
                      className={`${styles.pillButton} ${selected ? styles.pillButtonSelected : ""}`}
                      onClick={() => setJlptLevel(level)}
                    >
                      {level}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className={styles.optionGroup}>
              <span className={styles.optionLabel} id="register-label">
                Register
              </span>
              <div
                className={styles.pillGroup}
                role="radiogroup"
                aria-labelledby="register-label"
              >
                {REGISTER_OPTIONS.map((option) => {
                  const selected = register === option.value;
                  return (
                    <button
                      key={option.value}
                      type="button"
                      role="radio"
                      aria-checked={selected}
                      className={`${styles.pillButton} ${selected ? styles.pillButtonSelected : ""}`}
                      onClick={() => setRegister(option.value)}
                    >
                      {option.label}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          {mode !== TutorMode.EVERYDAY && (
            <label className={styles.targetField}>
              <span>Target (optional)</span>
              <input
                className={styles.targetInput}
                type="text"
                value={targetItem}
                onChange={(e) => setTargetItem(e.target.value)}
                placeholder={targetPlaceholder}
              />
            </label>
          )}

          <AvatarUpload
            label="Your profile picture"
            src={learnerPicture}
            disabled={learnerAvatarBusy}
            onUpload={(file) => void changeLearnerAvatar(file)}
            onRemove={() => void changeLearnerAvatar()}
          />
          {learnerAvatarError && (
            <p className={styles.voiceNotice} role="alert">
              {learnerAvatarError}
            </p>
          )}

          <fieldset className={styles.voiceSetup} disabled={isBusy}>
            <legend className={styles.optionLabel}>
              Conversation Partner voice
            </legend>
            <div
              className={styles.pillGroup}
              role="radiogroup"
              aria-label="Partner voice"
            >
              {VOICE_OPTIONS.map((option) => (
                <button
                  key={option.value}
                  type="button"
                  role="radio"
                  aria-checked={voiceMode === option.value}
                  className={`${styles.pillButton} ${voiceMode === option.value ? styles.pillButtonSelected : ""}`}
                  onClick={() => setVoiceMode(option.value)}
                >
                  {option.label}
                </button>
              ))}
            </div>
            {voiceMode === TTSMode.GENERATE ? (
              <div className={styles.voiceDetails}>
                <div>
                  <strong>{partner?.displayName}</strong>
                  <p>{generated.voice.instruct}</p>
                </div>
                <button
                  type="button"
                  className={styles.headerButton}
                  onClick={() =>
                    setGenerated((previous) => makeSessionVoice(previous.voice))
                  }
                >
                  New voice
                </button>
              </div>
            ) : profiles?.length ? (
              <div className={styles.voiceDetails}>
                <label className={styles.voiceField}>
                  Saved profile
                  <select
                    className={styles.targetInput}
                    value={profile?.id ?? ""}
                    onChange={(event) => {
                      setProfileId(event.target.value);
                      setMoodId("");
                    }}
                  >
                    {!profile && (
                      <option value="" disabled>
                        No usable saved clones
                      </option>
                    )}
                    {profiles?.map((item) => (
                      <option
                        key={item.id}
                        value={item.id}
                        disabled={!hasCloneNames(item)}
                      >
                        {cloneProfileLabel(item)}
                      </option>
                    ))}
                  </select>
                </label>
                {mood ? (
                  <label className={styles.voiceField}>
                    Mood
                    <select
                      className={styles.targetInput}
                      value={mood.id}
                      onChange={(event) => setMoodId(event.target.value)}
                    >
                      {profile.moods.map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.mood}
                        </option>
                      ))}
                    </select>
                  </label>
                ) : (
                  profile && (
                    <p className={styles.voiceNotice}>
                      This profile has no saved moods.
                    </p>
                  )
                )}
                {hasIncompleteProfiles && (
                  <p className={styles.voiceNotice} role="status">
                    {CLONE_NAMES_REQUIRED}
                  </p>
                )}
              </div>
            ) : (
              <p className={styles.voiceNotice} role="status">
                {profileLoadFailed
                  ? "Could not load saved clone profiles. You can still use a generated voice."
                  : profiles
                    ? "No saved clone profiles yet. Create one in Text-to-Speech or choose a generated voice."
                    : "Loading saved clone profiles…"}
              </p>
            )}
          </fieldset>
        </section>
      )}

      <div
        ref={messagesRef}
        className={styles.chatMessages}
        role="log"
        aria-label="Conversation Partner chat"
      >
        {entries.length === 0 && (
          <div className={styles.emptyState}>
            <p className={styles.emptyTitle}>Start a conversation</p>
            <p className={styles.emptySubtitle}>
              {canSpeak
                ? "Type in Japanese below or press Alt+M to speak."
                : "Type in Japanese below to begin."}
            </p>
          </div>
        )}
        {entries.map((entry, index) => {
          const isError = "error" in entry;
          const isUser = !isError && entry.role === ChatRole.USER;
          const lesson = lessons[index];
          const voice =
            !isError && entry.role === ChatRole.ASSISTANT
              ? entry.voice
              : undefined;
          const cloneId =
            voice?.mode === TTSMode.CLONE ? voice.profileId : undefined;
          const clonePicture =
            cloneId &&
            profiles?.some((item) => item.id === cloneId && item.has_avatar)
              ? voiceProfileAvatarUrl(cloneId)
              : undefined;
          return (
            <div
              key={index}
              className={`${styles.message} ${isUser ? styles.user : styles.assistant}`}
            >
              {!isError && (
                <Avatar
                  name={voice?.japaneseName ?? "You"}
                  label={voice ? `${voice.displayName} avatar` : "Your avatar"}
                  src={isUser ? learnerPicture : clonePicture}
                />
              )}
              <div
                className={`${styles.messageContent} ${isError ? styles.errorBubble : ""}`}
              >
                {isError ? (
                  <p role="alert">{entry.error}</p>
                ) : (
                  <>
                    <p>{entry.content}</p>
                    {entry.role === ChatRole.ASSISTANT && (
                      <TutorReplyPlayer
                        className={styles.replyActions}
                        text={entry.content}
                        {...entry.voice}
                        getSessionVoiceId={entry.getSessionVoiceId}
                        autoPlay={index === entries.length - 1}
                        disabled={isRecording}
                      >
                        {(audioFilename?: string) => (
                          <>
                            <button
                              type="button"
                              className={styles.studyButton}
                              aria-pressed={selectedReplyIndex === index}
                              onClick={() => studyReply(index)}
                            >
                              <FontAwesomeIcon icon={faBookOpen} />
                              {selectedReplyIndex === index
                                ? "Studying"
                                : "Study with Tutor"}
                            </button>
                            {entry.content.trim() && (
                              <AnkiExporter
                                trigger
                                source={AnkiSource.CHAT}
                                sentence={entry.content}
                                audioFilename={audioFilename}
                                initialValues={{
                                  ...(lesson?.status === "ready" &&
                                  lesson.lesson.context
                                    ? { explanation: lesson.lesson.context }
                                    : {}),
                                }}
                              />
                            )}
                          </>
                        )}
                      </TutorReplyPlayer>
                    )}
                  </>
                )}
              </div>
            </div>
          );
        })}
        {isLoading && (
          <div className={`${styles.message} ${styles.assistant}`}>
            <div className={styles.messageContent}>
              <div
                className={styles.loadingDots}
                aria-label="Conversation Partner is replying"
              >
                <span></span>
                <span></span>
                <span></span>
              </div>
            </div>
          </div>
        )}
      </div>

      <div className={styles.composerArea}>
        {isRecording && (
          <div className={styles.listeningBar} role="status">
            <div className={styles.listeningLeft}>
              <span className={styles.listeningDot} aria-hidden="true" />
              <span className={styles.waveBars} aria-hidden="true">
                <span />
                <span />
                <span />
                <span />
              </span>
              <span>Listening...</span>
              <span className={styles.elapsedTime}>
                {formatDuration(elapsedSeconds)} /{" "}
                {formatDuration(MAX_RECORDING_SECONDS)}
              </span>
            </div>
            <button
              type="button"
              className={styles.cancelRecordingButton}
              aria-label="Cancel recording"
              onClick={() => recorderRef.current?.cancel()}
            >
              Cancel
            </button>
          </div>
        )}

        {voiceStatus === VoiceStatus.TRANSCRIBING && (
          <div className={styles.transcribingBar} role="status">
            Transcribing...
          </div>
        )}

        <div
          className={`${styles.composer} ${isRecording ? styles.composerRecording : ""}`}
        >
          <input
            aria-label="Message"
            className={styles.chatInput}
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={
              isRecording
                ? "Listening... press Alt+M to send or Esc to cancel"
                : "Message your conversation partner..."
            }
            disabled={isLoading}
          />
          {canSpeak && (
            <AudioRecorder
              ref={recorderRef}
              onStart={() => {
                setElapsedSeconds(0);
                setVoiceStatus(VoiceStatus.RECORDING);
              }}
              onRecorded={(audio) => void handleRecorded(audio)}
              onCancel={handleRecordingCancelled}
              onElapsedChange={setElapsedSeconds}
              onError={(message) => {
                setVoiceStatus(VoiceStatus.IDLE);
                setElapsedSeconds(0);
                addError(message);
              }}
              disabled={isBusy || !hasPartner}
              shortcutHint="Alt+M"
            />
          )}
          <button
            type="button"
            className={styles.sendButton}
            aria-label="Send"
            title="Send (Enter)"
            onClick={handleSendMessage}
            disabled={!input.trim() || isBusy || !hasPartner}
          >
            <FontAwesomeIcon icon={faPaperPlane} />
          </button>
        </div>

        <p className={styles.shortcutHint}>
          {canSpeak ? (
            isRecording ? (
              <>
                <kbd>Alt+M</kbd> stop &amp; send · <kbd>Esc</kbd> cancel
              </>
            ) : (
              <>
                <kbd>Alt+M</kbd> or <kbd>Space</kbd> to speak · <kbd>Enter</kbd>{" "}
                to send
              </>
            )
          ) : (
            <>
              <kbd>Enter</kbd> to send
            </>
          )}
        </p>
      </div>
      <TutorPanel
        key={selectedReplyIndex}
        open={isTutorOpen}
        quote={
          selectedReply && "content" in selectedReply
            ? selectedReply.content
            : undefined
        }
        state={
          selectedReplyIndex === undefined
            ? undefined
            : lessons[selectedReplyIndex]
        }
        onRetry={() => {
          if (selectedReplyIndex !== undefined)
            void fetchLesson(selectedReplyIndex);
        }}
      />
    </div>
  );
};

export default Chat;
