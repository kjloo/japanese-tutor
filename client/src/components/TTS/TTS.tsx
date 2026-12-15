import {
  FunctionComponent,
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import { faDice } from "@fortawesome/free-solid-svg-icons";
import {
  fetchCharacters,
  fetchLanguages,
  generateSpeech,
  GenerateSpeechPayload,
  TTSCharacter,
} from "../../api/speech";
import styles from "./TTS.module.css";
import VoiceProfileEditor from "./VoiceProfileEditor";

type Mode = "clone" | "generate";

interface SamplingField {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  min?: string;
  max?: string;
  step: string;
}

const TTS: FunctionComponent = () => {
  const [mode, setMode] = useState<Mode>("clone");
  const [showProfiles, setShowProfiles] = useState(false);

  const [languages, setLanguages] = useState<string[]>([]);
  const [languagesLoading, setLanguagesLoading] = useState(true);
  const [selectedLang, setSelectedLang] = useState("");

  const [characters, setCharacters] = useState<TTSCharacter[]>([]);
  const [charactersLoading, setCharactersLoading] = useState(true);

  const [selectedName, setSelectedName] = useState("");
  const [selectedRef, setSelectedRef] = useState("");
  const [instruct, setInstruct] = useState("");

  // Common Qwen3-TTS generation settings (generate mode).
  const [temperature, setTemperature] = useState("0.9");
  const [topK, setTopK] = useState("50");
  const [topP, setTopP] = useState("1.0");
  const [repetitionPenalty, setRepetitionPenalty] = useState("1.05");
  const [maxTokens, setMaxTokens] = useState("2048");

  const [text, setText] = useState("");
  const [filename, setFilename] = useState("");
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState("");
  const [mp3Url, setMp3Url] = useState("");
  const [mp3Filename, setMp3Filename] = useState("");

  // Fetch languages on mount
  useEffect(() => {
    setLanguagesLoading(true);
    fetchLanguages()
      .then((langs) => {
        setLanguages(langs);
        setSelectedLang(langs[0] || "");
      })
      .catch((err) => {
        console.error("Failed to load languages:", err);
        setError(err.message || "Failed to load languages");
      })
      .finally(() => setLanguagesLoading(false));
  }, []);

  const refreshCharacters = useCallback((name?: string, ref?: string) => {
    setCharactersLoading(true);
    fetchCharacters()
      .then((chars) => {
        setCharacters(chars);
        const character = chars.find((item) => item.name === name) ?? chars[0];
        setSelectedName(character?.name ?? "");
        setSelectedRef(
          ref && character?.refs.includes(ref)
            ? ref
            : (character?.refs[0] ?? ""),
        );
      })
      .catch((err) => {
        console.error("Failed to load characters:", err);
        setError(err.message || "Failed to load characters");
      })
      .finally(() => setCharactersLoading(false));
  }, []);

  useEffect(() => {
    refreshCharacters();
  }, [refreshCharacters]);

  // When speaker changes, reset ref selection
  const handleSpeakerChange = (speaker: string) => {
    setSelectedName(speaker);
    const char = characters.find((c) => c.name === speaker);
    setSelectedRef(char ? char.refs[0] || "" : "");
  };

  const handleRandomSpeaker = () => {
    if (charactersLoading || characters.length === 0) return;
    const randomChar =
      characters[Math.floor(Math.random() * characters.length)];
    handleSpeakerChange(randomChar.name);
  };

  const handleGenerate = async () => {
    setGenerating(true);
    setError("");
    setMp3Url("");
    setMp3Filename("");

    const payload: GenerateSpeechPayload = {
      mode,
      text,
      lang: selectedLang,
      filename,
    };

    if (mode === "clone") {
      payload.name = selectedName;
      payload.ref = selectedRef;
    } else {
      payload.instruct = instruct;
      payload.temperature = Number(temperature);
      payload.top_k = Number(topK);
      payload.top_p = Number(topP);
      payload.repetition_penalty = Number(repetitionPenalty);
      payload.max_tokens = Number(maxTokens);
    }

    try {
      const result = await generateSpeech(payload);
      setMp3Url(result.url);
      setMp3Filename(result.filename);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Generation failed");
    }
    setGenerating(false);
  };

  // Available refs for selected speaker
  const availableRefs = selectedName
    ? characters.find((c) => c.name === selectedName)?.refs || []
    : [];

  const samplingReady =
    [temperature, topK, topP, repetitionPenalty, maxTokens].every(
      (value) => value !== "" && Number.isFinite(Number(value)),
    ) && Number(maxTokens) > 0;

  const commonReady = Boolean(
    text.trim() && filename.trim() && selectedLang && !generating,
  );
  const modeReady =
    mode === "clone"
      ? Boolean(selectedName && selectedRef)
      : Boolean(instruct.trim() && samplingReady);

  const canGenerate = commonReady && modeReady;

  const samplingFields: SamplingField[] = useMemo(
    () => [
      {
        id: "temperature",
        label: "Temperature",
        value: temperature,
        onChange: setTemperature,
        min: "0",
        max: "2",
        step: "0.05",
      },
      {
        id: "top-k",
        label: "Top K",
        value: topK,
        onChange: setTopK,
        min: "0",
        step: "1",
      },
      {
        id: "top-p",
        label: "Top P",
        value: topP,
        onChange: setTopP,
        min: "0",
        max: "1",
        step: "0.05",
      },
      {
        id: "repetition-penalty",
        label: "Repetition penalty",
        value: repetitionPenalty,
        onChange: setRepetitionPenalty,
        min: "0",
        step: "0.05",
      },
      {
        id: "max-tokens",
        label: "Max tokens",
        value: maxTokens,
        onChange: setMaxTokens,
        min: "1",
        step: "64",
      },
    ],
    [temperature, topK, topP, repetitionPenalty, maxTokens],
  );

  const modeButtonClass = useCallback(
    (buttonMode: Mode) =>
      `${styles.modeButton} ${mode === buttonMode ? styles.modeButtonActive : ""}`,
    [mode],
  );

  return (
    <div className={styles.card}>
      <header className={styles.header}>
        <h1 className={styles.title}>Text to Speech</h1>
        <p className={styles.subtitle}>
          Clone a voice from your dataset or generate a new one from a
          description
        </p>
      </header>

      {/* Mode Selector */}
      <div
        role="group"
        aria-label="Generation mode"
        className={styles.modeGroup}
      >
        <button
          type="button"
          onClick={() => setMode("clone")}
          className={modeButtonClass("clone")}
        >
          Voice Clone
        </button>
        <button
          type="button"
          onClick={() => setMode("generate")}
          className={modeButtonClass("generate")}
        >
          Generate Voice
        </button>
      </div>
      <p className={styles.help}>
        {mode === "clone"
          ? "Uses the selected speaker’s reference audio and transcript."
          : "Creates a voice from a text description with configurable sampling."}
      </p>

      {/* Language Dropdown */}
      <div className={styles.field}>
        <label htmlFor="language" className={styles.label}>
          Language:
        </label>
        <select
          id="language"
          value={selectedLang}
          onChange={(e) => setSelectedLang(e.target.value)}
          disabled={languagesLoading}
          className={styles.select}
        >
          {languages.map((lang) => (
            <option key={lang} value={lang}>
              {lang}
            </option>
          ))}
        </select>
        {languagesLoading && (
          <p className={styles.help}>Loading languages...</p>
        )}
      </div>

      {mode === "clone" ? (
        <>
          <button
            type="button"
            aria-expanded={showProfiles}
            onClick={() => setShowProfiles((value) => !value)}
          >
            {showProfiles
              ? "Close voice profile editor"
              : "Manage voice profiles"}
          </button>
          {showProfiles && <VoiceProfileEditor onSaved={refreshCharacters} />}
          {/* Speaker Name Dropdown */}
          <div className={styles.field}>
            <label htmlFor="name" className={styles.label}>
              Speaker Name:
            </label>
            <div className={styles.speakerRow}>
              <select
                id="name"
                value={selectedName}
                onChange={(e) => handleSpeakerChange(e.target.value)}
                disabled={charactersLoading}
                className={styles.select}
              >
                {characters.map((char) => (
                  <option key={char.name} value={char.name}>
                    {char.name}
                  </option>
                ))}
              </select>
              <button
                type="button"
                aria-label="Random speaker"
                onClick={handleRandomSpeaker}
                disabled={charactersLoading || characters.length === 0}
                className={styles.iconButton}
              >
                <FontAwesomeIcon icon={faDice} />
              </button>
            </div>
            {charactersLoading && (
              <p className={styles.help}>Loading speakers...</p>
            )}
          </div>

          {/* Reference Label Dropdown (filtered) */}
          <div className={styles.field}>
            <label htmlFor="ref" className={styles.label}>
              Reference Label:
            </label>
            <select
              id="ref"
              value={selectedRef}
              onChange={(e) => setSelectedRef(e.target.value)}
              disabled={charactersLoading || !selectedName}
              className={styles.select}
            >
              {availableRefs.map((ref) => (
                <option key={ref} value={ref}>
                  {ref}
                </option>
              ))}
            </select>
            {selectedName &&
              !charactersLoading &&
              availableRefs.length === 0 && (
                <p className={`${styles.help} ${styles.helpError}`}>
                  No references available for this speaker
                </p>
              )}
          </div>
        </>
      ) : (
        <>
          {/* Voice Instruction */}
          <div className={styles.field}>
            <label htmlFor="instruct" className={styles.label}>
              Voice description:
            </label>
            <textarea
              id="instruct"
              rows={3}
              value={instruct}
              onChange={(e) => setInstruct(e.target.value)}
              placeholder="A calm, deep male voice with a slight British accent..."
              className={styles.input}
            />
          </div>

          {/* Sampling Settings */}
          <fieldset className={styles.fieldset}>
            <legend className={styles.legend}>Generation settings</legend>
            <div className={styles.samplingGrid}>
              {samplingFields.map((field) => (
                <label
                  key={field.id}
                  htmlFor={field.id}
                  className={styles.samplingLabel}
                >
                  {field.label}
                  <input
                    id={field.id}
                    type="number"
                    value={field.value}
                    onChange={(e) => field.onChange(e.target.value)}
                    min={field.min}
                    max={field.max}
                    step={field.step}
                    className={styles.input}
                  />
                </label>
              ))}
            </div>
          </fieldset>
        </>
      )}

      {/* Text Input */}
      <div className={styles.field}>
        <label htmlFor="text" className={styles.label}>
          Text to speak:
        </label>
        <textarea
          id="text"
          rows={3}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Enter the text you want to convert to speech..."
          className={styles.input}
        />
      </div>

      {/* Filename Input */}
      <div className={styles.field}>
        <label htmlFor="filename" className={styles.label}>
          Output filename (without .mp3):
        </label>
        <input
          id="filename"
          type="text"
          value={filename}
          onChange={(e) => setFilename(e.target.value)}
          placeholder="my_audio_file"
          className={styles.input}
        />
        <p className={styles.help}>
          {mode === "clone"
            ? "Saved as <speaker>_<filename>_01.mp3, incrementing the number if it already exists."
            : "Saved as Design_<filename>_01.mp3, incrementing the number if it already exists."}
        </p>
      </div>

      {/* Generate Button */}
      <div className={styles.generateArea}>
        <button
          type="button"
          onClick={handleGenerate}
          disabled={!canGenerate}
          className={styles.generateButton}
        >
          {generating
            ? "Generating..."
            : mode === "clone"
              ? "Clone Voice"
              : "Generate MP3"}
        </button>
      </div>

      {/* Offline / Empty-state banner */}
      {!languagesLoading && languages.length === 0 && (
        <div className={styles.offlineBanner}>
          <strong>Server unreachable.</strong> The local API (port 8000) is not
          responding. You can still use this page; data will load once the
          server starts.
        </div>
      )}

      {/* Error Message */}
      {error && <div className={styles.error}>{error}</div>}

      {/* MP3 Player and Download Link */}
      {mp3Url && (
        <div className={styles.playerArea}>
          <audio controls src={mp3Url} className={styles.audio}>
            Your browser does not support the audio element.
          </audio>
          <div>
            <a
              href={mp3Url}
              download={mp3Filename || "output.mp3"}
              className={styles.downloadLink}
            >
              Download {mp3Filename || "output.mp3"}
            </a>
          </div>
        </div>
      )}
    </div>
  );
};

export default TTS;
