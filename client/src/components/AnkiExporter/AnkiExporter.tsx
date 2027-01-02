import {
  useEffect,
  useEffectEvent,
  useId,
  useRef,
  useState,
  type Ref,
} from "react";
import { faGear } from "@fortawesome/free-solid-svg-icons";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import {
  createAnkiDeckCard,
  fetchAnkiConfigs,
  fetchAnkiDeckNotes,
  prepareAnkiValues,
  updateAnkiDeckCard,
  type AnkiWordAudioVoice,
} from "../../api/anki";
import { toApiError } from "../../api/client";
import {
  AnkiCardValues,
  AnkiConfig,
  AnkiExportMode,
  AnkiNotePreview,
  AnkiSource,
  AnkiWordCandidate,
  ankiFieldLabels,
} from "../../types/AnkiTypes";
import AnkiCard from "../AnkiCard/AnkiCard";
import styles from "./AnkiExporter.module.css";

const preferredFields = [
  "sentence",
  "sentence_furigana",
  "translation",
  "definition",
  "kanji",
];
const wordFields = [
  "kanji",
  "definition",
  "hiragana",
  "romaji",
  "part_of_speech",
  "conjugation",
  "pitch_accent",
];
const preparedFields = ["sentence_furigana", "translation", ...wordFields];
const shortFields = ["kanji", "hiragana", "romaji", "part_of_speech"];

function noteTitle(note: AnkiNotePreview) {
  return (
    Object.values(note.fields).find((value) => value.trim()) || "Untitled note"
  );
}

