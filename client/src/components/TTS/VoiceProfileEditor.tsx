import { FormEvent, useEffect, useState } from "react";
import {
  AudioRecipe,
  fetchProfiles,
  previewVoiceSample,
  renameVoiceProfile,
  saveVoiceProfile,
  saveVoiceSample,
  VoiceProfile,
  voiceSampleAudio,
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
}: {
  onSaved: (name: string, mood: string) => void;
}) {
  const [profiles, setProfiles] = useState<VoiceProfile[]>([]);
  const [profileId, setProfileId] = useState("");
  const [sampleId, setSampleId] = useState("");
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
    (sampleId
      ? `${voiceSampleAudio(profileId, sampleId)}&revision=${sourceRevision}`
      : "");

  useEffect(() => {
    let active = true;
    fetchProfiles()
      .then((next) => {
        if (active) setProfiles(next);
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
  }, []);

  function selectSample(id: string, parent = profile) {
    const sample = parent?.samples.find((item) => item.id === id);
    setSampleId(id);
    setMood(sample?.mood ?? "");
    setTranscript(sample?.transcript ?? "");
    setRecipe(sample?.recipe ?? emptyRecipe);
    setWav(undefined);
    setPreview(undefined);
    setError("");
    setNotice("");
    setFileRevision((value) => value + 1);
  }

  function selectProfile(id: string) {
    const next = profiles.find((item) => item.id === id);
    setProfileId(id);
    setName(next?.name ?? "");
    selectSample(next?.samples[0]?.id ?? "", next);
  }

  function saveResult(next: VoiceProfile, selected: string) {
    setProfiles((items) =>
      [...items.filter((item) => item.id !== next.id), next].sort((a, b) =>
        a.name.localeCompare(b.name),
      ),
    );
    setProfileId(next.id);
    setName(next.name);
    selectSample(selected, next);
    setSourceRevision((value) => value + 1);
    setNotice("Voice profile saved.");
    onSaved(
      next.name,
      next.samples.find((sample) => sample.id === selected)?.mood ?? "",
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
    if (sampleId) form.set("recipe", JSON.stringify(recipe));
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
        ? await saveVoiceSample(profileId, sampleId, form)
        : await saveVoiceProfile(form);
      saveResult(
        next,
        next.samples.find((sample) => sample.mood === mood.trim())?.id ?? "",
      );
    });
  }

  return (
    <section className={styles.editor} aria-label="Voice profile editor">
      <h3>Voice profiles</h3>
      {!busy && !error && profiles.length === 0 && (
        <p>No voice profiles yet. Add a voice below.</p>
      )}
      <p>
        Add one reference WAV and its exact transcript for each mood in a
        persona.
      </p>
      <form onSubmit={save}>
        <fieldset disabled={busy}>
          <label>
            Voice profile
            <select
              value={profileId}
              onChange={(event) => selectProfile(event.target.value)}
            >
              <option value="">New voice profile</option>
              {profiles.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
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
                disabled={!name.trim() || name.trim() === profile.name}
                onClick={() =>
                  void run(async () =>
                    saveResult(
                      await renameVoiceProfile(profileId, name.trim()),
                      sampleId,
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
              Voice sample
              <select
                value={sampleId}
                onChange={(event) => selectSample(event.target.value)}
              >
                <option value="">Add a mood</option>
                {profile.samples.map((sample) => (
                  <option key={sample.id} value={sample.id}>
                    {sample.mood}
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
            Reference transcript
            <textarea
              required
              maxLength={10000}
              value={transcript}
              onChange={(event) => setTranscript(event.target.value)}
            />
          </label>
          <label>
            Reference WAV
            <input
              type="file"
              key={fileRevision}
              accept=".wav,audio/wav"
              required={!sampleId}
              onChange={(event) => {
                setWav(event.target.files?.[0]);
                setRecipe(
                  event.target.files?.length
                    ? emptyRecipe
                    : (profile?.samples.find((sample) => sample.id === sampleId)
                        ?.recipe ?? emptyRecipe),
                );
                setPreview(undefined);
              }}
            />
          </label>
          {(sampleId || wav) && (
            <WaveformEditor
              key={source}
              source={source}
              recipe={recipe}
              onChange={(value) => {
                setRecipe(value);
                setPreview(undefined);
              }}
              editing={!!sampleId}
            />
          )}
          {sampleId && (
            <p>
              Edits use the original WAV. If you remove spoken words, update the
              transcript to match.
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
          <div className={styles.row}>
            {sampleId && (
              <button
                type="button"
                onClick={() =>
                  void run(async () =>
                    setPreview(
                      await previewVoiceSample(
                        profileId,
                        sampleId,
                        audioForm(),
                      ),
                    ),
                  )
                }
              >
                Preview edits
              </button>
            )}
            <button type="submit">
              {sampleId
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
