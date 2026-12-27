import {
  KeyboardEvent,
  PointerEvent,
  useEffect,
  useId,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { AudioRecipe, EMPTY_RECIPE, TimeRange } from "../../api/speech";
import {
  editRanges,
  mergeCuts,
  peakOfRanges,
  wavSampleRate,
} from "./audioEdits";
import styles from "./VoiceProfileEditor.module.css";

const WIDTH = 600;
const HEIGHT = 96;
const seconds = (value: number) => value.toFixed(2);

interface Waveform {
  duration: number;
  rate: number;
  channels: Float32Array[];
  path: string;
}

function readWaveform(audio: AudioBuffer): Waveform {
  const channels = Array.from({ length: audio.numberOfChannels }, (_, i) =>
    audio.getChannelData(i),
  );
  const path = Array.from({ length: WIDTH }, (_, x) => {
    let min = 0;
    let max = 0;
    const start = Math.floor((x * audio.length) / WIDTH);
    const end = Math.max(
      start + 1,
      Math.floor(((x + 1) * audio.length) / WIDTH),
    );
    for (const channel of channels) {
      for (let frame = start; frame < end; frame++) {
        min = Math.min(min, channel[frame]);
        max = Math.max(max, channel[frame]);
      }
    }
    return `M${x} ${((1 - Math.min(1, max)) * HEIGHT) / 2}V${((1 - Math.max(-1, min)) * HEIGHT) / 2}`;
  }).join("");
  return { path, duration: audio.duration, rate: audio.sampleRate, channels };
}

interface Props {
  source: string;
  recipe: AudioRecipe;
  onChange: (value: AudioRecipe) => void;
  onValid: (valid: boolean) => void;
  savedRecipe: AudioRecipe;
  renderAudio: (recipe: AudioRecipe, signal: AbortSignal) => Promise<Blob>;
}

type Edge = "start" | "end";

export default function WaveformEditor({
  source,
  recipe,
  onChange,
  onValid,
  savedRecipe,
  renderAudio,
}: Props) {
  const [wave, setWave] = useState<Waveform>();
  const [selection, setSelection] = useState<TimeRange>();
  const [drag, setDrag] = useState<{ edge: Edge; at: number }>();
  const [mode, setMode] = useState<"Original" | "Edited">("Edited");
  const [history, setHistory] = useState<AudioRecipe[]>([]);
  const [feedback, setFeedback] = useState("");
  const [announcement, setAnnouncement] = useState("");
  const [ready, setReady] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [selectionPlayback, setSelectionPlayback] = useState(false);
  const plot = useRef<HTMLDivElement>(null);
  const player = useRef<HTMLAudioElement>(null);
  const anchor = useRef<number>(undefined);
  const pending = useRef<AbortController>(undefined);
  const objectUrl = useRef<string>(undefined);
  const selectionEnd = useRef<number>(undefined);
  const gainBefore = useRef<AudioRecipe>(undefined);
  const hatch = useId();
  const duration = wave?.duration ?? 0;
  const rate = wave?.rate ?? 1;
  const ranges = useMemo(
    () => editRanges(recipe, duration, rate),
    [recipe, duration, rate],
  );
  const peak = useMemo(
    () => wave && peakOfRanges(wave.channels, ranges.kept, rate),
    [wave, ranges, rate],
  );
  const clipping = peak !== undefined && peak * 10 ** (recipe.gain_db / 20) > 1;
  const valid = !!wave && Number(seconds(ranges.duration)) > 0 && !clipping;
  const unchanged = JSON.stringify(recipe) === JSON.stringify(EMPTY_RECIPE);

  useEffect(() => onValid(valid), [valid, onValid]);
  useEffect(() => {
    if (!source) return;
    const controller = new AbortController();
    async function load() {
      const response = await fetch(source, { signal: controller.signal });
      if (!response.ok) throw new Error();
      const data = await response.arrayBuffer();
      const sampleRate = wavSampleRate(data);
      const context = new OfflineAudioContext(1, 1, sampleRate);
      const decoded = await context.decodeAudioData(data);
      if (!controller.signal.aborted) setWave(readWaveform(decoded));
    }
    void load().catch(() => {
      if (!controller.signal.aborted)
        setFeedback("Could not display the WAV waveform.");
    });
    return () => controller.abort();
  }, [source]);

  useLayoutEffect(() => {
    const audio = player.current;
    setReady(false);
    setPlaying(false);
    setTime(0);
    setSelectionPlayback(false);
    return () => {
      pending.current?.abort();
      if (audio?.hasAttribute("src")) {
        audio.pause();
        audio.removeAttribute("src");
        audio.load();
      }
      if (objectUrl.current) URL.revokeObjectURL(objectUrl.current);
      objectUrl.current = undefined;
      selectionEnd.current = undefined;
    };
  }, [recipe, source, mode]);

  async function play(range?: TimeRange) {
    const audio = player.current;
    if (!audio) return;
    if (!range && playing) {
      audio.pause();
      return;
    }
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    setFeedback("");
    setReady(true);
    try {
      selectionEnd.current = range?.end;
      setSelectionPlayback(!!range);
      if (range || mode === "Original" || unchanged) {
        if (audio.getAttribute("src") !== source) audio.src = source;
        if (range) audio.currentTime = range.start;
        else if (selectionPlayback) audio.currentTime = 0;
      } else if (objectUrl.current) {
        if (audio.getAttribute("src") !== objectUrl.current)
          audio.src = objectUrl.current;
      } else {
        const blob = await renderAudio(recipe, controller.signal);
        if (controller.signal.aborted) return;
        if (objectUrl.current) URL.revokeObjectURL(objectUrl.current);
        objectUrl.current = URL.createObjectURL(blob);
        audio.src = objectUrl.current;
      }
      await audio.play();
    } catch (failure) {
      if (!controller.signal.aborted)
        setFeedback(
          failure instanceof Error
            ? failure.message
            : "Could not play reference audio.",
        );
    } finally {
      if (!controller.signal.aborted) setReady(false);
    }
  }

  function commit(next: AudioRecipe, record = true) {
    if (Number(seconds(editRanges(next, duration, rate).duration)) === 0) {
      setFeedback("Leave some audio after trimming and cutting.");
      return false;
    }
    if (JSON.stringify(next) === JSON.stringify(recipe)) return false;
    if (record) setHistory((previous) => [...previous, recipe]);
    setFeedback("");
    setAnnouncement("");
    onChange(next);
    return true;
  }

  function finishGain() {
    const before = gainBefore.current;
    gainBefore.current = undefined;
    if (before && before.gain_db !== recipe.gain_db) {
      setHistory((previous) => [...previous, before]);
    }
  }

  function undo() {
    const previous = history[history.length - 1];
    if (!previous) return;
    setHistory(history.slice(0, -1));
    setFeedback("");
    setAnnouncement("");
    onChange(previous);
  }

  function shortcut(event: KeyboardEvent) {
    if (
      (event.ctrlKey || event.metaKey) &&
      !event.shiftKey &&
      event.key.toLowerCase() === "z" &&
      !(
        event.target instanceof HTMLElement &&
        event.target.matches("input, textarea, [contenteditable]")
      )
    ) {
      event.preventDefault();
      undo();
    }
  }

  function timeAt(event: PointerEvent) {
    const box = plot.current?.getBoundingClientRect();
    if (!box?.width) return 0;
    const at = ((event.clientX - box.left) * duration) / box.width;
    return Math.round(Math.max(0, Math.min(duration, at)) * rate) / rate;
  }

  function trim(edge: Edge, at: number) {
    if (!Number.isFinite(at) || at < 0 || at > duration + 0.5 / rate) {
      setFeedback("Enter a time within the original audio.");
      return;
    }
    commit({ ...recipe, [edge]: edge === "end" && at >= duration ? null : at });
  }

  function removeSelection() {
    if (!selection) return;
    const next = { ...recipe, cuts: mergeCuts([...recipe.cuts, selection]) };
    const removed = ranges.duration - editRanges(next, duration, rate).duration;
    if (removed <= 0) {
      setFeedback("That section is already removed.");
      return;
    }
    if (next.cuts.length > 100) {
      setFeedback("Remove up to 100 separate sections.");
      return;
    }
    if (commit(next)) {
      setSelection(undefined);
      setAnnouncement(
        `Removed ${seconds(removed)} s. The two sides now play together.`,
      );
    }
  }

  const x = (at: number) => (duration ? (at * WIDTH) / duration : 0);
  const handle = (edge: Edge) => {
    const at =
      drag?.edge === edge
        ? drag.at
        : edge === "start"
          ? recipe.start
          : (recipe.end ?? duration);
    return (
      <button
        type="button"
        role="slider"
        aria-label={edge === "start" ? "Trim start" : "Trim end"}
        aria-valuemin={0}
        aria-valuemax={duration}
        aria-valuenow={at}
        aria-valuetext={`${seconds(at)} s`}
        className={styles.trimHandle}
        data-edge={edge}
        style={{ left: `${(x(at) * 100) / WIDTH}%` }}
        onPointerDown={(event) =>
          event.currentTarget.setPointerCapture(event.pointerId)
        }
        onPointerMove={(event) => {
          if (event.currentTarget.hasPointerCapture(event.pointerId))
            setDrag({ edge, at: timeAt(event) });
        }}
        onPointerUp={(event) => {
          if (!event.currentTarget.hasPointerCapture(event.pointerId)) return;
          trim(edge, timeAt(event));
          setDrag(undefined);
        }}
        onPointerCancel={() => setDrag(undefined)}
        onKeyDown={(event) => {
          const direction = ["ArrowLeft", "ArrowDown"].includes(event.key)
            ? -1
            : ["ArrowUp", "ArrowRight"].includes(event.key)
              ? 1
              : 0;
          if (!direction) return;
          event.preventDefault();
          trim(
            edge,
            Math.max(
              0,
              Math.min(
                duration,
                at + direction * (event.shiftKey ? 0.5 : 0.05),
              ),
            ),
          );
        }}
      >
        <span aria-hidden="true">⋮</span>
      </button>
    );
  };

  return (
    <section
      className={styles.waveform}
      aria-label="Waveform editor"
      onKeyDown={shortcut}
    >
      <div className={styles.row}>
        {(["Original", "Edited"] as const).map((item) => (
          <button
            key={item}
            type="button"
            aria-pressed={mode === item}
            onClick={() => setMode(item)}
          >
            {item}
          </button>
        ))}
        <button
          type="button"
          aria-label={playing ? "Pause" : `Play ${mode.toLowerCase()}`}
          disabled={
            ready || (!playing && (!wave || (mode === "Edited" && !valid)))
          }
          onClick={() => void play()}
        >
          {playing ? "Pause" : ready ? "Preparing audio…" : "Play"}
        </button>
        <span>
          {seconds(time)} s{selectionPlayback ? " · Original selection" : ""}
        </span>
      </div>
      <audio
        ref={player}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
        onTimeUpdate={(event) => {
          const audio = event.currentTarget;
          if (
            selectionEnd.current !== undefined &&
            audio.currentTime >= selectionEnd.current
          )
            audio.pause();
          setTime(audio.currentTime);
        }}
      />
      {wave && (
        <>
          <div ref={plot} className={styles.plotArea}>
            <svg
              role="img"
              aria-label="Reference audio waveform"
              className={styles.plot}
              viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
              preserveAspectRatio="none"
              onPointerDown={(event) => {
                anchor.current = timeAt(event);
                setSelection(undefined);
                event.currentTarget.setPointerCapture(event.pointerId);
              }}
              onPointerMove={(event) => {
                if (anchor.current === undefined) return;
                const at = timeAt(event);
                setSelection({
                  start: Math.min(at, anchor.current),
                  end: Math.max(at, anchor.current),
                });
              }}
              onPointerUp={() => {
                anchor.current = undefined;
              }}
              onPointerCancel={() => {
                anchor.current = undefined;
                setSelection(undefined);
              }}
            >
              <defs>
                <pattern
                  id={hatch}
                  width="8"
                  height="8"
                  patternUnits="userSpaceOnUse"
                  patternTransform="rotate(40)"
                >
                  <rect width="8" height="8" fill="#fbeae4" />
                  <path d="M0 0V8" stroke="#a84732" strokeWidth="3" />
                </pattern>
              </defs>
              <path d={wave.path} stroke="#216b4c" />
              <rect
                width={x(drag?.edge === "start" ? drag.at : recipe.start)}
                height={HEIGHT}
                fill="#25382f"
                opacity=".25"
              />
              <rect
                x={x(drag?.edge === "end" ? drag.at : (recipe.end ?? duration))}
                width={WIDTH}
                height={HEIGHT}
                fill="#25382f"
                opacity=".25"
              />
              {ranges.removed.map((cut) => (
                <rect
                  key={cut.start}
                  x={x(cut.start)}
                  width={x(cut.end - cut.start)}
                  height={HEIGHT}
                  fill={`url(#${hatch})`}
                />
              ))}
              {selection && (
                <rect
                  x={x(selection.start)}
                  width={x(selection.end - selection.start)}
                  height={HEIGHT}
                  fill="#3277b7"
                  opacity=".45"
                />
              )}
            </svg>
            {handle("start")}
            {handle("end")}
          </div>
          <p className={styles.hint}>
            Drag the ends to trim. To remove a section in the middle, drag
            across it, then choose Remove selection.
          </p>
          <div className={styles.row}>
            <button
              type="button"
              disabled={ready || !selection || selection.start >= selection.end}
              onClick={() => void play(selection)}
            >
              Play selection
            </button>
            <button
              type="button"
              disabled={!selection || selection.start >= selection.end}
              onClick={removeSelection}
            >
              Remove selection
            </button>
            <button type="button" disabled={!history.length} onClick={undo}>
              Undo
            </button>
          </div>
          <p className={styles.hint}>
            {seconds(ranges.duration)} s after edits · {seconds(duration)} s
            original
          </p>
          <p role="status" className={styles.hint}>
            {announcement}
          </p>
          {!!recipe.cuts.length && (
            <ul className={styles.cuts} aria-label="Removed sections">
              {recipe.cuts.map((cut) => (
                <li key={cut.start}>
                  <button
                    type="button"
                    onClick={() =>
                      commit({
                        ...recipe,
                        cuts: recipe.cuts.filter((item) => item !== cut),
                      })
                    }
                  >
                    Restore {seconds(cut.start)} to {seconds(cut.end)} s
                  </button>
                </li>
              ))}
            </ul>
          )}
          <details className={styles.precise}>
            <summary>Set exact times</summary>
            <div className={styles.row}>
              {(["start", "end"] as const).map((edge) => {
                const value =
                  edge === "start" ? recipe.start : (recipe.end ?? duration);
                return (
                  <label key={edge}>
                    Trim {edge} (s)
                    <input
                      key={value}
                      defaultValue={Number(value.toFixed(6))}
                      type="number"
                      min="0"
                      max={duration}
                      step="any"
                      onBlur={(event) => {
                        const next = event.currentTarget.valueAsNumber;
                        if (
                          Math.abs(next - value) > 0.5 / rate ||
                          !Number.isFinite(next)
                        )
                          trim(edge, next);
                        event.currentTarget.value = String(
                          Number(value.toFixed(6)),
                        );
                      }}
                      onKeyDown={(event) => {
                        if (event.key === "Enter") {
                          event.preventDefault();
                          event.currentTarget.blur();
                        }
                      }}
                    />
                  </label>
                );
              })}
            </div>
            <div className={styles.row}>
              {(["start", "end"] as const).map((edge) => (
                <label key={edge}>
                  Selection {edge} (s)
                  <input
                    type="number"
                    min="0"
                    max={duration}
                    step="any"
                    value={selection?.[edge] ?? ""}
                    onChange={(event) => {
                      const at = event.currentTarget.valueAsNumber;
                      setSelection(
                        Number.isFinite(at)
                          ? {
                              start: selection?.start ?? 0,
                              end: selection?.end ?? duration,
                              [edge]:
                                Math.round(
                                  Math.max(0, Math.min(duration, at)) * rate,
                                ) / rate,
                            }
                          : undefined,
                      );
                    }}
                  />
                </label>
              ))}
            </div>
          </details>
          <label className={styles.gain}>
            Clip volume (dB){" "}
            <output aria-hidden="true">
              {recipe.gain_db > 0 ? "+" : ""}
              {recipe.gain_db} dB
            </output>
            <input
              type="range"
              aria-label="Clip volume (dB)"
              min="-12"
              max="12"
              step="0.1"
              value={Math.max(-12, Math.min(12, recipe.gain_db))}
              onPointerDown={() => {
                gainBefore.current = recipe;
              }}
              onPointerUp={finishGain}
              onPointerCancel={finishGain}
              onBlur={finishGain}
              onChange={(event) =>
                commit(
                  { ...recipe, gain_db: event.currentTarget.valueAsNumber },
                  !gainBefore.current,
                )
              }
            />
          </label>
          {(recipe.gain_db < -12 || recipe.gain_db > 12) && (
            <p className={styles.hint}>
              Saved volume is outside the slider range and stays unchanged until
              you move the slider.
            </p>
          )}
          {clipping && (
            <p role="alert" className={styles.warning}>
              Volume is too high and will distort. Lower it to save.
            </p>
          )}
          <button
            type="button"
            disabled={JSON.stringify(savedRecipe) === JSON.stringify(recipe)}
            onClick={() => commit(savedRecipe)}
          >
            Revert to saved
          </button>
        </>
      )}
      {feedback && (
        <p role="alert" className={styles.warning}>
          {feedback}
        </p>
      )}
    </section>
  );
}