function replacesRecording(source: string, current: string) {
  return (
    Boolean(current.trim()) &&
    (source === "audio" ||
      source === "sentence_audio" ||
      /\[sound:/i.test(current))
  );
}

interface AnkiExportDraft {
  initialWord?: string;
  initialWordDefinition?: string;
  audioFilename?: string;
  wordAudioVoice?: AnkiWordAudioVoice;
  initialValues?: AnkiCardValues;
  sentence?: string;
}

interface AnkiExporterProps extends AnkiExportDraft {
  source: AnkiSource;
  initialConfigId?: string;
  trigger?: boolean;
  onOpen?: () => void;
  onClose?: () => void;
  closeButtonRef?: Ref<HTMLButtonElement>;
}

export default function AnkiExporter({
  trigger,
  onOpen,
  onClose,
  ...draft
}: AnkiExporterProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [opened, setOpened] = useState(false);
  const [choice, setChoice] = useState<{ source: AnkiSource; id: string }>();
  const chosenId = choice?.source === draft.source ? choice.id : undefined;
  const panel = (
    <AnkiExportPanel
      {...draft}
      onClose={trigger ? close : onClose}
      chosenId={chosenId}
      onChoose={(id) => setChoice({ source: draft.source, id })}
    />
  );

  if (!trigger) return panel;

  function close() {
    dialog.current?.close();
    setOpened(false);
  }

  return (
    <>
      <button
        type="button"
        aria-haspopup="dialog"
        onClick={() => {
          onOpen?.();
          dialog.current?.showModal();
          setOpened(true);
        }}
      >
        Export to Anki
      </button>
      <dialog
        ref={dialog}
        className={styles.ankiDialog}
        aria-label="Anki exporter"
        onClose={(event) => {
          if (!event.currentTarget.open) setOpened(false);
        }}
        onCancel={(event) => {
          event.preventDefault();
          close();
        }}
      >
        {opened && panel}
      </dialog>
    </>
  );
}

function AnkiExportPanel({
  source,
  initialConfigId,
  initialWord = "",
  initialWordDefinition,
  audioFilename,
  wordAudioVoice,
  initialValues = {},
  sentence = initialValues.sentence ?? "",
  chosenId,
  onChoose,
  onClose,
  closeButtonRef,
}: Omit<AnkiExporterProps, "trigger" | "onOpen"> & {
  chosenId?: string;
  onChoose: (id: string) => void;
}) {
  const id = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const manageButton = useRef<HTMLButtonElement>(null);
  const [managing, setManaging] = useState(false);
  const [configs, setConfigs] = useState<AnkiConfig[]>([]);
  const [selectedId, setSelectedId] = useState(
    chosenId ?? initialConfigId ?? "",
  );
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [values, setValues] = useState<AnkiCardValues>({
    definition: initialWordDefinition,
    ...initialValues,
    sentence,
  });
  const [preparing, setPreparing] = useState(false);
  const [prepareError, setPrepareError] = useState("");
  const [words, setWords] = useState<AnkiWordCandidate[]>([]);
  const [selectedWord, setSelectedWord] = useState<string | null>();
  const [wordAudioFilename, setWordAudioFilename] = useState<string>();
  const [clearedAudio, setClearedAudio] = useState<Record<string, boolean>>({});
  const [error, setError] = useState<
    string | { message: string; duplicateQuery: string }
  >("");
  const [status, setStatus] = useState("");
  const [mode, setMode] = useState(AnkiExportMode.CREATE);
  const [search, setSearch] = useState<string | null>(null);
  const [searching, setSearching] = useState(false);
  const [notes, setNotes] = useState<AnkiNotePreview[] | null>(null);
  const [noteId, setNoteId] = useState<number | null>(null);
  const [excludedFields, setExcludedFields] = useState<Set<string>>(new Set());
  const searchRevision = useRef(0);
  const preparationRevision = useRef(0);
  const sentenceEdited = useRef(false);
  const editedFields = useRef(new Set<string>());
  const config = configs.find((item) => item._id === selectedId);
  const sources = Object.values(config?.settings ?? {});
  const hasSentenceAudio = sources.includes("sentence_audio");
  const hasWordAudio = sources.includes("audio");
  const hasTranslation = sources.includes("translation");
  const hasWordFields =
    hasWordAudio || wordFields.some((field) => sources.includes(field));
  const hasSuggestions =
    hasWordAudio || preparedFields.some((field) => sources.includes(field));
  const isUpdate = mode === AnkiExportMode.UPDATE;
  const draftSentence = values.sentence ?? "";
  const shouldPrepare =
    (hasSuggestions || (isUpdate && Boolean(config))) &&
    Boolean(draftSentence.trim() || initialWord.trim());
  const unresolvedWord = shouldPrepare && selectedWord === undefined;
  const waitingForWord = unresolvedWord && !prepareError;
  const defaultSearchQuery = unresolvedWord
    ? ""
    : selectedWord || initialWord || values.kanji || "";
  const searchQuery = search ?? defaultSearchQuery;
  const selectedReading = words.find(
    (candidate) => candidate.word === selectedWord,
  )?.values.hiragana;
  const target = notes?.find((note) => note.note_id === noteId);
  const recordings: Record<string, string | undefined> = {
    sentence_audio: audioFilename,
    audio: wordAudioFilename,
  };
  const draftAudio = (key: string) =>
    clearedAudio[key] ? undefined : recordings[key];
  const mapping = Object.entries(config?.settings ?? {});
  const mappedDestinations = (key: string) =>
    mapping.filter(([, source]) => source === key).map(([field]) => field);
  const updateFields = target
    ? mapping.map(([destination, key]) => {
        const text = values[key];
        const recording = draftAudio(key);
        const filled = Boolean(text?.trim() || recording);
        const missing = !Object.prototype.hasOwnProperty.call(
          target.fields,
          destination,
        );
        const saved = target.fields[destination];
        const protectedKey = key === "kanji" && Boolean(saved?.trim());
        const included =
          filled && !protectedKey && !excludedFields.has(destination);
        const changed =
          included &&
          !missing &&
          (text?.trim()
            ? key === "definition"
              ? normalizeDefinitionBreaks(text) !==
                normalizeDefinitionBreaks(saved)
              : text !== saved
            : Boolean(recording));
        return {
          destination,
          key,
          filled,
          included,
          missing,
          changed,
          protectedKey,
        };
      })
    : [];
  const changes = updateFields.filter(({ changed }) => changed);
  const missingFields = updateFields.filter(
    ({ included, missing }) => included && missing,
  );
  const fields = [...new Set([...preferredFields, ...sources])].filter(
    (key) =>
      key &&
      key !== "audio" &&
      key !== "sentence_audio" &&
      sources.includes(key),
  );

  function normalizeDefinitionBreaks(value: string) {
    return value.replace(/\r\n?|<br\s*\/?>/gi, "\n");
  }

  function chooseNote(value: string) {
    const note = notes?.find((item) => String(item.note_id) === value);
    setNoteId(note?.note_id ?? null);
    setExcludedFields(new Set());
    setStatus("");
    setError("");
  }

  function usesInitialValue(field: string, word?: string | null) {
    return (
      Object.prototype.hasOwnProperty.call(initialValues, field) &&
      (!wordFields.includes(field) ||
        !initialWord ||
        !word ||
        word === initialWord)
    );
  }

  function suggestedValue(
    field: string,
    suggestions: AnkiCardValues,
    word?: string | null,
  ) {
    if (usesInitialValue(field, word)) return initialValues[field];
    return field === "definition" && word === initialWord
      ? (initialWordDefinition ?? suggestions[field])
      : suggestions[field];
  }

  async function prepareFields(
    text: string,
    includeTranslation: boolean,
    requested: number,
    word?: string,
  ) {
    setPrepareError("");
    try {
      const result = await prepareAnkiValues({
        sentence: text,
        include_translation: includeTranslation,
        ...(word ? { word } : {}),
        ...(hasWordAudio
          ? {
              include_word_audio: true,
              ...(wordAudioVoice ? { word_audio_voice: wordAudioVoice } : {}),
            }
          : {}),
      });
      if (requested !== preparationRevision.current) return;
      const selected = result.selected_word;
      setWords(
        selected &&
          !result.words.some((candidate) => candidate.word === selected)
          ? [{ word: selected, values: result.values }, ...result.words]
          : result.words,
      );
      setSelectedWord(selected);
      setWordAudioFilename(
        result.word_audio_filename &&
          result.word_audio_filename !== audioFilename
          ? result.word_audio_filename
          : undefined,
      );
      setValues((current) => {
        if (requested !== preparationRevision.current) return current;
        const suggested = Object.fromEntries(
          preparedFields
            .filter(
              (field) =>
                !editedFields.current.has(field) &&
                (field !== "translation" || includeTranslation),
            )
            .map((field) => [
              field,
              suggestedValue(field, result.values, selected),
            ]),
        );
        return { ...current, ...suggested };
      });
    } catch (err) {
      if (requested === preparationRevision.current)
        setPrepareError(
          "Could not prepare Anki fields: " + toApiError(err).message,
        );
    } finally {
      if (requested === preparationRevision.current) setPreparing(false);
    }
  }
  const prepareDraft = useEffectEvent(
    (text: string, includeTranslation: boolean, requested: number) => {
      const word = (!sentenceEdited.current && selectedWord) || initialWord;
      sentenceEdited.current = false;
      void prepareFields(
        text,
        includeTranslation,
        requested,
        word || undefined,
      );
    },
  );

  useEffect(() => {
    if (loading || !shouldPrepare) {
      setPreparing(false);
      return;
    }
    const requested = ++preparationRevision.current;
    setPreparing(true);
    const timer =
      draftSentence === sentence
        ? undefined
        : window.setTimeout(() => {
            prepareDraft(draftSentence, hasTranslation, requested);
          }, 300);
    if (timer === undefined)
      prepareDraft(draftSentence, hasTranslation, requested);
    return () => {
      window.clearTimeout(timer);
      preparationRevision.current += 1;
    };
  }, [
    loading,
    shouldPrepare,
    hasTranslation,
    hasWordAudio,
    draftSentence,
    initialWord,
    sentence,
  ]);

  function chooseWord(word: string) {
    const choice = words.find((item) => item.word === word);
    if (!choice) return;
    setSelectedWord(word);
    setSearch(null);
    const entries = wordFields
      .filter((field) => !editedFields.current.has(field))
      .map((field) => [field, suggestedValue(field, choice.values, word)]);
    setValues((current) => ({ ...current, ...Object.fromEntries(entries) }));
    if (hasWordAudio && wordAudioVoice) {
      const requested = ++preparationRevision.current;
      setWordAudioFilename(undefined);
      setPreparing(true);
      void prepareFields(draftSentence, false, requested, word);
    }
    setStatus("");
  }

  useEffect(() => {
    let active = true;
    fetchAnkiConfigs(source)
      .then((items) => {
        if (!active) return;
        setConfigs(items);
        setSelectedId((current) =>
          items.some((item) => item._id === current)
            ? current
            : (items.find((item) => item.is_default === true)?._id ?? ""),
        );
      })
      .catch((err) => {
        if (active)
          setError(
            "Could not load Anki configurations: " + toApiError(err).message,
          );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [revision, source]);

  function closeSettings() {
    dialog.current?.close();
    setManaging(false);
    manageButton.current?.focus();
  }

  function refreshSettings(saved?: AnkiConfig) {
    closeSettings();
    if (saved?.source === source && chosenId !== selectedId)
      setSelectedId(saved._id);
    setStatus("Anki configuration saved.");
    setError("");
    resetTarget();
    setLoading(true);
    setRevision((value) => value + 1);
  }

  function resetTarget() {
    searchRevision.current += 1;
    setSearching(false);
    setNotes(null);
    setNoteId(null);
    setExcludedFields(new Set());
  }

  async function findNotes(query = searchQuery) {
    if (!config) return;
    resetTarget();
    const requested = searchRevision.current;
    setSearching(true);
    setError("");
    setStatus("");
    try {
      const word = query.trim();
      const lookup = [config.deck_id, word, config.model_id] as const;
      const matches =
        word === selectedWord && selectedReading
          ? await fetchAnkiDeckNotes(...lookup, selectedReading)
          : await fetchAnkiDeckNotes(...lookup);
      if (requested === searchRevision.current) setNotes(matches);
    } catch (err) {
      if (requested === searchRevision.current)
        setError("Could not find Anki notes: " + toApiError(err).message);
    } finally {
      if (requested === searchRevision.current) setSearching(false);
    }
  }

  const autoFindNotes = useEffectEvent(() => {
    if (searchQuery.trim()) void findNotes();
    else resetTarget();
  });

  useEffect(() => {
    if (isUpdate && config && !loading) autoFindNotes();
  }, [
    isUpdate,
    config,
    loading,
    selectedWord,
    selectedReading,
    unresolvedWord,
  ]);

  function findDuplicateMatches(query: string) {
    const lookup = selectedWord || initialWord ? null : query;
    setMode(AnkiExportMode.UPDATE);
    setSearch(lookup);
    if (lookup !== null && !lookup.trim()) void findNotes(lookup);
  }

  async function exportNote() {
    if (!config) return;
    if (
      isUpdate &&
      (!target || changes.length === 0 || missingFields.length > 0)
    )
      return;
    setExporting(true);
    setError("");
    setStatus("");
    try {
      const settings = isUpdate
        ? Object.fromEntries(
            changes.map(({ destination, key }) => [destination, key]),
          )
        : config.settings;
      const mappedSources = Object.values(settings);
      const sentenceRecording =
        mappedSources.includes("sentence_audio") &&
        draftAudio("sentence_audio");
      const wordRecording =
        mappedSources.includes("audio") && draftAudio("audio");
      const payload = {
        deck_name: config.deck_name,
        model_id: config.model_id,
        model_name: config.model_name,
        settings,
        values: Object.fromEntries(
          (isUpdate ? [...new Set(Object.values(settings))] : fields)
            .filter(
              (key) =>
                values[key]?.trim() ||
                (!isUpdate &&
                  key === "sentence_furigana" &&
                  (editedFields.current.has(key) || usesInitialValue(key))),
            )
            .map((key) => [key, values[key]]),
        ),
        ...(sentenceRecording ? { audio_filename: sentenceRecording } : {}),
        ...(wordRecording ? { word_audio_filename: wordRecording } : {}),
      };
      if (isUpdate && target) {
        const result = await updateAnkiDeckCard(
          config.deck_id,
          target.note_id,
          { ...payload, model_name: target.model_name },
        );
        setNotes(
          (current) =>
            current?.map((note) =>
              note.note_id === result.note
                ? { ...note, fields: { ...note.fields, ...result.fields } }
                : note,
            ) ?? null,
        );
        setClearedAudio((current) => ({
          ...current,
          ...(sentenceRecording ? { sentence_audio: true } : {}),
          ...(wordRecording ? { audio: true } : {}),
        }));
        setStatus("Updated Anki note #" + result.note);
      } else {
        const result = await createAnkiDeckCard(config.deck_id, payload);
        setStatus("Exported to Anki. Note ID: " + result.note);
      }
    } catch (err) {
      const failure = toApiError(err);
      if (!isUpdate && failure.status === 409) {
        const duplicateQuery =
          Object.values(config.settings)
            .map((source) => values[source]?.trim())
            .find(Boolean) ?? "";
        setError({ message: failure.message, duplicateQuery });
      } else {
        setError("Could not export to Anki: " + failure.message);
      }
    } finally {
      setExporting(false);
    }
  }

  return (
    <section className={styles.exportPanel} aria-labelledby={id + "-heading"}>
      <header className={styles.heading}>
        <div>
          <h2 id={id + "-heading"}>Export to Anki</h2>
          <p>
            Choose a configuration to set the deck, note type and field
            mappings.
          </p>
        </div>
        {onClose && (
          <button
            ref={closeButtonRef}
            type="button"
            className={styles.closeButton}
            aria-label="Close Anki Exporter"
            onClick={onClose}
          >
            <span aria-hidden="true">×</span>
          </button>
        )}
      </header>
      <div className={styles.field}>
        <label className={styles.label} htmlFor={id + "-config"}>
          Anki configuration
        </label>
        <div className={styles.profileRow}>
          <select
            id={id + "-config"}
            className={styles.select}
            value={config?._id ?? ""}
            disabled={loading || exporting || configs.length === 0}
            onChange={(event) => {
              setSelectedId(event.target.value);
              onChoose(event.target.value);
              resetTarget();
              setStatus("");
              setError("");
            }}
          >
            <option value="" disabled>
              {configs.length > 0
                ? "Choose an Anki preset"
                : loading
                  ? "Loading configurations…"
                  : "No configurations"}
            </option>
            {configs.map((item) => (
              <option key={item._id} value={item._id}>
                {item.name}
              </option>
            ))}
          </select>
          <button
            ref={manageButton}
            type="button"
            aria-label="Manage Anki configurations"
            title="Manage Anki configurations"
            className={styles.gear}
            aria-haspopup="dialog"
            disabled={exporting}
            onClick={() => {
              setManaging(true);
              dialog.current?.showModal();
            }}
          >
            <FontAwesomeIcon icon={faGear} />
          </button>
        </div>
        {config?.is_default && (
          <p className={styles.help}>Default configuration</p>
        )}
        {config && (
          <p className={`${styles.help} ${styles.deckName}`}>
            <strong>Target deck:</strong> {config.deck_name}
          </p>
        )}
        {!loading && !error && configs.length === 0 && (
          <p className={styles.help}>
            No saved {source === AnkiSource.TTS ? "TTS" : "Anki"}{" "}
            configurations.
          </p>
        )}
      </div>
      <div className={styles.box}>
        <fieldset className={styles.mode} disabled={exporting}>
          <legend>Action</legend>
          <div className={styles.choices}>
            {[
              [AnkiExportMode.CREATE, "Create new card"],
              [AnkiExportMode.UPDATE, "Update existing card"],
            ].map(([value, label]) => (
              <label key={value}>
                <input
                  type="radio"
                  name={id + "-mode"}
                  checked={mode === value}
                  onChange={() => {
                    setMode(value as AnkiExportMode);
                    resetTarget();
                    setError("");
                    setStatus("");
                  }}
                />
                {label}
              </label>
            ))}
          </div>
        </fieldset>
      </div>
      {isUpdate && config && (
        <section className={styles.box} aria-labelledby={id + "-find"}>
          <h3 id={id + "-find"}>Find the note to update</h3>
          <p className={styles.help}>
            Only the note you select below can be updated.
          </p>
          <div className={styles.searchGrid}>
            <div className={styles.field}>
              <label className={styles.label} htmlFor={id + "-search"}>
                Search notes
              </label>
              <div className={styles.profileRow}>
                <input
                  id={id + "-search"}
                  className={styles.input}
                  value={searchQuery}
                  disabled={exporting}
                  onChange={(event) => {
                    setSearch(event.target.value);
                    resetTarget();
                    setStatus("");
                    setError("");
                  }}
                />
                <button
                  type="button"
                  disabled={
                    searching ||
                    exporting ||
                    loading ||
                    (search === null && waitingForWord)
                  }
                  onClick={() => void findNotes()}
                >
                  Find notes
                </button>
              </div>
              {searching && <p role="status">Finding notes…</p>}
              {notes && notes.length === 0 && (
                <p role="status">No matching notes.</p>
              )}
            </div>
            {notes && notes.length > 0 && (
              <div className={styles.field}>
                <label className={styles.label} htmlFor={id + "-note"}>
                  Existing note
                </label>
                <select
                  id={id + "-note"}
                  className={styles.select}
                  size={Math.min(notes.length + 1, 5)}
                  value={noteId ?? ""}
                  disabled={exporting}
                  onChange={(event) => chooseNote(event.target.value)}
                >
                  <option value="">Choose a note</option>
                  {notes.map((note) => (
                    <option key={note.note_id} value={note.note_id}>
                      #{note.note_id} · {noteTitle(note)}
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>
        </section>
      )}
      {config && (
        <section className={styles.box} aria-labelledby={id + "-draft"}>
          <h3 id={id + "-draft"}>Card draft</h3>
          <div className={styles.draftTools}>
            {[
              {
                key: "sentence_audio",
                mapped: hasSentenceAudio,
                label: "Audio file",
                clear: "Clear draft audio",
                attach: "Attach recording",
              },
              {
                key: "audio",
                mapped: hasWordAudio,
                label: "Word audio",
                clear: "Clear draft word audio",
                attach: "Attach word recording",
              },
            ]
              .filter(({ mapped }) => mapped)
              .map(({ key, label, clear, attach }) => (
                <div className={styles.field} key={key}>
                  <label className={styles.label} htmlFor={id + "-" + key}>
                    {label}
                  </label>
                  <input
                    id={id + "-" + key}
                    className={styles.input}
                    value={draftAudio(key) ?? ""}
                    readOnly
                  />
                  <p className={styles.help}>
                    Maps to: {mappedDestinations(key).join(", ")}
                  </p>
                  {key === "audio" && !preparing && !recordings[key] && (
                    <p className={styles.help}>
                      No word recording is available. Sentence audio is never
                      used here.
                    </p>
                  )}
                  {recordings[key] && (isUpdate || !draftAudio(key)) && (
                    <button
                      type="button"
                      disabled={exporting}
                      onClick={() => {
                        setClearedAudio((current) => ({
                          ...current,
                          [key]: Boolean(draftAudio(key)),
                        }));
                        setStatus("");
                      }}
                    >
                      {draftAudio(key) ? clear : attach}
                    </button>
                  )}
                </div>
              ))}
            {hasSuggestions && (
              <div className={styles.field}>
                {hasWordFields && (
                  <label className={styles.label} htmlFor={id + "-word"}>
                    Word from sentence
                  </label>
                )}
                <div className={styles.profileRow}>
                  {hasWordFields && (
                    <select
                      className={styles.select}
                      id={id + "-word"}
                      value={selectedWord ?? ""}
                      disabled={preparing || exporting || words.length === 0}
                      onChange={(event) => chooseWord(event.target.value)}
                    >
                      {words.length === 0 && (
                        <option value="">No word suggestions</option>
                      )}
                      {words.map(({ word }) => (
                        <option key={word} value={word}>
                          {word}
                        </option>
                      ))}
                    </select>
                  )}
                </div>
                {preparing && <p role="status">Preparing Anki fields…</p>}
                {prepareError && (
                  <p role="status">
                    {prepareError}. You can enter fields manually.
                  </p>
                )}
              </div>
            )}
          </div>
          <div className={styles.draftGrid}>
            {fields.map((key) => (
              <div
                key={key}
                className={
                  shortFields.includes(key) ? styles.field : styles.wideField
                }
              >
                <div className={styles.fieldHeader}>
                  <div className={styles.fieldTitle}>
                    <label className={styles.label} htmlFor={id + "-" + key}>
                      {ankiFieldLabels[key] ?? key}
                    </label>
                    {mappedDestinations(key).length > 0 && (
                      <span className={styles.mappingLabel}>
                        Maps to: {mappedDestinations(key).join(", ")}
                      </span>
                    )}
                  </div>
                </div>
                <textarea
                  id={id + "-" + key}
                  rows={
                    shortFields.includes(key) && !values[key]?.includes("\n")
                      ? 1
                      : 2
                  }
                  className={styles.input}
                  value={values[key] ?? ""}
                  disabled={exporting}
                  onChange={(event) => {
                    const value = event.target.value;
                    if (key === "sentence") {
                      preparationRevision.current += 1;
                      sentenceEdited.current = true;
                      const hasDraft = Boolean(
                        value.trim() || initialWord.trim(),
                      );
                      setPreparing((hasSuggestions || isUpdate) && hasDraft);
                      if (!hasDraft) {
                        setWords([]);
                        setSelectedWord(undefined);
                      }
                      setWordAudioFilename(undefined);
                      setPrepareError("");
                      const cleared = Object.fromEntries(
                        preparedFields
                          .filter((field) => !editedFields.current.has(field))
                          .map((field) => [
                            field,
                            usesInitialValue(field)
                              ? initialValues[field]
                              : undefined,
                          ]),
                      );
                      setValues((current) => ({
                        ...current,
                        ...cleared,
                        sentence: value,
                      }));
                    } else {
                      editedFields.current.add(key);
                      setValues((current) => ({ ...current, [key]: value }));
                    }
                    setStatus("");
                  }}
                />
                {key === "translation" && !preparing && !values.translation && (
                  <p className={styles.help}>
                    No automatic translation. You can enter one manually.
                  </p>
                )}
              </div>
            ))}
          </div>
        </section>
      )}
      {isUpdate && target && (
        <div className={styles.reviewGrid}>
          <section className={styles.box} aria-labelledby={id + "-target"}>
            <h3 id={id + "-target"}>
              Selected note #{target.note_id} · {noteTitle(target)}
            </h3>
            <p className={styles.help}>
              {config?.deck_name} · {target.model_name}
            </p>
            <dl className={styles.preview}>
              {Object.entries(target.fields).map(([destination, value]) => (
                <div key={destination}>
                  <dt>{destination}</dt>
                  <dd>{value || "—"}</dd>
                </div>
              ))}
            </dl>
          </section>
          <section
            className={`${styles.box} ${styles.review}`}
            aria-labelledby={id + "-review"}
          >
            <h3 id={id + "-review"}>Review changes</h3>
            <p className={styles.help}>
              Select a field name to include or skip it. Blank and unchanged
              fields, and review history, stay as they are.
            </p>
            {changes.some(({ destination, key }) =>
              replacesRecording(key, target.fields[destination]),
            ) && (
              <p className={styles.help}>
                This replaces existing audio. Turn off that field to keep the
                existing recording.
              </p>
            )}
            <div className={styles.changeList}>
              {updateFields.map(
                ({
                  destination,
                  key,
                  filled,
                  included,
                  missing,
                  changed,
                  protectedKey,
                }) => (
                  <div className={styles.change} key={destination}>
                    <h4
                      role={changed ? undefined : "presentation"}
                      aria-label={changed ? destination : undefined}
                    >
                      <button
                        type="button"
                        role="switch"
                        aria-label={`Update ${destination}`}
                        aria-checked={included}
                        disabled={exporting || !filled || protectedKey}
                        className={
                          filled && !included
                            ? `${styles.changeTitle} ${styles.skippedTitle}`
                            : styles.changeTitle
                        }
                        onClick={() => {
                          setExcludedFields((current) => {
                            const next = new Set(current);
                            if (next.has(destination)) next.delete(destination);
                            else next.add(destination);
                            return next;
                          });
                          setStatus("");
                        }}
                      >
                        {destination}
                      </button>
                    </h4>
                    {changed ? (
                      <div className={styles.comparison}>
                        <div>
                          <span>Before</span>
                          <p>{target.fields[destination] || "—"}</p>
                        </div>
                        <div>
                          <span>After</span>
                          <p>
                            {draftAudio(key) && !values[key]?.trim()
                              ? `New recording: ${draftAudio(key)}`
                              : values[key]}
                          </p>
                        </div>
                      </div>
                    ) : (
                      <p className={styles.help}>
                        {!filled
                          ? "Blank draft"
                          : protectedKey
                            ? "Keep existing vocabulary key"
                            : !included
                              ? "Keep current value"
                              : missing
                                ? "Missing on selected note"
                                : "Already matches draft"}
                      </p>
                    )}
                  </div>
                ),
              )}
            </div>
          </section>
        </div>
      )}
      <div className={styles.actionBar}>
        <div className={styles.actionSummary}>
          {isUpdate
            ? target
              ? changes.length > 0
                ? `Update ${changes.length} ${changes.length === 1 ? "field" : "fields"} on note #${target.note_id}.`
                : `No changes to save on note #${target.note_id}.`
              : "Choose a note before updating."
            : config &&
              `Create a new ${config.model_name} note in ${config.deck_name}.`}
          {status && (
            <p role="status" className={styles.success}>
              {status}
            </p>
          )}
        </div>
        <button
          type="button"
          disabled={
            loading ||
            preparing ||
            waitingForWord ||
            exporting ||
            !config ||
            (isUpdate &&
              (!target || changes.length === 0 || missingFields.length > 0))
          }
          onClick={exportNote}
        >
          {exporting ? "Exporting…" : isUpdate ? "Update card" : "Create card"}
        </button>
      </div>
      {missingFields.length > 0 && (
        <p role="alert" className={styles.helpError}>
          Mapped fields not found on the selected Anki note:{" "}
          {missingFields.map(({ destination }) => destination).join(", ")}
        </p>
      )}
      {error && (
        <div>
          <p role="alert" className={styles.helpError}>
            {typeof error === "string" ? error : error.message}
          </p>
          {typeof error !== "string" && (
            <button
              type="button"
              disabled={loading || exporting}
              onClick={() => findDuplicateMatches(error.duplicateQuery)}
            >
              Find matching card to update
            </button>
          )}
        </div>
      )}

      <dialog
        ref={dialog}
        className={styles.ankiDialog}
        aria-label="Anki configurations"
        onCancel={(event) => {
          event.preventDefault();
          closeSettings();
        }}
      >
        {managing && (
          <AnkiCard
            defaultSource={source}
            onCancel={closeSettings}
            onSaved={refreshSettings}
          />
        )}
      </dialog>
    </section>
  );
}
