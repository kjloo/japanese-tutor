import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
} from "react";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import { faMicrophone, faStop } from "@fortawesome/free-solid-svg-icons";
import styles from "./AudioRecorder.module.css";

export const MAX_RECORDING_MS = 60_000;

// In order of preference: Chrome and Firefox record Opus, Safari records MP4.
const MIME_TYPES = [
  "audio/webm;codecs=opus",
  "audio/webm",
  "audio/mp4",
  "audio/ogg;codecs=opus",
];

export interface AudioRecorderHandle {
  toggle: () => void;
  cancel: () => void;
}

export interface AudioRecorderProps {
  onRecorded: (audio: Blob) => void;
  onError: (message: string) => void;
  onStart?: () => void;
  onCancel?: () => void;
  onElapsedChange?: (elapsedSeconds: number) => void;
  disabled?: boolean;
  className?: string;
  shortcutHint?: string;
}

enum RecorderState {
  IDLE = "idle",
  REQUESTING = "requesting",
  RECORDING = "recording",
}

function describeError(error: unknown): string {
  const name = error instanceof DOMException ? error.name : "";
  if (name === "NotAllowedError" || name === "SecurityError") {
    return "Microphone access was denied. Allow it in your browser settings and try again.";
  }
  if (name === "NotFoundError") {
    return "No microphone was found.";
  }
  return "Could not start recording. Check that no other app is using the microphone.";
}

function releaseStream(stream: MediaStream) {
  stream.getTracks().forEach((track) => track.stop());
}

const AudioRecorder = forwardRef<AudioRecorderHandle, AudioRecorderProps>(
  function AudioRecorder(
    {
      onRecorded,
      onError,
      onStart,
      onCancel,
      onElapsedChange,
      disabled,
      className,
      shortcutHint,
    },
    ref,
  ) {
    const [state, setState] = useState(RecorderState.IDLE);
    const stateRef = useRef(state);
    stateRef.current = state;

    const recorderRef = useRef<MediaRecorder | null>(null);
    const timeoutRef = useRef<number>(undefined);
    const intervalRef = useRef<number>(undefined);
    const mountedRef = useRef(true);
    const cancelledRef = useRef(false);

    const clearTimers = useCallback(() => {
      window.clearTimeout(timeoutRef.current);
      window.clearInterval(intervalRef.current);
    }, []);

    useEffect(() => {
      mountedRef.current = true;
      return () => {
        mountedRef.current = false;
        clearTimers();
        const recorder = recorderRef.current;
        if (recorder && recorder.state !== "inactive") {
          recorder.stop();
        }
      };
    }, [clearTimers]);

    const stop = useCallback(() => {
      clearTimers();
      recorderRef.current?.stop();
    }, [clearTimers]);

    const cancel = useCallback(() => {
      if (stateRef.current === RecorderState.IDLE) return;
      cancelledRef.current = true;
      clearTimers();
      if (stateRef.current === RecorderState.RECORDING) {
        recorderRef.current?.stop();
      }
    }, [clearTimers]);

    const start = useCallback(async () => {
      cancelledRef.current = false;
      onStart?.();
      if (
        !navigator.mediaDevices?.getUserMedia ||
        typeof MediaRecorder === "undefined"
      ) {
        onError(
          "Recording is not supported here. Use a current browser over HTTPS or localhost.",
        );
        return;
      }

      setState(RecorderState.REQUESTING);
      let stream: MediaStream | undefined;
      try {
        stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        if (!mountedRef.current) {
          releaseStream(stream);
          return;
        }
        if (cancelledRef.current) {
          releaseStream(stream);
          setState(RecorderState.IDLE);
          onCancel?.();
          return;
        }
        const mimeType = MIME_TYPES.find((type) =>
          MediaRecorder.isTypeSupported(type),
        );
        const recorder = new MediaRecorder(
          stream,
          mimeType ? { mimeType } : undefined,
        );
        const chunks: Blob[] = [];
        const activeStream = stream;

        recorder.ondataavailable = (event) => {
          chunks.push(event.data);
        };
        recorder.onstop = () => {
          clearTimers();
          releaseStream(activeStream);
          if (!mountedRef.current) return;
          setState(RecorderState.IDLE);
          if (cancelledRef.current) {
            cancelledRef.current = false;
            onCancel?.();
            return;
          }
          const audio = new Blob(chunks, { type: recorder.mimeType });
          if (audio.size === 0) {
            onError("No audio was recorded.");
            return;
          }
          onRecorded(audio);
        };

        recorder.start();
        recorderRef.current = recorder;
        const startedAt = Date.now();
        onElapsedChange?.(0);
        intervalRef.current = window.setInterval(() => {
          onElapsedChange?.(Math.floor((Date.now() - startedAt) / 1000));
        }, 1000);
        timeoutRef.current = window.setTimeout(stop, MAX_RECORDING_MS);
        setState(RecorderState.RECORDING);
      } catch (error: unknown) {
        if (stream) releaseStream(stream);
        setState(RecorderState.IDLE);
        if (cancelledRef.current) {
          cancelledRef.current = false;
          onCancel?.();
          return;
        }
        onError(describeError(error));
      }
    }, [
      clearTimers,
      onCancel,
      onElapsedChange,
      onError,
      onRecorded,
      onStart,
      stop,
    ]);

    useImperativeHandle(
      ref,
      () => ({
        toggle: () => {
          if (stateRef.current === RecorderState.RECORDING) {
            stop();
          } else if (stateRef.current === RecorderState.IDLE && !disabled) {
            void start();
          }
        },
        cancel,
      }),
      [cancel, disabled, start, stop],
    );

    const isRecording = state === RecorderState.RECORDING;
    const isRequesting = state === RecorderState.REQUESTING;
    const label = isRecording
      ? "Stop recording"
      : isRequesting
        ? "Waiting for microphone..."
        : "Start recording";
    const title =
      shortcutHint && !isRequesting ? `${label} (${shortcutHint})` : label;

    return (
      <button
        type="button"
        className={[
          styles.micButton,
          isRecording ? styles.recording : "",
          className,
        ]
          .filter(Boolean)
          .join(" ")}
        aria-label={label}
        aria-pressed={isRecording}
        title={title}
        onClick={isRecording ? stop : () => void start()}
        disabled={!isRecording && (disabled || isRequesting)}
      >
        <FontAwesomeIcon icon={isRecording ? faStop : faMicrophone} />
      </button>
    );
  },
);

export default AudioRecorder;
