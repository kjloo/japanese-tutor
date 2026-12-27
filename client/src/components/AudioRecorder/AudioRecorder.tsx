import { FunctionComponent, useEffect, useRef, useState } from "react";

export const MAX_RECORDING_MS = 60_000;

// In order of preference: Chrome and Firefox record Opus, Safari records MP4.
const MIME_TYPES = [
  "audio/webm;codecs=opus",
  "audio/webm",
  "audio/mp4",
  "audio/ogg;codecs=opus",
];

interface AudioRecorderProps {
  onRecorded: (audio: Blob) => void;
  onError: (message: string) => void;
  onStart?: () => void;
  disabled?: boolean;
}

type RecorderState = "idle" | "requesting" | "recording";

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

const AudioRecorder: FunctionComponent<AudioRecorderProps> = ({
  onRecorded,
  onError,
  onStart,
  disabled,
}) => {
  const [state, setState] = useState<RecorderState>("idle");
  const recorderRef = useRef<MediaRecorder | null>(null);
  const timeoutRef = useRef<number>(undefined);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      window.clearTimeout(timeoutRef.current);
      const recorder = recorderRef.current;
      if (recorder && recorder.state !== "inactive") {
        recorder.stop();
      }
    };
  }, []);

  const stop = () => {
    window.clearTimeout(timeoutRef.current);
    recorderRef.current?.stop();
  };

  const start = async () => {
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

    setState("requesting");
    let stream: MediaStream | undefined;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!mountedRef.current) {
        releaseStream(stream);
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
        releaseStream(activeStream);
        if (!mountedRef.current) return;
        setState("idle");
        const audio = new Blob(chunks, { type: recorder.mimeType });
        if (audio.size === 0) {
          onError("No audio was recorded.");
          return;
        }
        onRecorded(audio);
      };

      recorder.start();
      recorderRef.current = recorder;
      timeoutRef.current = window.setTimeout(stop, MAX_RECORDING_MS);
      setState("recording");
    } catch (error: unknown) {
      if (stream) releaseStream(stream);
      setState("idle");
      onError(describeError(error));
    }
  };

  return state === "recording" ? (
    <button type="button" onClick={stop}>
      Stop recording
    </button>
  ) : (
    <button
      type="button"
      onClick={() => void start()}
      disabled={disabled || state === "requesting"}
    >
      {state === "requesting" ? "Waiting for microphone..." : "Start recording"}
    </button>
  );
};

export default AudioRecorder;
