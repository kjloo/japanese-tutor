import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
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
  autoPlay?: boolean;
  disabled?: boolean;
  className?: string;
}

interface ReplyAudioProps {
  payload: GenerateSpeechPayload;
  autoPlay: boolean;
  disabled: boolean;
  className?: string;
}

function ReplyAudio({
  payload,
  autoPlay,
  disabled,
  className,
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
      const result = await generateSpeech(payloadRef.current);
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
  }, [play, ready]);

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
    [PlaybackStatus.IDLE]: "Listen",
    [PlaybackStatus.LOADING]: "Generating audio…",
    [PlaybackStatus.READY]: finished ? "Replay" : "Play",
    [PlaybackStatus.PLAYING]: "Pause",
    [PlaybackStatus.ERROR]: "Retry",
  }[status];

  return (
    <div className={[styles.player, className].filter(Boolean).join(" ")}>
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
      <button
        type="button"
        className={styles.button}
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
        {action}
      </button>
      {audio && (
        <a
          className={styles.downloadLink}
          href={audio.url}
          download={audio.filename}
        >
          Download
        </a>
      )}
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
  autoPlay = false,
  disabled = false,
  className,
}: TutorReplyPlayerProps) {
  const payload: GenerateSpeechPayload = {
    mode,
    text,
    lang,
    filename: "tutor_reply",
    ...(mode === TTSMode.CLONE
      ? { name: profileName, ref: mood }
      : { instruct }),
  };

  return (
    <ReplyAudio
      key={JSON.stringify([text, lang, instruct, mode, profileName, mood])}
      payload={payload}
      autoPlay={autoPlay}
      disabled={disabled || !text.trim()}
      className={className}
    />
  );
}
