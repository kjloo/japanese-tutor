import { act, fireEvent, render, screen } from "@testing-library/react";
import { createRef } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AudioRecorder, {
  AudioRecorderHandle,
  MAX_RECORDING_MS,
} from "../AudioRecorder";

const stopTrack = vi.fn();
const getUserMedia = vi.fn();
let chunk = "sound";

class FakeRecorder {
  static supported = ["audio/webm;codecs=opus"];
  static isTypeSupported = (type: string) =>
    FakeRecorder.supported.includes(type);
  state = "inactive";
  mimeType: string;
  ondataavailable: ((event: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;

  constructor(_stream: unknown, options?: { mimeType?: string }) {
    this.mimeType = options?.mimeType ?? "audio/mp4";
  }

  start() {
    this.state = "recording";
  }

  stop() {
    this.state = "inactive";
    this.ondataavailable?.({ data: new Blob([chunk]) });
    this.onstop?.();
  }
}

function setup(props?: { disabled?: boolean; shortcutHint?: string }) {
  const onRecorded = vi.fn();
  const onError = vi.fn();
  const onStart = vi.fn();
  const onCancel = vi.fn();
  const onElapsedChange = vi.fn();
  const ref = createRef<AudioRecorderHandle>();
  const view = render(
    <AudioRecorder
      ref={ref}
      onRecorded={onRecorded}
      onError={onError}
      onStart={onStart}
      onCancel={onCancel}
      onElapsedChange={onElapsedChange}
      disabled={props?.disabled}
      shortcutHint={props?.shortcutHint}
    />,
  );
  return {
    ref,
    onRecorded,
    onError,
    onStart,
    onCancel,
    onElapsedChange,
    ...view,
  };
}

async function click(name: string) {
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name }));
  });
}

describe("AudioRecorder", () => {
  beforeEach(() => {
    chunk = "sound";
    stopTrack.mockReset();
    getUserMedia.mockReset().mockResolvedValue({
      getTracks: () => [{ stop: stopTrack }],
    });
    vi.stubGlobal("MediaRecorder", FakeRecorder);
    vi.stubGlobal("navigator", { mediaDevices: { getUserMedia } });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  it("records in a supported format, updates pressed state, and releases the microphone", async () => {
    const { onRecorded, onStart, onError } = setup({ shortcutHint: "Alt+M" });

    const startButton = screen.getByRole("button", { name: "Start recording" });
    expect(startButton).toHaveAttribute("aria-pressed", "false");
    expect(startButton).toHaveAttribute("title", "Start recording (Alt+M)");

    await click("Start recording");
    expect(onStart).toHaveBeenCalled();

    const stopButton = screen.getByRole("button", { name: "Stop recording" });
    expect(stopButton).toHaveAttribute("aria-pressed", "true");
    expect(stopButton).toHaveAttribute("title", "Stop recording (Alt+M)");

    await click("Stop recording");

    const blob = onRecorded.mock.calls[0][0] as Blob;
    expect(blob.type).toBe("audio/webm;codecs=opus");
    expect(blob.size).toBeGreaterThan(0);
    expect(stopTrack).toHaveBeenCalled();
    expect(onError).not.toHaveBeenCalled();
  });

  it("tracks elapsed recording seconds and supports toggle and cancel via ref", async () => {
    vi.useFakeTimers();
    const { ref, onRecorded, onCancel, onError, onElapsedChange } = setup();

    await act(async () => {
      ref.current?.toggle();
    });
    expect(
      screen.getByRole("button", { name: "Stop recording" }),
    ).toBeInTheDocument();
    expect(onElapsedChange).toHaveBeenCalledWith(0);

    act(() => {
      vi.advanceTimersByTime(3_000);
    });
    expect(onElapsedChange).toHaveBeenLastCalledWith(3);

    await act(async () => {
      ref.current?.cancel();
    });
    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(onRecorded).not.toHaveBeenCalled();
    expect(onError).not.toHaveBeenCalled();
    expect(stopTrack).toHaveBeenCalled();
    expect(
      screen.getByRole("button", { name: "Start recording" }),
    ).toBeEnabled();

    await act(async () => {
      ref.current?.toggle();
    });
    await act(async () => {
      ref.current?.toggle();
    });
    expect(onRecorded).toHaveBeenCalledTimes(1);
  });

  it("cancels a pending microphone permission request without starting", async () => {
    let grant: (stream: unknown) => void = () => {};
    getUserMedia.mockReturnValue(new Promise((resolve) => (grant = resolve)));
    const { ref, onCancel, onRecorded } = setup();

    await click("Start recording");
    act(() => {
      ref.current?.cancel();
    });
    await act(async () => grant({ getTracks: () => [{ stop: stopTrack }] }));

    expect(stopTrack).toHaveBeenCalled();
    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(onRecorded).not.toHaveBeenCalled();
  });

  it.each([
    ["NotAllowedError", "Microphone access was denied"],
    ["NotFoundError", "No microphone was found"],
    ["NotReadableError", "Could not start recording"],
  ])("explains a %s", async (name, message) => {
    getUserMedia.mockRejectedValue(new DOMException("nope", name));
    const { onError, onRecorded } = setup();

    await click("Start recording");

    expect(onError).toHaveBeenCalledWith(expect.stringContaining(message));
    expect(onRecorded).not.toHaveBeenCalled();
    expect(
      screen.getByRole("button", { name: "Start recording" }),
    ).toBeEnabled();
  });

  it("reports browsers that cannot record", async () => {
    vi.stubGlobal("navigator", {});
    const { onError } = setup();

    await click("Start recording");

    expect(onError).toHaveBeenCalledWith(
      expect.stringContaining("not supported"),
    );
  });

  it("reports an empty recording", async () => {
    chunk = "";
    const { onError, onRecorded } = setup();

    await click("Start recording");
    await click("Stop recording");

    expect(onError).toHaveBeenCalledWith("No audio was recorded.");
    expect(onRecorded).not.toHaveBeenCalled();
  });

  it("stops automatically at the length limit", async () => {
    vi.useFakeTimers();
    const { onRecorded } = setup();

    await click("Start recording");
    act(() => {
      vi.advanceTimersByTime(MAX_RECORDING_MS);
    });

    expect(onRecorded).toHaveBeenCalledTimes(1);
  });

  it("discards the recording when unmounted", async () => {
    const { onRecorded, unmount } = setup();

    await click("Start recording");
    unmount();

    expect(stopTrack).toHaveBeenCalled();
    expect(onRecorded).not.toHaveBeenCalled();
  });

  it("releases a microphone granted after unmounting", async () => {
    let grant: (stream: unknown) => void = () => {};
    getUserMedia.mockReturnValue(new Promise((resolve) => (grant = resolve)));
    const { unmount } = setup();

    await click("Start recording");
    unmount();
    await act(async () => grant({ getTracks: () => [{ stop: stopTrack }] }));

    expect(stopTrack).toHaveBeenCalled();
  });
});
