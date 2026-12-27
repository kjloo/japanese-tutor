import { useEffect, useEffectEvent, useId, useRef, useState } from "react";
import {
  createAnkiDeckCard,
  fetchAnkiConfigs,
  fetchAnkiDeckNotes,
  prepareAnkiValues,
  updateAnkiDeckCard,
} from "../../api/anki";
import { toApiError } from "../../api/client";
import { fetchFurigana } from "../../api/speech";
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

const defaultFields = [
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
];
const preparedFields = ["sentence_furigana", "translation", ...wordFields];
const shortFields = ["kanji", "hiragana", "romaji", "part_of_speech"];

function noteTitle(note: AnkiNotePreview) {
  return (
    Object.values(note.fields).find((value) => value.trim()) || "Untitled note"
  );
}

export default function AnkiExporter({
  source,
  audioFilename,
  initialValues = {},
  sentence = initialValues.sentence ?? "",
}: {
  source: AnkiSource;
  audioFilename?: string;
  initialValues?: AnkiCardValues;
  sentence?: string;
}) {
  const id = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const manageButton = useRef<HTMLButtonElement>(null);
  const [managing, setManaging] = useState(false);
  const [configs, setConfigs] = useState<AnkiConfig[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [generatingFurigana, setGeneratingFurigana] = useState(false);
  const [values, setValues] = useState<AnkiCardValues>({
    ...initialValues,
    sentence,
  });
  const [preparing, setPreparing] = useState(false);
  const [prepareError, setPrepareError] = useState("");
  const [words, setWords] = useState<AnkiWordCandidate[]>([]);
  const [selectedWord, setSelectedWord] = useState("");
  const [useWordAudio, setUseWordAudio] = useState(false);
  const [error, setError] = useState<
    string | { message: string; duplicateQuery: string }
  >("");
  const [status, setStatus] = useState("");
  const [mode, setMode] = useState(AnkiExportMode.CREATE);
  const [search, setSearch] = useState("");
  const [searching, setSearching] = useState(false);
  const [notes, setNotes] = useState<AnkiNotePreview[] | null>(null);
  const [noteId, setNoteId] = useState<number | null>(null);
  const [patchFields, setPatchFields] = useState<string[]>([]);
  const searchRevision = useRef(0);
  const furiganaRevision = useRef(0);
  const preparationRevision = useRef(0);
  const previousTranslationMapping = useRef<boolean | undefined>(undefined);
  const editedFields = useRef(new Set(Object.keys(initialValues)));
  const draftSentence = useRef(sentence);
  const config = configs.find((item) => item._id === selectedId);
  const sources = Object.values(config?.settings ?? {});
  const hasSentenceAudio = sources.includes("sentence_audio");
  const hasWordAudio = sources.includes("audio");
  const hasTranslation = sources.includes("translation");
  const isUpdate = mode === AnkiExportMode.UPDATE;
  const target = notes?.find((note) => note.note_id === noteId);
  const audioSource = hasSentenceAudio
    ? "sentence_audio"
    : hasWordAudio && useWordAudio
      ? "audio"
      : null;
  const availablePatches = Object.entries(config?.settings ?? {}).filter(
    ([destination, key]) =>
      target &&
      destination in target.fields &&
      (Boolean(values[key]?.trim()) || (audioFilename && key === audioSource)),
  );
  const updateSettings = Object.fromEntries(
    availablePatches.filter(([destination]) =>
      patchFields.includes(destination),
    ),
  );
  const changes = Object.entries(updateSettings);
  const fields = [
    ...new Set([
      ...defaultFields,
      ...sources.filter(
        (key) => key && key !== "audio" && key !== "sentence_audio",
      ),
    ]),
  ];

  async function prepareFields(includeTranslation: boolean, word?: string) {
    const text = draftSentence.current;
    if (!text.trim()) return;
    const requested = ++preparationRevision.current;
    setPreparing(true);
    setPrepareError("");
    try {
      const result = await prepareAnkiValues({
        sentence: text,
        ...(word ? { word } : {}),
        include_translation: includeTranslation,
      });
      if (requested !== preparationRevision.current) return;
      setWords(result.words);
      setSelectedWord(result.selected_word ?? "");
      const suggested = Object.fromEntries(
        preparedFields
          .filter(
            (field) =>
              !editedFields.current.has(field) &&
              (field !== "translation" || includeTranslation),
          )
          .map((field) => [field, result.values[field]]),
      );
      setValues((current) => ({ ...current, ...suggested }));
    } catch (err) {
      if (requested === preparationRevision.current)
        setPrepareError(
          "Could not prepare Anki fields: " + toApiError(err).message,
        );
    } finally {
      if (requested === preparationRevision.current) setPreparing(false);
    }
  }

  const prepareForMapping = useEffectEvent((includeTranslation: boolean) => {
    void prepareFields(includeTranslation, selectedWord);
  });

  useEffect(() => {
    if (loading) return;
    const previous = previousTranslationMapping.current;
    previousTranslationMapping.current = hasTranslation;
    if (previous === undefined || (hasTranslation && !previous))
      prepareForMapping(hasTranslation);
  }, [loading, hasTranslation]);

  function chooseWord(word: string) {
    const choice = words.find((item) => item.word === word);
    if (!choice) return;
    setSelectedWord(word);
    const entries = wordFields.map((field) => {
      editedFields.current.delete(field);
      return [field, choice.values[field]];
    });
    setValues((current) => ({ ...current, ...Object.fromEntries(entries) }));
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
            : (items[0]?._id ?? ""),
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
    if (saved?.source === source) setSelectedId(saved._id);
    setStatus("Anki configuration saved.");
    setError("");
    setUseWordAudio(false);
    resetTarget();
    setLoading(true);
    setRevision((value) => value + 1);
  }

  async function generateFurigana() {
    const text = values.sentence;
    if (!text?.trim()) return;
    const requested = ++furiganaRevision.current;
    setGeneratingFurigana(true);
    setError("");
    try {
      const reading = await fetchFurigana(text);
      if (requested === furiganaRevision.current) {
        editedFields.current.add("sentence_furigana");
        setValues((current) => ({ ...current, sentence_furigana: reading }));
      }
    } catch (err) {
      if (requested === furiganaRevision.current) {
        setError("Could not generate furigana: " + toApiError(err).message);
      }
    } finally {
      setGeneratingFurigana(false);
    }
  }

  function resetTarget() {
    searchRevision.current += 1;
    setSearching(false);
    setNotes(null);
    setNoteId(null);
    setPatchFields([]);
  }

  async function findNotes(query = search) {
    if (!config) return;
    resetTarget();
    const requested = searchRevision.current;
    setSearching(true);
    setError("");
    setStatus("");
    try {
      const matches = await fetchAnkiDeckNotes(config.deck_id, query.trim());
      if (requested === searchRevision.current)
        setNotes(
          matches.filter((note) => note.model_name === config.model_name),
        );
    } catch (err) {
      if (requested === searchRevision.current)
        setError("Could not find Anki notes: " + toApiError(err).message);
    } finally {
      if (requested === searchRevision.current) setSearching(false);
    }
  }

  function findDuplicateMatches(query: string) {
    setMode(AnkiExportMode.UPDATE);
    setSearch(query);
    void findNotes(query);
  }

  async function exportNote() {
    if (!config) return;
    if (isUpdate && (!target || changes.length === 0)) return;
    setExporting(true);
    setError("");
    setStatus("");
    try {
      const settings = isUpdate ? updateSettings : config.settings;
      const includeAudio =
        audioFilename &&
        audioSource &&
        Object.values(settings).includes(audioSource);
      const payload = {
        deck_name: config.deck_name,
        model_name: config.model_name,
        settings,
        values: Object.fromEntries(
          (isUpdate ? [...new Set(Object.values(settings))] : fields)
            .filter((key) => values[key]?.trim())
            .map((key) => [key, values[key]]),
        ),
        ...(includeAudio ? { audio_filename: audioFilename } : {}),
        ...(includeAudio && audioSource === "audio"
          ? { audio_field: "audio" as const }
          : {}),
      };
      if (isUpdate && target) {
        const result = await updateAnkiDeckCard(
          config.deck_id,
          target.note_id,
          payload,
        );
        setNotes(
          (current) =>
            current?.map((note) =>
              note.note_id === result.note
                ? { ...note, fields: { ...note.fields, ...result.fields } }
                : note,
            ) ?? null,
        );
        setPatchFields([]);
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
        <h2 id={id + "-heading"}>Export to Anki</h2>
        <p>Choose where to send your draft and what to save.</p>
      </header>
      <div className={`${styles.box} ${styles.toolbar}`}>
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
                resetTarget();
                setUseWordAudio(false);
                setStatus("");
                setError("");
              }}
            >
              {configs.length === 0 && (
                <option value="">
                  {loading ? "Loading configurations…" : "No configurations"}
                </option>
              )}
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
              aria-haspopup="dialog"
              disabled={exporting}
              onClick={() => {
                setManaging(true);
                dialog.current?.showModal();
              }}
            >
              Manage
            </button>
          </div>
          {!loading && !error && configs.length === 0 && (
            <p className={styles.help}>
              No saved {source === AnkiSource.TTS ? "TTS" : "Anki"}{" "}
              configurations.
            </p>
          )}
        </div>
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
            Only the note you select below can be updated. Search in{" "}
            {config.deck_name}.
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
                  value={search}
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
                  disabled={searching || exporting || loading}
                  onClick={() => void findNotes()}
                >
                  Find notes
                </button>
              </div>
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
                  value={noteId ?? ""}
                  disabled={exporting}
                  onChange={(event) => {
                    setNoteId(
                      event.target.value ? Number(event.target.value) : null,
                    );
                    setPatchFields([]);
                    setStatus("");
                    setError("");
                  }}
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
      <section className={styles.box} aria-labelledby={id + "-draft"}>
        <h3 id={id + "-draft"}>Card draft</h3>
        <div className={styles.draftTools}>
          {audioFilename && (
            <div className={styles.field}>
              <label className={styles.label} htmlFor={id + "-audio"}>
                Audio file
              </label>
              <input
                id={id + "-audio"}
                className={styles.input}
                value={audioFilename}
                readOnly
              />
              {config && !hasSentenceAudio && (
                <p className={styles.help}>
                  No sentence audio field is mapped.
                </p>
              )}
              {hasSentenceAudio && hasWordAudio && (
                <p className={styles.help}>
                  The recording fills sentence audio only.
                </p>
              )}
              {!hasSentenceAudio && hasWordAudio && (
                <label>
                  <input
                    type="checkbox"
                    checked={useWordAudio}
                    disabled={exporting}
                    onChange={(event) => setUseWordAudio(event.target.checked)}
                  />
                  Use this sentence recording as word audio
                </label>
              )}
            </div>
          )}
          <div className={styles.field}>
            <label className={styles.label} htmlFor={id + "-word"}>
              Word from sentence
            </label>
            <div className={styles.profileRow}>
              <select
                className={styles.select}
                id={id + "-word"}
                value={selectedWord}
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
              <button
                type="button"
                disabled={
                  loading || preparing || exporting || !values.sentence?.trim()
                }
                onClick={() => void prepareFields(hasTranslation)}
              >
                {preparing ? "Preparing Anki fields…" : "Refresh suggestions"}
              </button>
            </div>
            {prepareError && (
              <p role="status">
                {prepareError}. You can enter fields manually.
              </p>
            )}
          </div>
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
                <label className={styles.label} htmlFor={id + "-" + key}>
                  {ankiFieldLabels[key] ?? key}
                </label>
                {key === "translation" && (
                  <button
                    type="button"
                    disabled={
                      loading ||
                      preparing ||
                      exporting ||
                      !values.sentence?.trim()
                    }
                    onClick={() => void prepareFields(true, selectedWord)}
                  >
                    Translate
                  </button>
                )}
                {key === "sentence_furigana" && (
                  <button
                    type="button"
                    disabled={
                      !values.sentence?.trim() ||
                      generatingFurigana ||
                      exporting
                    }
                    onClick={generateFurigana}
                  >
                    {generatingFurigana
                      ? "Generating furigana…"
                      : "Generate furigana"}
                  </button>
                )}
              </div>
              <textarea
                id={id + "-" + key}
                rows={shortFields.includes(key) ? 1 : 2}
                className={styles.input}
                value={values[key] ?? ""}
                disabled={exporting}
                onChange={(event) => {
                  const value = event.target.value;
                  if (key === "sentence") {
                    draftSentence.current = value;
                    preparationRevision.current += 1;
                    setPreparing(false);
                    setWords([]);
                    setSelectedWord("");
                    setPrepareError("");
                    const cleared = Object.fromEntries(
                      preparedFields
                        .filter((field) => !editedFields.current.has(field))
                        .map((field) => [field, undefined]),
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
                  if (key === "sentence" || key === "sentence_furigana")
                    furiganaRevision.current += 1;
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
              Only selected fields will change. Unselected fields, their
              recordings, and review history stay unchanged.
            </p>
            <fieldset className={styles.mode} disabled={exporting}>
              <legend>Fields to update</legend>
              <div className={styles.choices}>
                {availablePatches.map(([destination]) => (
                  <label key={destination}>
                    <input
                      type="checkbox"
                      checked={patchFields.includes(destination)}
                      onChange={(event) => {
                        const checked = event.target.checked;
                        setPatchFields((current) =>
                          checked
                            ? [...current, destination]
                            : current.filter((field) => field !== destination),
                        );
                        setStatus("");
                      }}
                    />
                    Update {destination}
                  </label>
                ))}
              </div>
              {availablePatches.length === 0 && (
                <p className={styles.help}>
                  Enter a non-blank mapped value to update.
                </p>
              )}
            </fieldset>
            {changes.length === 0 && availablePatches.length > 0 && (
              <p className={styles.help}>
                Select fields to see what will change.
              </p>
            )}
            <div className={styles.changeList}>
              {changes.map(([destination, key]) => (
                <div className={styles.change} key={destination}>
                  <h4>{destination}</h4>
                  <div className={styles.comparison}>
                    <div>
                      <span>Before</span>
                      <p>{target.fields[destination] || "—"}</p>
                    </div>
                    <div>
                      <span>After</span>
                      <p>
                        {audioFilename &&
                        key === audioSource &&
                        !values[key]?.trim()
                          ? `New recording: ${audioFilename}`
                          : values[key]}
                      </p>
                    </div>
                  </div>
                </div>
              ))}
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
                : `Note #${target.note_id} selected. Choose fields to update.`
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
            exporting ||
            !config ||
            (isUpdate && (!target || changes.length === 0))
          }
          onClick={exportNote}
        >
          {exporting ? "Exporting…" : isUpdate ? "Update card" : "Create card"}
        </button>
      </div>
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
