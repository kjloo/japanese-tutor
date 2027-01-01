import {
  FunctionComponent,
  MouseEventHandler,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { IconDefinition } from "@fortawesome/fontawesome-svg-core";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import {
  faCheck,
  faChevronDown,
  faCopy,
  faDice,
  faDownload,
  faPen,
  faPlus,
  faWandMagicSparkles,
  faXmark,
} from "@fortawesome/free-solid-svg-icons";
import { describeVoice, translateSentence } from "../../api/llm";
import {
  fetchDefinition,
  fetchFurigana,
  fetchProfiles,
  fetchLanguages,
  fetchSentenceWords,
  generateSpeech,
  TTSMode,
  VoiceProfile,
} from "../../api/speech";
import type { AnkiWordAudioVoice } from "../../api/anki";
import {
  CLONE_NAMES_REQUIRED,
  cloneProfileLabel,
  hasCloneNames,
} from "../../api/speech/profileNames";
import styles from "./TTS.module.css";
import { AnkiSource } from "../../types/AnkiTypes";
import AnkiExporter from "../AnkiExporter/AnkiExporter";
import VoiceProfileEditor from "./VoiceProfileEditor";

const modeLabels: Record<TTSMode, string> = {
  [TTSMode.CLONE]: "Voice Clone",
  [TTSMode.GENERATE]: "Generate Voice",
};

function formatDefinitions(senses: string[], selected: number[]): string {
  return senses
    .flatMap((sense, index) =>
      selected.includes(index)
        ? [selected.length === 1 ? sense : `${sense} (${index + 1})`]
        : [],
    )
    .join("\n");
}

interface SamplingField {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  min?: string;
  max?: string;
  step: string;
}

function ProfileDialogAction({
  icon,
  label,
  disabled,
  onClick,
}: {
  icon: IconDefinition;
  label: string;
  disabled?: boolean;
  onClick: MouseEventHandler<HTMLButtonElement>;
}) {
  return (
    <button
      type="button"
      className={styles.profileAction}
      aria-haspopup="dialog"
      aria-label={label}
      title={label}
      disabled={disabled}
      onClick={onClick}
    >
      <FontAwesomeIcon icon={icon} />
    </button>
  );
}

const TTS: FunctionComponent = () => {
  const [mode, setMode] = useState<TTSMode>(TTSMode.CLONE);
  const isVoiceClone = mode === TTSMode.CLONE;
  const [editorVoice, setEditorVoice] = useState<{
    profileId: string;
    moodId: string;
  }>();
  const dialog = useRef<HTMLDialogElement>(null);
  const dialogClose = useRef<HTMLButtonElement>(null);
  const closeEditorRequest = useRef<(() => void) | null>(null);
  const editorTrigger = useRef<HTMLButtonElement>(undefined);

  useEffect(() => {
    if (!editorVoice) return;
    dialog.current?.showModal();
    dialogClose.current?.focus();
  }, [editorVoice]);

  function closeProfiles() {
    dialog.current?.close();
    setEditorVoice(undefined);
    editorTrigger.current?.focus();
  }

  const [languages, setLanguages] = useState<string[]>([]);
  const [languagesLoading, setLanguagesLoading] = useState(true);
  const [selectedLang, setSelectedLang] = useState("");

  const [profiles, setProfiles] = useState<VoiceProfile[]>([]);
  const [profilesLoading, setProfilesLoading] = useState(true);

  const [selectedProfileId, setSelectedProfileId] = useState("");
  const [selectedMood, setSelectedMood] = useState("");
  const [instruct, setInstruct] = useState("");
  const [suggestingDescription, setSuggestingDescription] = useState(false);
  const [descriptionError, setDescriptionError] = useState("");
  const descriptionRevision = useRef(0);

  // Common Qwen3-TTS generation settings (generate mode).
  const [temperature, setTemperature] = useState("0.9");
  const [topK, setTopK] = useState("50");
  const [topP, setTopP] = useState("1.0");
  const [repetitionPenalty, setRepetitionPenalty] = useState("1.05");
  const [maxTokens, setMaxTokens] = useState("2048");

  const [text, setText] = useState("");
  const [copyStatus, setCopyStatus] = useState<
    "idle" | "copying" | "copied" | "error"
  >("idle");
  const sentence = text.trim();
  const [translation, setTranslation] = useState<string | null>();
  const [wordResult, setWordResult] = useState<string[] | null>();
  const [selectedWord, setSelectedWord] = useState("");
  const vocabWord = wordResult?.includes(selectedWord) ? selectedWord : "";
  const wordStatus = !sentence
    ? ""
    : wordResult === undefined
      ? "Finding vocab words…"
      : wordResult === null
        ? "Vocab words unavailable."
        : wordResult.length === 0
          ? "No vocab words found."
          : "";
  const [lookup, setLookup] = useState<{
    word: string;
    senses: string[];
    selected: number[];
    failed?: boolean;
  }>();
  const currentLookup = lookup?.word === vocabWord ? lookup : undefined;
  const [sensesOpen, setSensesOpen] = useState(false);
  const senseDropdown = useRef<HTMLDivElement>(null);
  const senseTrigger = useRef<HTMLButtonElement>(null);
  const selectedDefinition = currentLookup?.senses.length
    ? formatDefinitions(currentLookup.senses, currentLookup.selected)
    : undefined;

  useEffect(() => {
    if (!sensesOpen) return;
    function dismissOutside(event: PointerEvent) {
      if (
        event.target instanceof Node &&
        !senseDropdown.current?.contains(event.target)
      )
        setSensesOpen(false);
    }
    document.addEventListener("pointerdown", dismissOutside);
    return () => document.removeEventListener("pointerdown", dismissOutside);
  }, [sensesOpen]);

  useEffect(() => {
    if (!sentence) return;
    const controller = new AbortController();
    const { signal } = controller;
    const timeout = window.setTimeout(() => {
      translateSentence(sentence, signal)
        .then((result) => {
          if (!signal.aborted) setTranslation(result);
        })
        .catch(() => {
          if (!signal.aborted) setTranslation(null);
        });
      fetchSentenceWords(sentence, signal)
        .then((words) => {
          if (signal.aborted) return;
          setSelectedWord((word) =>
            words.includes(word) ? word : (words[0] ?? ""),
          );
          setWordResult(words);
        })
        .catch(() => {
          if (!signal.aborted) setWordResult(null);
        });
    }, 250);
    return () => {
      window.clearTimeout(timeout);
      controller.abort();
    };
  }, [sentence]);

  useEffect(() => {
    setLookup(undefined);
    if (!selectedWord) return;
    let active = true;
    const timeout = window.setTimeout(() => {
      fetchDefinition(selectedWord)
        .then((senses) => {
          if (active)
            setLookup({
              word: selectedWord,
              senses,
              selected: senses.length ? [0] : [],
            });
        })
        .catch(() => {
          if (active)
            setLookup({
              word: selectedWord,
              senses: [],
              selected: [],
              failed: true,
            });
        });
    }, 250);
    return () => {
      active = false;
      window.clearTimeout(timeout);
    };
  }, [selectedWord]);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState("");
  const [mp3Url, setMp3Url] = useState("");
  const [mp3Filename, setMp3Filename] = useState("");
  const [generatedSpeech, setGeneratedSpeech] = useState<{
    text: string;
    vocabWord: string;
    voice: AnkiWordAudioVoice;
    definition?: string;
  } | null>(null);
  const [exportOpen, setExportOpen] = useState(false);
  const exportDialog = useRef<HTMLDialogElement>(null);
  const exportClose = useRef<HTMLButtonElement>(null);
  const exportTrigger = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!exportOpen) return;
    exportDialog.current?.showModal();
    exportClose.current?.focus();
  }, [exportOpen]);

  function closeExport() {
    exportDialog.current?.close();
    setExportOpen(false);
    exportTrigger.current?.focus();
  }

  useEffect(() => {
    if (copyStatus !== "copied") return;
    const timeout = window.setTimeout(() => setCopyStatus("idle"), 3000);
    return () => window.clearTimeout(timeout);
  }, [copyStatus]);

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

  useEffect(() => {
    let active = true;
    fetchProfiles()
      .then((items) => {
        if (!active) return;
        setProfiles(items);
        const profile = items.find(hasCloneNames) ?? items[0];
        setSelectedProfileId(profile?.id ?? "");
        setSelectedMood(profile?.moods[0]?.mood ?? "");
      })
      .catch((err) => {
        if (active) setError(err.message || "Failed to load voice profiles");
      })
      .finally(() => {
        if (active) setProfilesLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  function updateProfile(profile: VoiceProfile, moodId: string) {
    setProfiles((items) =>
      [...items.filter((item) => item.id !== profile.id), profile].sort(
        (a, b) => a.name.localeCompare(b.name),
      ),
    );
    setSelectedProfileId(profile.id);
    setSelectedMood(
      profile.moods.find((mood) => mood.id === moodId)?.mood ??
        profile.moods[0]?.mood ??
        "",
    );
  }

  const handleProfileChange = (id: string) => {
    setSelectedProfileId(id);
    const profile = profiles.find((item) => item.id === id);
    setSelectedMood(profile?.moods[0]?.mood ?? "");
  };

  const usableProfiles = profiles.filter(hasCloneNames);
  const handleRandomProfile = () => {
    if (profilesLoading || usableProfiles.length === 0) return;
    const randomProfile =
      usableProfiles[Math.floor(Math.random() * usableProfiles.length)];
    handleProfileChange(randomProfile.id);
  };

  function invalidateDescriptionSuggestion() {
    descriptionRevision.current += 1;
    setDescriptionError("");
  }

  function handleModeChange(nextMode: TTSMode) {
    if (nextMode === mode) return;
    if (mode === TTSMode.GENERATE) invalidateDescriptionSuggestion();
    setMode(nextMode);
  }

  const handleSuggestDescription = async () => {
    const sentence = text.trim();
    if (!sentence || suggestingDescription) return;

    const revision = descriptionRevision.current;
    setSuggestingDescription(true);
    setDescriptionError("");
    try {
      const description = await describeVoice(
        sentence,
        selectedLang || undefined,
      );
      if (descriptionRevision.current === revision) setInstruct(description);
    } catch (err) {
      if (descriptionRevision.current === revision) {
        setDescriptionError(
          err instanceof Error
            ? err.message
            : "Could not suggest a voice description",
        );
      }
    } finally {
      setSuggestingDescription(false);
    }
  };

  const handleCopyFurigana = async () => {
    if (!text.trim() || copyStatus === "copying") return;

    setCopyStatus("copying");
    try {
      const formatted = await fetchFurigana(text);
      await navigator.clipboard.writeText(formatted);
      setCopyStatus("copied");
    } catch {
      setCopyStatus("error");
    }
  };

  const handleGenerate = async () => {
    setGenerating(true);
    setError("");
    setMp3Url("");
    setMp3Filename("");
    setExportOpen(false);

    const voice: AnkiWordAudioVoice = {
      mode,
      lang: selectedLang,
    };

    if (isVoiceClone) {
      if (!hasCloneNames(selectedProfile)) {
        setGenerating(false);
        setError(CLONE_NAMES_REQUIRED);
        return;
      }
      voice.name = selectedProfile.name;
      voice.ref = selectedMood;
    } else {
      voice.instruct = instruct;
      voice.temperature = Number(temperature);
      voice.top_k = Number(topK);
      voice.top_p = Number(topP);
      voice.repetition_penalty = Number(repetitionPenalty);
      voice.max_tokens = Number(maxTokens);
    }

    try {
      const result = await generateSpeech({
        ...voice,
        text,
        filename: vocabWord || "",
      });
      setMp3Url(result.url);
      setMp3Filename(result.filename);
      setGeneratedSpeech({
        text,
        vocabWord,
        voice,
        definition: selectedDefinition,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Generation failed");
    }
    setGenerating(false);
  };

  const selectedProfile = profiles.find(
    (profile) => profile.id === selectedProfileId,
  );
  const availableMoods = selectedProfile?.moods ?? [];
  const openProfileEditor =
    (
      profile?: VoiceProfile,
      moodId = "",
    ): MouseEventHandler<HTMLButtonElement> =>
    (event) => {
      editorTrigger.current = event.currentTarget;
      setEditorVoice({ profileId: profile?.id ?? "", moodId });
    };

  const samplingReady =
    [temperature, topK, topP, repetitionPenalty, maxTokens].every(
      (value) => value !== "" && Number.isFinite(Number(value)),
    ) && Number(maxTokens) > 0;

  const commonReady = Boolean(
    sentence &&
    (vocabWord || wordResult?.length === 0) &&
    selectedLang &&
    !generating,
  );
  const modeReady = isVoiceClone
    ? Boolean(hasCloneNames(selectedProfile) && selectedMood)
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

  return (
    <div className={styles.card}>
      <header className={styles.header}>
        <h1 className={styles.title}>Text to Speech</h1>
        <p className={styles.subtitle}>
          Clone a voice from a voice profile or generate a new one from a
          description
        </p>
      </header>

      <div className={styles.field}>
        <div className={styles.descriptionHeading}>
          <label htmlFor="text" className={styles.label}>
            Text to speak:
          </label>
          <button
            type="button"
            className={styles.iconButton}
            aria-label="Copy with furigana"
            title="Copy with furigana"
            disabled={!text.trim() || copyStatus === "copying"}
            onClick={handleCopyFurigana}
          >
            <FontAwesomeIcon icon={faCopy} />
          </button>
        </div>
        <textarea
          id="text"
          rows={3}
          value={text}
          onChange={(e) => {
            invalidateDescriptionSuggestion();
            if (copyStatus !== "copying") setCopyStatus("idle");
            const nextText = e.target.value;
            if (nextText.trim() !== sentence) {
              setTranslation(undefined);
              setWordResult(undefined);
              setSensesOpen(false);
              if (!nextText.trim()) setSelectedWord("");
            }
            setText(nextText);
          }}
          placeholder="Enter the text you want to convert to speech..."
          className={styles.input}
        />
        {(copyStatus === "copying" || copyStatus === "copied") && (
          <p role="status" className={styles.help}>
            {copyStatus === "copying"
              ? "Copying with furigana…"
              : "Copied with furigana."}
          </p>
        )}
        {copyStatus === "error" && (
          <p role="alert" className={`${styles.help} ${styles.helpError}`}>
            Could not copy with furigana.
          </p>
        )}
      </div>

      <div className={styles.field}>
        <label htmlFor="translation" className={styles.label}>
          Translation
        </label>
        <textarea
          id="translation"
          className={styles.readOnlyText}
          readOnly
          rows={2}
          value={translation ?? ""}
        />
        {sentence && translation == null && (
          <p role="status" className={styles.help}>
            {translation === undefined
              ? "Translating…"
              : "Translation unavailable."}
          </p>
        )}
      </div>

      <div className={styles.vocabGrid}>
        <div className={styles.field}>
          <label htmlFor="vocab-word" className={styles.label}>
            Vocab word
          </label>
          <select
            id="vocab-word"
            className={styles.select}
            value={vocabWord}
            disabled={!wordResult?.length}
            onChange={(event) => {
              setSensesOpen(false);
              setSelectedWord(event.target.value);
            }}
          >
            {!wordResult?.length && <option value="">No word selected</option>}
            {wordResult?.map((word) => (
              <option key={word} value={word}>
                {word}
              </option>
            ))}
          </select>
          {wordStatus && (
            <p role="status" className={styles.help}>
              {wordStatus}
            </p>
          )}
        </div>
        <div className={styles.field}>
          <label htmlFor="vocab-definition" className={styles.label}>
            Definition
          </label>
          {currentLookup && currentLookup.senses.length > 1 && (
            <div
              className={styles.senseDropdown}
              ref={senseDropdown}
              onBlur={(event) => {
                if (!event.currentTarget.contains(event.relatedTarget))
                  setSensesOpen(false);
              }}
              onKeyDown={(event) => {
                if (event.key !== "Escape" || !sensesOpen) return;
                event.preventDefault();
                event.stopPropagation();
                setSensesOpen(false);
                senseTrigger.current?.focus();
              }}
            >
              <button
                type="button"
                className={`${styles.select} ${styles.senseTrigger}`}
                ref={senseTrigger}
                aria-expanded={sensesOpen}
                aria-controls="tts-dictionary-senses"
                onClick={() => setSensesOpen((open) => !open)}
              >
                Dictionary senses: {currentLookup.selected.length} of{" "}
                {currentLookup.senses.length} selected
                <FontAwesomeIcon icon={faChevronDown} aria-hidden="true" />
              </button>
              <fieldset
                id="tts-dictionary-senses"
                aria-label="Dictionary senses"
                className={styles.senseChoices}
                hidden={!sensesOpen}
              >
                {currentLookup.senses.map((sense, index) => (
                  <label
                    key={sense}
                    className={styles.senseChoice}
                    onMouseDown={(event) => {
                      if (!(event.target instanceof HTMLInputElement))
                        event.preventDefault();
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={currentLookup.selected.includes(index)}
                      onChange={(event) => {
                        const { checked } = event.target;
                        setLookup((current) =>
                          current?.word === vocabWord
                            ? {
                                ...current,
                                selected: checked
                                  ? [...current.selected, index]
                                  : current.selected.filter(
                                      (item) => item !== index,
                                    ),
                              }
                            : current,
                        );
                      }}
                    />
                    <span>
                      {index + 1}. {sense}
                    </span>
                  </label>
                ))}
              </fieldset>
            </div>
          )}
          <textarea
            id="vocab-definition"
            className={styles.readOnlyText}
            readOnly
            rows={Math.max(2, currentLookup?.selected.length ?? 0)}
            value={selectedDefinition ?? ""}
            placeholder="Dictionary definition"
          />
          {vocabWord && !currentLookup?.senses.length && (
            <p role="status" className={styles.help}>
              {!currentLookup
                ? "Looking up definition…"
                : currentLookup.failed
                  ? "Definition lookup unavailable."
                  : "No dictionary match."}
            </p>
          )}
        </div>
      </div>

      <div className={styles.field}>
        <span id="tts-voice-mode" className={styles.label}>
          Voice mode
        </span>
        <div
          role="group"
          aria-labelledby="tts-voice-mode"
          aria-describedby="tts-voice-mode-help"
          className={styles.modeGroup}
        >
          {Object.values(TTSMode).map((buttonMode) => (
            <button
              key={buttonMode}
              type="button"
              aria-pressed={mode === buttonMode}
              onClick={() => handleModeChange(buttonMode)}
              className={`${styles.modeButton} ${mode === buttonMode ? styles.modeButtonActive : ""}`}
            >
              {mode === buttonMode && (
                <FontAwesomeIcon icon={faCheck} aria-hidden="true" />
              )}
              {modeLabels[buttonMode]}
            </button>
          ))}
        </div>
        <p id="tts-voice-mode-help" className={styles.help}>
          {isVoiceClone
            ? "Uses the selected mood’s reference audio and transcript."
            : "Creates a voice from a text description with configurable sampling."}
        </p>
      </div>

      {/* Language Dropdown */}
      <div className={styles.field}>
        <label htmlFor="language" className={styles.label}>
          Language:
        </label>
        <select
          id="language"
          value={selectedLang}
          onChange={(e) => {
            invalidateDescriptionSuggestion();
            setSelectedLang(e.target.value);
          }}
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

      {isVoiceClone ? (
        <>
          <div className={styles.field}>
            <label htmlFor="name" className={styles.label}>
              Voice profile
            </label>
            <div className={styles.profileRow}>
              <select
                id="name"
                value={selectedProfileId}
                onChange={(e) => handleProfileChange(e.target.value)}
                disabled={profilesLoading}
                className={styles.select}
              >
                {!profiles.length && (
                  <option value="">No voice profiles yet</option>
                )}
                {profiles.map((profile) => (
                  <option key={profile.id} value={profile.id}>
                    {cloneProfileLabel(profile)}
                  </option>
                ))}
              </select>
              <ProfileDialogAction
                icon={faPen}
                label="Edit voice profile"
                disabled={!selectedProfile}
                onClick={openProfileEditor(
                  selectedProfile,
                  availableMoods.find((mood) => mood.mood === selectedMood)?.id,
                )}
              />
              <ProfileDialogAction
                icon={faPlus}
                label="Add voice profile"
                disabled={profilesLoading}
                onClick={openProfileEditor()}
              />
              <button
                type="button"
                aria-label="Random voice profile"
                title="Random voice profile"
                onClick={handleRandomProfile}
                disabled={profilesLoading || usableProfiles.length === 0}
                className={styles.iconButton}
              >
                <FontAwesomeIcon icon={faDice} />
              </button>
            </div>
            {profilesLoading && (
              <p className={styles.help}>Loading voice profiles…</p>
            )}
            {selectedProfile && !hasCloneNames(selectedProfile) && (
              <p className={styles.help} role="status">
                {CLONE_NAMES_REQUIRED}
              </p>
            )}
          </div>
          {editorVoice && (
            <dialog
              ref={dialog}
              className={styles.voiceDialog}
              aria-labelledby="voice-dialog-title"
              onCancel={(event) => {
                event.preventDefault();
                if (closeEditorRequest.current) closeEditorRequest.current();
                else closeProfiles();
              }}
            >
              <header className={styles.voiceDialogHeader}>
                <div>
                  <h2 id="voice-dialog-title">
                    {editorVoice.profileId
                      ? `Edit ${profiles.find((profile) => profile.id === editorVoice.profileId)?.name || "voice profile"}`
                      : "New voice profile"}
                  </h2>
                  <p>Manage the recordings and moods used for voice cloning.</p>
                </div>
                <button
                  ref={dialogClose}
                  type="button"
                  className={styles.dialogClose}
                  aria-label="Close voice profiles"
                  onClick={() => {
                    if (closeEditorRequest.current)
                      closeEditorRequest.current();
                    else closeProfiles();
                  }}
                >
                  <FontAwesomeIcon icon={faXmark} />
                </button>
              </header>
              <VoiceProfileEditor
                profiles={profiles}
                initialProfileId={editorVoice.profileId}
                initialMoodId={editorVoice.moodId}
                onSaved={updateProfile}
                closeRequest={closeEditorRequest}
                onClose={closeProfiles}
              />
            </dialog>
          )}

          <div className={styles.field}>
            <label htmlFor="ref" className={styles.label}>
              Mood
            </label>
            <select
              id="ref"
              value={selectedMood}
              onChange={(e) => setSelectedMood(e.target.value)}
              disabled={profilesLoading || !selectedProfileId}
              className={styles.select}
            >
              {availableMoods.map((mood) => (
                <option key={mood.id} value={mood.mood}>
                  {mood.mood}
                </option>
              ))}
            </select>
            {selectedProfileId &&
              !profilesLoading &&
              availableMoods.length === 0 && (
                <p className={`${styles.help} ${styles.helpError}`}>
                  No moods available for this voice profile
                </p>
              )}
          </div>
        </>
      ) : (
        <>
          {/* Voice Instruction */}
          <div className={styles.field}>
            <div className={styles.descriptionHeading}>
              <label htmlFor="instruct" className={styles.label}>
                Voice description:
              </label>
              <button
                type="button"
                className={styles.iconButton}
                aria-label="Suggest voice description"
                title="Suggest a voice description from the text to speak"
                disabled={!text.trim() || suggestingDescription}
                onClick={handleSuggestDescription}
              >
                <FontAwesomeIcon icon={faWandMagicSparkles} />
              </button>
            </div>
            <textarea
              id="instruct"
              rows={3}
              value={instruct}
              onChange={(e) => {
                invalidateDescriptionSuggestion();
                setInstruct(e.target.value);
              }}
              placeholder="A calm, deep male voice with a slight British accent..."
              className={styles.input}
            />
            {suggestingDescription && (
              <p role="status" className={styles.help}>
                Suggesting a voice description…
              </p>
            )}
            {descriptionError && (
              <p role="alert" className={`${styles.help} ${styles.helpError}`}>
                {descriptionError}
              </p>
            )}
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

      <section className={styles.output} aria-labelledby="tts-output">
        <div className={styles.outputHeader}>
          <div>
            <h2 id="tts-output">Audio output</h2>
            <p>
              {mp3Filename || "Generate a clip to listen, download, or export."}
            </p>
          </div>
          <button
            type="button"
            onClick={handleGenerate}
            disabled={!canGenerate}
            className={styles.generateButton}
          >
            {generating
              ? "Generating..."
              : isVoiceClone
                ? "Clone Voice"
                : "Generate MP3"}
          </button>
        </div>
        {mp3Url && (
          <div className={styles.playerRow}>
            <audio
              controls
              src={mp3Url}
              className={styles.audio}
              aria-label="Generated speech"
            >
              Your browser does not support the audio element.
            </audio>
            <div className={styles.playerActions}>
              <a
                href={mp3Url}
                download={mp3Filename || "output.mp3"}
                aria-label={`Download ${mp3Filename || "output.mp3"}`}
                className={styles.outputAction}
              >
                <FontAwesomeIcon icon={faDownload} /> Download
              </a>
              {mp3Filename && (
                <button
                  ref={exportTrigger}
                  type="button"
                  className={styles.outputAction}
                  aria-haspopup="dialog"
                  aria-expanded={exportOpen}
                  onClick={() => setExportOpen(true)}
                >
                  Export to Anki
                </button>
              )}
            </div>
          </div>
        )}
      </section>
      {mp3Url && mp3Filename && exportOpen && generatedSpeech && (
        <dialog
          ref={exportDialog}
          className={styles.ankiExportDialog}
          aria-label="Anki exporter"
          onCancel={(event) => {
            if (event.target !== event.currentTarget) return;
            event.preventDefault();
            closeExport();
          }}
          onClick={(event) => {
            if (event.target !== event.currentTarget) return;
            const rect = event.currentTarget.getBoundingClientRect();
            if (
              event.clientX < rect.left ||
              event.clientX >= rect.right ||
              event.clientY < rect.top ||
              event.clientY >= rect.bottom
            )
              closeExport();
          }}
        >
          <AnkiExporter
            key={mp3Filename}
            source={AnkiSource.TTS}
            onClose={closeExport}
            closeButtonRef={exportClose}
            audioFilename={mp3Filename}
            sentence={generatedSpeech.text}
            initialWord={generatedSpeech.vocabWord}
            initialWordDefinition={
              generatedSpeech.definition ??
              (generatedSpeech.vocabWord === vocabWord
                ? selectedDefinition
                : undefined)
            }
            wordAudioVoice={generatedSpeech.voice}
          />
        </dialog>
      )}
    </div>
  );
};

export default TTS;
