import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  faDownload,
  faPause,
  faPlay,
  faRotateRight,
  faSpinner,
} from "@fortawesome/free-solid-svg-icons";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import {
  generateSpeech,
  GenerateSpeechPayload,
  GenerateSpeechResult,
  TTSMode,
} from "../../api/speech";
import styles from "./TutorReplyPlayer.module.css";

enum PlaybackStatus {
  IDLE = "idle",
  LOADING = "loading",
  READY = "ready",
  PLAYING = "playing",
  ERROR = "error",
}

let pauseCurrentReply: (() => void) | undefined;

export interface TutorReplyPlayerProps {
  text: string;
  lang?: string;
  instruct?: string;
  mode?: TTSMode;
  profileName?: string;
  mood?: string;
  getSessionVoiceId?: () => Promise<string>;
  autoPlay?: boolean;
  disabled?: boolean;
  className?: string;
  children?: ReactNode | ((audioFilename?: string) => ReactNode);
}

interface ReplyAudioProps {
  payload: GenerateSpeechPayload;
  getSessionVoiceId?: () => Promise<string>;
  autoPlay: boolean;
  disabled: boolean;
  className?: string;
  children?: TutorReplyPlayerProps["children"];
}

function ReplyAudio({
  payload,
  getSessionVoiceId,
  autoPlay,
  disabled,
  className,
  children,
}: ReplyAudioProps) {
  const [status, setStatus] = useState(PlaybackStatus.IDLE);
  const [error, setError] = useState("");
  const [finished, setFinished] = useState(false);
  const [audio, setAudio] = useState<GenerateSpeechResult>();
  const media = useRef<HTMLAudioElement>(null);
  const payloadRef = useRef(payload);
  const cached = useRef<GenerateSpeechResult>();
  const pending = useRef(false);
  const active = useRef(false);
  const playAttempt = useRef(0);
  const autoStarted = useRef(false);
  const disabledRef = useRef(disabled);

  const ready = useCallback((ended: boolean) => {
    playAttempt.current += 1;
    setFinished(ended);
    setStatus(PlaybackStatus.READY);
  }, []);

  const pause = useCallback(() => {
    if (pauseCurrentReply === pause) pauseCurrentReply = undefined;
    media.current?.pause();
    ready(false);
  }, [ready]);

  useLayoutEffect(() => {
    active.current = true;
    const element = media.current;
    return () => {
      active.current = false;
      if (pauseCurrentReply === pause) pauseCurrentReply = undefined;
      if (cached.current) {
        element?.pause();
        URL.revokeObjectURL(cached.current.url);
      }
    };
  }, [pause]);

  useLayoutEffect(() => {
    disabledRef.current = disabled;
    if (disabled && pauseCurrentReply === pause) pause();
  }, [disabled, pause]);

  const play = useCallback(
    async (restart = false) => {
      const element = media.current;
      if (!element) return;
      if (pauseCurrentReply !== pause) pauseCurrentReply?.();
      pauseCurrentReply = pause;
      const attempt = ++playAttempt.current;
      setFinished(false);
      setStatus(PlaybackStatus.PLAYING);
      try {
        if (restart) element.currentTime = 0;
        await element.play();
      } catch {
        if (active.current && playAttempt.current === attempt) {
          if (pauseCurrentReply === pause) pauseCurrentReply = undefined;
          ready(false);
        }
      }
    },
    [pause, ready],
  );

  const listen = useCallback(async () => {
    if (pending.current) return;
    pending.current = true;
    setError("");
    setStatus(PlaybackStatus.LOADING);
    try {
      const sessionVoiceId = getSessionVoiceId
        ? await getSessionVoiceId()
        : undefined;
      if (!active.current) return;
      const result = await generateSpeech({
        ...payloadRef.current,
        ...(sessionVoiceId ? { session_voice_id: sessionVoiceId } : {}),
      });
      if (!active.current || !media.current) {
        URL.revokeObjectURL(result.url);
        return;
      }
      cached.current = result;
      media.current.src = result.url;
      setAudio(result);
      if (disabledRef.current) ready(false);
      else void play();
    } catch (failure) {
      if (active.current) {
        setError(
          failure instanceof Error
            ? failure.message || "Speech generation failed"
            : "Speech generation failed",
        );
        setStatus(PlaybackStatus.ERROR);
      }
    } finally {
      pending.current = false;
    }
  }, [getSessionVoiceId, play, ready]);

  useEffect(() => {
    if (
      !autoPlay ||
      disabled ||
      status !== PlaybackStatus.IDLE ||
      autoStarted.current
    )
      return;
    let cancelled = false;
    queueMicrotask(() => {
      if (cancelled) return;
      autoStarted.current = true;
      void listen();
    });
    return () => {
      cancelled = true;
    };
  }, [autoPlay, disabled, listen, status]);

  const action = {
    [PlaybackStatus.IDLE]: { label: "Play reply", icon: faPlay },
    [PlaybackStatus.LOADING]: { label: "Generating audio…", icon: faSpinner },
    [PlaybackStatus.READY]: {
      label: finished ? "Replay reply" : "Play reply",
      icon: faPlay,
    },
    [PlaybackStatus.PLAYING]: { label: "Pause reply", icon: faPause },
    [PlaybackStatus.ERROR]: { label: "Retry audio", icon: faRotateRight },
  }[status];

  return (
    <div className={className}>
      <audio
        ref={media}
        preload="none"
        onEnded={() => {
          if (pauseCurrentReply === pause) pauseCurrentReply = undefined;
          ready(true);
        }}
        onPause={(event) => {
          if (
            pauseCurrentReply === pause &&
            event.currentTarget.paused &&
            !event.currentTarget.ended
          ) {
            pauseCurrentReply = undefined;
            ready(false);
          }
        }}
      />
      <div className={styles.controls}>
        <button
          type="button"
          className={styles.iconButton}
          aria-label={action.label}
          title={action.label}
          disabled={disabled || status === PlaybackStatus.LOADING}
          onClick={() => {
            if (status === PlaybackStatus.PLAYING) {
              pause();
            } else if (status === PlaybackStatus.READY) {
              void play(finished);
            } else {
              void listen();
            }
          }}
        >
          <FontAwesomeIcon
            icon={action.icon}
            spin={status === PlaybackStatus.LOADING}
            aria-hidden="true"
          />
        </button>
        {audio && (
          <a
            className={styles.iconButton}
            href={audio.url}
            download={audio.filename}
            aria-label="Download audio"
            title="Download audio"
          >
            <FontAwesomeIcon icon={faDownload} aria-hidden="true" />
          </a>
        )}
        {typeof children === "function" ? children(audio?.filename) : children}
      </div>
      {status === PlaybackStatus.ERROR && (
        <span role="alert" className={styles.error}>
          {error}
        </span>
      )}
    </div>
  );
}

export default function TutorReplyPlayer({
  text,
  lang = "Japanese",
  instruct = "A warm, clear female Japanese language tutor speaking at a natural pace.",
  mode = TTSMode.GENERATE,
  profileName,
  mood,
  getSessionVoiceId,
  autoPlay = false,
  disabled = false,
  className,
  children,
}: TutorReplyPlayerProps) {
  const payload: GenerateSpeechPayload = {
    mode: getSessionVoiceId ? TTSMode.CLONE : mode,
    text,
    lang,
    filename: "tutor_reply",
    ...(getSessionVoiceId
      ? {}
      : mode === TTSMode.CLONE
        ? { name: profileName, ref: mood }
        : { instruct }),
  };

  return (
    <ReplyAudio
      key={JSON.stringify([text, lang, instruct, mode, profileName, mood])}
      payload={payload}
      getSessionVoiceId={getSessionVoiceId}
      autoPlay={autoPlay}
      disabled={disabled || !text.trim()}
      className={className}
    >
      {children}
    </ReplyAudio>
  );
}
