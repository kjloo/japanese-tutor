import { FunctionComponent, useEffect, useId, useState } from "react";
import {
  fetchAnkiConfigFields,
  fetchAnkiConfigs,
  fetchAnkiDecks,
  fetchAnkiModelFields,
  fetchAnkiModels,
  saveAnkiConfig,
} from "../../api/anki";
import { toApiError } from "../../api/client";
import { AnkiConfig, AnkiSource, ankiFieldLabels } from "../../types/AnkiTypes";
import commonStyles from "../CommonConfigs.module.css";

interface AnkiCardProps {
  onCancel?: () => void;
  defaultSource?: AnkiSource;
  onSaved?: (config?: AnkiConfig) => void;
}

const sourceLabels = {
  [AnkiSource.TTS]: "TTS",
  [AnkiSource.MINING]: "Mining",
  [AnkiSource.CHAT]: "Chat",
};

const AnkiCard: FunctionComponent<AnkiCardProps> = ({
  onCancel,
  defaultSource = AnkiSource.MINING,
  onSaved,
}) => {
  const id = useId();
  const [source, setSource] = useState(defaultSource);
  const [configs, setConfigs] = useState<AnkiConfig[]>([]);
  const [selectedConfig, setSelectedConfig] = useState<AnkiConfig>();
  const [isCreatingNew, setIsCreatingNew] = useState(false);
  const [decks, setDecks] = useState<Record<string, number>>({});
  const [models, setModels] = useState<Record<string, number>>({});
  const [configName, setConfigName] = useState("");
  const [deck, setDeck] = useState<string>();
  const [model, setModel] = useState<string>();
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [isDefault, setIsDefault] = useState(false);
  const [editingFields, setEditingFields] = useState(false);
  const [modelFields, setModelFields] = useState<string[]>([]);
  const [sourceFields, setSourceFields] = useState<string[]>([]);
  const [loadingChoices, setLoadingChoices] = useState(true);
  const [loadingConfigs, setLoadingConfigs] = useState(true);
  const [loadingFields, setLoadingFields] = useState(false);
  const [saving, setSaving] = useState(false);
  const [choicesError, setChoicesError] = useState("");
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");

  const deckName = deck ?? Object.keys(decks)[0] ?? "";
  const modelName = model ?? Object.keys(models)[0] ?? "";
  const deckId = decks[deckName];
  const modelId = models[modelName];

  function selectConfig(config?: AnkiConfig) {
    setSelectedConfig(config);
    setIsCreatingNew(!config);
    setConfigName(config?.name ?? "");
    setDeck(config?.deck_name);
    setModel(config?.model_name);
    setMapping(config?.settings ?? {});
    setIsDefault(config?.is_default ?? false);
  }

  useEffect(() => {
    let active = true;
    Promise.all([fetchAnkiDecks(), fetchAnkiModels()])
      .then(([loadedDecks, loadedModels]) => {
        if (!active) return;
        setDecks(loadedDecks);
        setModels(loadedModels);
      })
      .catch((err) => {
        if (active)
          setChoicesError(
            "Could not load Anki decks or note types: " +
              toApiError(err).message,
          );
      })
      .finally(() => {
        if (active) setLoadingChoices(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    fetchAnkiConfigs(source)
      .then((items) => {
        if (!active) return;
        setConfigs(items);
        selectConfig(items[0]);
      })
      .catch((err) => {
        if (active)
          setError(
            "Could not load Anki configurations: " + toApiError(err).message,
          );
      })
      .finally(() => {
        if (active) setLoadingConfigs(false);
      });
    return () => {
      active = false;
    };
  }, [source]);

  useEffect(() => {
    if (!editingFields || !modelId) return;
    let active = true;
    Promise.all([fetchAnkiModelFields(modelId), fetchAnkiConfigFields(source)])
      .then(([fields, values]) => {
        if (!active) return;
        setModelFields(fields);
        setSourceFields(values);
      })
      .catch((err) => {
        if (active)
          setError("Could not load Anki fields: " + toApiError(err).message);
      })
      .finally(() => {
        if (active) setLoadingFields(false);
      });
    return () => {
      active = false;
    };
  }, [editingFields, modelId, source]);

  const settings = Object.fromEntries(
    modelFields
      .filter((field) => sourceFields.includes(mapping[field]))
      .map((field) => [field, mapping[field]]),
  );

  async function submit() {
    setSaving(true);
    setError("");
    setStatus("");
    try {
      const saved = await saveAnkiConfig({
        name: configName.trim(),
        deck_id: deckId,
        deck_name: deckName,
        model_id: modelId,
        model_name: modelName,
        source,
        settings,
        is_default: isDefault,
        ...(selectedConfig ? { id: selectedConfig._id } : {}),
      });
      const config = saved.config;
      if (config) {
        setConfigs((items) => {
          const others = items.map((item) =>
            item._id === config._id
              ? config
              : config.is_default
                ? { ...item, is_default: false }
                : item,
          );
          return others.some((item) => item._id === config._id)
            ? others
            : [...others, config];
        });
        selectConfig(config);
      }
      setStatus(saved.message);
      onSaved?.(config);
    } catch (err) {
      setError("Could not save Anki configuration: " + toApiError(err).message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="card">
      <h1 className="title">Anki Settings</h1>
      {!editingFields ? (
        <>
          <div className={commonStyles.configContainer}>
            <div className={commonStyles.configRow}>
              <label
                className={commonStyles.configLabel}
                htmlFor={id + "-source"}
              >
                Source
              </label>
              <select
                id={id + "-source"}
                className={commonStyles.configSelect}
                value={source}
                onChange={(event) => {
                  setLoadingConfigs(true);
                  setConfigs([]);
                  setStatus("");
                  setError("");
                  setSource(event.target.value as AnkiSource);
                }}
              >
                {Object.entries(sourceLabels).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
            {(loadingChoices || loadingConfigs) && (
              <p role="status">Loading Anki settings…</p>
            )}
            {!loadingChoices && !loadingConfigs && !choicesError && (
              <>
                {configs.length > 0 && (
                  <div className={commonStyles.configRow}>
                    <label
                      className={commonStyles.configLabel}
                      htmlFor={id + "-config"}
                    >
                      Configuration
                    </label>
                    <select
                      id={id + "-config"}
                      className={commonStyles.configSelect}
                      value={selectedConfig?._id ?? ""}
                      onChange={(event) => {
                        selectConfig(
                          configs.find(
                            (config) => config._id === event.target.value,
                          ),
                        );
                        setStatus("");
                        setError("");
                      }}
                    >
                      {configs.map((config) => (
                        <option key={config._id} value={config._id}>
                          {config.name}
                        </option>
                      ))}
                      <option value="">Create New Configuration</option>
                    </select>
                  </div>
                )}
                {isCreatingNew && (
                  <div className={commonStyles.configRow}>
                    <label
                      className={commonStyles.configLabel}
                      htmlFor={id + "-name"}
                    >
                      Configuration Name
                    </label>
                    <input
                      id={id + "-name"}
                      type="text"
                      className={commonStyles.configInput}
                      value={configName}
                      onChange={(event) => setConfigName(event.target.value)}
                    />
                  </div>
                )}
                <div className={commonStyles.configRow}>
                  <label
                    className={commonStyles.configLabel}
                    htmlFor={id + "-deck"}
                  >
                    Deck
                  </label>
                  <select
                    id={id + "-deck"}
                    className={commonStyles.configSelect}
                    value={deckName}
                    onChange={(event) => setDeck(event.target.value)}
                  >
                    {!deckId && (
                      <option value={deckName}>Choose an Anki deck</option>
                    )}
                    {Object.keys(decks).map((name) => (
                      <option key={name}>{name}</option>
                    ))}
                  </select>
                </div>
                <div className={commonStyles.configRow}>
                  <label
                    className={commonStyles.configLabel}
                    htmlFor={id + "-model"}
                  >
                    Note type
                  </label>
                  <select
                    id={id + "-model"}
                    className={commonStyles.configSelect}
                    value={modelName}
                    onChange={(event) => {
                      setModel(event.target.value);
                      setMapping({});
                    }}
                  >
                    {!modelId && (
                      <option value={modelName}>
                        Choose an Anki note type
                      </option>
                    )}
                    {Object.keys(models).map((name) => (
                      <option key={name}>{name}</option>
                    ))}
                  </select>
                </div>
              </>
            )}
          </div>
          <button
            type="button"
            disabled={
              loadingChoices ||
              loadingConfigs ||
              !configName.trim() ||
              !deckId ||
              !modelId
            }
            onClick={() => {
              setError("");
              setStatus("");
              setLoadingFields(true);
              setModelFields([]);
              setSourceFields([]);
              setEditingFields(true);
            }}
          >
            Select Model
          </button>
        </>
      ) : (
        <>
          <div className={commonStyles.configContainer}>
            <h2 className="subtitle">Field Configuration</h2>
            <p>
              Choose one {sourceLabels[source]} value for each Anki field you
              want to fill.
            </p>
            {loadingFields && <p role="status">Loading Anki fields…</p>}
            <div className={commonStyles.configScrollable}>
              {modelFields.map((field, index) => (
                <div className={commonStyles.configRow} key={field}>
                  <label
                    className={commonStyles.configLabel}
                    htmlFor={id + "-field-" + index}
                  >
                    {field}
                  </label>
                  <select
                    id={id + "-field-" + index}
                    className={commonStyles.configSelect}
                    value={settings[field] ?? ""}
                    disabled={saving}
                    onChange={(event) => {
                      const value = event.target.value;
                      setMapping((previous) => ({
                        ...previous,
                        [field]: value,
                      }));
                    }}
                  >
                    <option value="">Do not map</option>
                    {sourceFields.map((value) => (
                      <option key={value} value={value}>
                        {ankiFieldLabels[value] ?? value}
                      </option>
                    ))}
                  </select>
                </div>
              ))}
            </div>
            <label className={commonStyles.configRow}>
              <span className={commonStyles.configLabel}>
                Set as default for {sourceLabels[source]}
              </span>
              <input
                type="checkbox"
                checked={isDefault}
                disabled={saving}
                onChange={(event) => setIsDefault(event.target.checked)}
              />
            </label>
          </div>
          <button
            type="button"
            disabled={saving}
            onClick={() => {
              setEditingFields(false);
              setError("");
            }}
          >
            Back
          </button>
          <button
            type="button"
            disabled={saving || Object.keys(settings).length === 0}
            onClick={submit}
          >
            {saving ? "Saving…" : "Save Configuration"}
          </button>
        </>
      )}
      {onCancel && (
        <button type="button" disabled={saving} onClick={onCancel}>
          Cancel
        </button>
      )}
      {(choicesError || error) && <p role="alert">{choicesError || error}</p>}
      {status && <p role="status">{status}</p>}
    </div>
  );
};

export default AnkiCard;
