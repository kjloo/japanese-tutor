import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  AudioRecipe,
  fetchProfiles,
  previewVoiceMood,
  renameVoiceProfile,
  saveVoiceProfile,
  saveVoiceMood,
  VoiceProfile,
  voiceMoodAudio,
} from "../../api/speech";
import WaveformEditor from "./WaveformEditor";
import styles from "./VoiceProfileEditor.module.css";

const emptyRecipe: AudioRecipe = { start: 0, end: null, cuts: [], gain_db: 0 };

function useAudioUrl(audio: Blob | undefined) {
  const [url, setUrl] = useState("");
  useEffect(() => {
    if (!audio) {
      setUrl("");
      return;
    }
    const next = URL.createObjectURL(audio);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [audio]);
  return url;
}

export default function VoiceProfileEditor({
  onSaved,
  initialName = "",
  initialMood = "",
}: {
  onSaved: (name: string, mood: string) => void;
  initialName?: string;
  initialMood?: string;
}) {
  const [profiles, setProfiles] = useState<VoiceProfile[]>([]);
  const [profileId, setProfileId] = useState("");
  const [moodId, setMoodId] = useState("");
  const [name, setName] = useState("");
  const [mood, setMood] = useState("");
  const [transcript, setTranscript] = useState("");
  const [wav, setWav] = useState<File>();
  const [recipe, setRecipe] = useState<AudioRecipe>(emptyRecipe);
  const [preview, setPreview] = useState<Blob>();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(true);
  const [sourceRevision, setSourceRevision] = useState(0);
  const [fileRevision, setFileRevision] = useState(0);
  const uploadUrl = useAudioUrl(wav);
  const previewUrl = useAudioUrl(preview);
  const profile = profiles.find((item) => item.id === profileId);
  const source =
    uploadUrl ||
    (moodId
      ? `${voiceMoodAudio(profileId, moodId)}&revision=${sourceRevision}`
      : "");

  const selectMood = useCallback((id: string, parent?: VoiceProfile) => {
    const voiceMood = parent?.moods.find((item) => item.id === id);
    setMoodId(id);
    setMood(voiceMood?.mood ?? "");
    setTranscript(voiceMood?.transcript ?? "");
    setRecipe(voiceMood?.recipe ?? emptyRecipe);
    setWav(undefined);
    setPreview(undefined);
    setError("");
    setNotice("");
    setFileRevision((value) => value + 1);
  }, []);

  useEffect(() => {
    let active = true;
    fetchProfiles()
      .then((next) => {
        if (!active) return;
        setProfiles(next);
        const selected = next.find((item) => item.name === initialName);
        if (selected) {
          setProfileId(selected.id);
          setName(selected.name);
          selectMood(
            selected.moods.find((voiceMood) => voiceMood.mood === initialMood)
              ?.id ??
              selected.moods[0]?.id ??
              "",
            selected,
          );
        }
      })
      .catch((failure: Error) => {
        if (active) setError(failure.message);
      })
      .finally(() => {
        if (active) setBusy(false);
      });
    return () => {
      active = false;
    };
  }, [initialName, initialMood, selectMood]);

  function selectProfile(id: string) {
    const next = profiles.find((item) => item.id === id);
    setProfileId(id);
    setName(next?.name ?? "");
    selectMood(next?.moods[0]?.id ?? "", next);
  }

  function saveResult(next: VoiceProfile, selected: string) {
    setProfiles((items) =>
      [...items.filter((item) => item.id !== next.id), next].sort((a, b) =>
        a.name.localeCompare(b.name),
      ),
    );
    setProfileId(next.id);
    setName(next.name);
    selectMood(selected, next);
    setSourceRevision((value) => value + 1);
    setNotice("Voice profile saved.");
    onSaved(
      next.name,
      next.moods.find((voiceMood) => voiceMood.id === selected)?.mood ?? "",
    );
  }

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : "Could not save the voice profile.",
      );
    } finally {
      setBusy(false);
    }
  }

  function audioForm() {
    const form = new FormData();
    if (wav) form.set("wav", wav);
    if (moodId) form.set("recipe", JSON.stringify(recipe));
    return form;
  }

  function save(event: FormEvent) {
    event.preventDefault();
    void run(async () => {
      const form = audioForm();
      form.set("mood", mood.trim());
      form.set("transcript", transcript.trim());
      if (!profileId) form.set("name", name.trim());
      const next = profileId
        ? await saveVoiceMood(profileId, moodId, form)
        : await saveVoiceProfile(form);
      saveResult(
        next,
        next.moods.find((voiceMood) => voiceMood.mood === mood.trim())?.id ??
          "",
      );
    });
  }

  return (
    <section className={styles.editor} aria-label="Voice profile editor">
      {!busy && !error && profiles.length === 0 && (
        <p className={styles.empty}>
          No voice profiles yet. Add a name, mood, WAV and transcript to create
          your first voice.
        </p>
      )}
      <form onSubmit={save}>
        <fieldset disabled={busy}>
          <div className={styles.columns}>
            <section
              className={styles.section}
              aria-labelledby="profile-details"
            >
              <h3 id="profile-details">Profile &amp; mood</h3>
              {profiles.length > 0 && (
                <div className={styles.row}>
                  <label>
                    Voice profile
                    <select
                      value={profileId}
                      onChange={(event) => selectProfile(event.target.value)}
                    >
                      <option value="" disabled>
                        New voice profile
                      </option>
                      {profiles.map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  {profileId && (
                    <button
                      type="button"
                      className={styles.secondary}
                      onClick={() => selectProfile("")}
                    >
                      Add voice profile
                    </button>
                  )}
                </div>
              )}
              <div className={styles.row}>
                <label>
                  Profile name
                  <input
                    required
                    maxLength={100}
                    value={name}
                    onChange={(event) => setName(event.target.value)}
                  />
                </label>
                {profile && (
                  <button
                    type="button"
                    className={styles.secondary}
                    disabled={!name.trim() || name.trim() === profile.name}
                    onClick={() =>
                      void run(async () =>
                        saveResult(
                          await renameVoiceProfile(profileId, name.trim()),
                          moodId,
                        ),
                      )
                    }
                  >
                    Rename profile
                  </button>
                )}
              </div>
              {profile && (
                <label>
                  Saved mood
                  <select
                    value={moodId}
                    onChange={(event) =>
                      selectMood(event.target.value, profile)
                    }
                  >
                    <option value="">Add a mood</option>
                    {profile.moods.map((voiceMood) => (
                      <option key={voiceMood.id} value={voiceMood.id}>
                        {voiceMood.mood}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <label>
                Mood
                <input
                  required
                  maxLength={100}
                  value={mood}
                  onChange={(event) => setMood(event.target.value)}
                />
              </label>
              <label>
                Transcript
                <textarea
                  required
                  maxLength={10000}
                  value={transcript}
                  onChange={(event) => setTranscript(event.target.value)}
                />
              </label>
            </section>
            <section
              className={styles.section}
              aria-labelledby="reference-audio"
            >
              <h3 id="reference-audio">Reference audio</h3>
              <label>
                Reference audio (WAV)
                <input
                  type="file"
                  key={fileRevision}
                  accept=".wav,audio/wav"
                  required={!moodId}
                  onChange={(event) => {
                    setWav(event.target.files?.[0]);
                    setRecipe(
                      event.target.files?.length
                        ? emptyRecipe
                        : (profile?.moods.find(
                            (voiceMood) => voiceMood.id === moodId,
                          )?.recipe ?? emptyRecipe),
                    );
                    setPreview(undefined);
                  }}
                />
              </label>
              {!moodId && !wav && (
                <p className={styles.hint}>
                  Upload one WAV per mood. Use the exact words spoken in the
                  clip as its transcript.
                </p>
              )}
              {(moodId || wav) && (
                <WaveformEditor
                  key={source}
                  source={source}
                  recipe={recipe}
                  onChange={(value) => {
                    setRecipe(value);
                    setPreview(undefined);
                  }}
                  editing={!!moodId}
                />
              )}
              {moodId && (
                <p className={styles.callout}>
                  <strong>Transcript tip:</strong> If you cut spoken words,
                  update the transcript to match the edited audio.
                </p>
              )}
              {previewUrl && (
                <WaveformEditor
                  source={previewUrl}
                  recipe={emptyRecipe}
                  onChange={() => undefined}
                  label="Edited preview"
                  editing={false}
                />
              )}
            </section>
          </div>
          <div className={styles.actions}>
            {moodId && (
              <button
                type="button"
                className={styles.secondary}
                onClick={() =>
                  void run(async () =>
                    setPreview(
                      await previewVoiceMood(profileId, moodId, audioForm()),
                    ),
                  )
                }
              >
                Preview edits
              </button>
            )}
            <button type="submit">
              {moodId
                ? "Save mood"
                : profileId
                  ? "Add mood"
                  : "Save voice profile"}
            </button>
          </div>
        </fieldset>
      </form>
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
    </section>
  );
}
