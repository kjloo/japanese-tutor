import { PointerEvent, useEffect, useRef, useState } from "react";
import { AudioRecipe } from "../../api/speech";
import styles from "./VoiceProfileEditor.module.css";

const WIDTH = 600;
const HEIGHT = 96;

const seconds = (value: number) => `${value.toFixed(2)} s`;

interface Waveform {
  duration: number;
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
  return { path, duration: audio.duration };
}

function editedDuration(recipe: AudioRecipe, duration: number) {
  if (!duration) return undefined;
  const end = recipe.end ?? duration;
  if (recipe.start >= end || end > duration) return undefined;
  let cursor = recipe.start;
  let length = 0;
  for (const cut of [...recipe.cuts].sort((a, b) => a.start - b.start)) {
    if (cut.start < cursor || cut.end <= cut.start || cut.end > end)
      return undefined;
    length += cut.start - cursor;
    cursor = cut.end;
  }
  return length + end - cursor;
}

interface Props {
  source: string;
  recipe: AudioRecipe;
  onChange: (value: AudioRecipe) => void;
  editing?: boolean;
  label?: string;
}

export default function WaveformEditor({
  source,
  recipe,
  onChange,
  editing = true,
  label = "Original audio",
}: Props) {
  const [wave, setWave] = useState<Waveform>();
  const [error, setError] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [time, setTime] = useState(0);
  const anchor = useRef<number>();
  const player = useRef<HTMLAudioElement>(null);

  useEffect(() => {
    setWave(undefined);
    setError("");
    setTime(0);
    if (!source) return;
    const controller = new AbortController();
    async function load() {
      const response = await fetch(source, { signal: controller.signal });
      if (!response.ok) throw new Error();
      const data = await response.arrayBuffer();
      const context = new AudioContext();
      try {
        const waveform = readWaveform(await context.decodeAudioData(data));
        if (!controller.signal.aborted) setWave(waveform);
      } finally {
        await context.close();
      }
    }
    load().catch(() => {
      if (!controller.signal.aborted)
        setError("Could not display the WAV waveform.");
    });
    return () => controller.abort();
  }, [source]);

  const duration = wave?.duration ?? 0;
  const keptEnd = recipe.end ?? duration;
  const estimated = editedDuration(recipe, duration);
  const position = (seconds: number) =>
    duration ? (seconds * WIDTH) / duration : 0;
  const eventTime = (event: PointerEvent<SVGSVGElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    return (
      Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width)) *
      duration
    );
  };
  const select = (point: number) => {
    if (anchor.current === undefined) return;
    setStart(Math.min(point, anchor.current).toFixed(4));
    setEnd(Math.max(point, anchor.current).toFixed(4));
  };
  const left = Number(start);
  const right = Number(end);
  const selected = start !== "" && end !== "" && left >= 0 && right > left;
  const trimLeft = () =>
    onChange({
      ...recipe,
      start: left,
      cuts: recipe.cuts
        .filter((cut) => cut.end > left)
        .map((cut) => ({ ...cut, start: Math.max(cut.start, left) })),
    });
  const trimRight = () =>
    onChange({
      ...recipe,
      end: right,
      cuts: recipe.cuts
        .filter((cut) => cut.start < right)
        .map((cut) => ({ ...cut, end: Math.min(cut.end, right) })),
    });

  return (
    <div className={styles.waveform}>
      {source && <h4>{label}</h4>}
      {source && (
        <>
          <audio
            ref={player}
            controls
            src={source}
            aria-label={label}
            onTimeUpdate={(event) => setTime(event.currentTarget.currentTime)}
          />
          {error && <p role="status">{error}</p>}
          {wave && (
            <svg
              aria-label={`${label} waveform`}
              role="img"
              className={styles.plot}
              viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
              preserveAspectRatio="none"
              onPointerDown={(event) => {
                if (!editing) return;
                anchor.current = eventTime(event);
                event.currentTarget.setPointerCapture(event.pointerId);
                select(anchor.current);
              }}
              onPointerMove={(event) => select(eventTime(event))}
              onPointerCancel={() => {
                anchor.current = undefined;
              }}
              onPointerUp={(event) => {
                if (!editing || anchor.current === undefined) return;
                const point = eventTime(event);
                select(point);
                if (
                  Math.abs(point - anchor.current) < duration / WIDTH &&
                  player.current
                ) {
                  player.current.currentTime = point;
                }
                anchor.current = undefined;
              }}
            >
              <path d={wave.path} stroke="#216b4c" />
              {[
                { start: 0, end: recipe.start },
                { start: recipe.end ?? duration, end: duration },
                ...recipe.cuts,
              ].map((range, index) => (
                <rect
                  key={index}
                  x={position(range.start)}
                  y="0"
                  width={Math.max(0, position(range.end - range.start))}
                  height={HEIGHT}
                  fill="#d97a69"
                  opacity=".4"
                />
              ))}
              {editing && selected && (
                <rect
                  x={position(left)}
                  y="0"
                  width={position(right - left)}
                  height={HEIGHT}
                  fill="#4b94d3"
                  opacity=".35"
                />
              )}
              <line
                x1={position(time)}
                x2={position(time)}
                y1="0"
                y2={HEIGHT}
                stroke="#152d23"
              />
            </svg>
          )}
        </>
      )}
      {editing && (
        <>
          <p className={styles.hint}>
            Drag to select a range, or enter its start and end times below.
          </p>
          <div className={styles.row}>
            <label>
              Selection start (s)
              <input
                type="number"
                min="0"
                step="any"
                value={start}
                onChange={(event) => setStart(event.target.value)}
              />
            </label>
            <label>
              Selection end (s)
              <input
                type="number"
                min="0"
                step="any"
                value={end}
                onChange={(event) => setEnd(event.target.value)}
              />
            </label>
          </div>
          <div className={styles.row}>
            <button
              type="button"
              disabled={start === "" || left < 0}
              onClick={trimLeft}
            >
              Trim left
            </button>
            <button
              type="button"
              disabled={end === "" || right <= 0}
              onClick={trimRight}
            >
              Trim right
            </button>
            <button
              type="button"
              disabled={!selected}
              onClick={() =>
                onChange({
                  ...recipe,
                  cuts: [...recipe.cuts, { start: left, end: right }],
                })
              }
            >
              Cut selection
            </button>
          </div>
          <div className={styles.row}>
            <label>
              Gain (dB)
              <input
                type="number"
                min="-60"
                max="24"
                step="0.1"
                value={recipe.gain_db}
                onChange={(event) =>
                  onChange({ ...recipe, gain_db: Number(event.target.value) })
                }
              />
            </label>
            <button
              type="button"
              onClick={() =>
                onChange({ start: 0, end: null, cuts: [], gain_db: 0 })
              }
            >
              Reset edits
            </button>
          </div>
          <dl className={styles.summary}>
            <div>
              <dt>Keep range</dt>
              <dd>
                {seconds(recipe.start)} –{" "}
                {recipe.end === null && !duration ? "end" : seconds(keptEnd)}
              </dd>
            </div>
            {estimated !== undefined && (
              <div>
                <dt>Est. duration</dt>
                <dd>{seconds(estimated)}</dd>
              </div>
            )}
            <div>
              <dt>Gain</dt>
              <dd>
                {recipe.gain_db > 0 ? "+" : ""}
                {recipe.gain_db} dB
              </dd>
            </div>
          </dl>
          {!!recipe.cuts.length && (
            <ul className={styles.cuts} aria-label="Cuts">
              {recipe.cuts.map((cut, index) => {
                const range = `${seconds(cut.start)} – ${seconds(cut.end)}`;
                return (
                  <li key={index}>
                    <button
                      type="button"
                      className={styles.cut}
                      aria-label={`Remove cut ${range}`}
                      onClick={() =>
                        onChange({
                          ...recipe,
                          cuts: recipe.cuts.filter((_, i) => i !== index),
                        })
                      }
                    >
                      {range} <span aria-hidden="true">×</span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </>
      )}
    </div>
  );
}
