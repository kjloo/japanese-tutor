import {
  FormEvent,
  MutableRefObject,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  AudioRecipe,
  deleteVoiceProfileAvatar,
  EMPTY_RECIPE,
  previewVoiceMood,
  renameVoiceProfile,
  saveVoiceProfile,
  saveVoiceMood,
  uploadVoiceProfileAvatar,
  VoiceProfile,
  voiceMoodAudio,
  voiceProfileAvatarUrl,
} from "../../api/speech";
import {
  cloneProfileLabel,
  hasCloneNames,
  validEnglishName,
  validJapaneseName,
} from "../../api/speech/profileNames";
import { AvatarUpload } from "../Avatar/Avatar";
import WaveformEditor from "./WaveformEditor";
import styles from "./VoiceProfileEditor.module.css";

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
  profiles,
  onSaved,
  initialProfileId = "",
  initialMoodId = "",
  closeRequest,
  onClose,
}: {
  profiles: VoiceProfile[];
  onSaved: (profile: VoiceProfile, moodId: string) => void;
  initialProfileId?: string;
  initialMoodId?: string;
  closeRequest?: MutableRefObject<(() => void) | null>;
  onClose?: () => void;
}) {
  const initialProfile = profiles.find((item) => item.id === initialProfileId);
  const initialMood =
    initialProfile?.moods.find((item) => item.id === initialMoodId) ??
    initialProfile?.moods[0];
  const [profileId, setProfileId] = useState(initialProfile?.id ?? "");
  const [moodId, setMoodId] = useState(initialMood?.id ?? "");
  const [name, setName] = useState(initialProfile?.name ?? "");
  const [japaneseName, setJapaneseName] = useState(
    initialProfile?.japanese_name ?? "",
  );
  const [mood, setMood] = useState(initialMood?.mood ?? "");
  const [transcript, setTranscript] = useState(initialMood?.transcript ?? "");
  const [wav, setWav] = useState<File>();
  const [recipe, setRecipe] = useState<AudioRecipe>(
    initialMood?.recipe ?? EMPTY_RECIPE,
  );
  const [valid, setValid] = useState(false);
  const [renaming, setRenaming] = useState(false);
  const [pendingAction, setPendingAction] = useState<(() => void) | null>(null);
  const confirmation = useRef<HTMLDialogElement>(null);
  const keepEditing = useRef<HTMLButtonElement>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [sourceRevision, setSourceRevision] = useState(0);
  const [avatarRevision, setAvatarRevision] = useState(0);
  const [fileRevision, setFileRevision] = useState(0);
  const uploadUrl = useAudioUrl(wav);
  const profile = profiles.find((item) => item.id === profileId);
  const needsNames = !!profile && !hasCloneNames(profile);
  const editingNames = !profile || renaming || needsNames;
  const namesValid = validEnglishName(name) && validJapaneseName(japaneseName);
  const saved = profile?.moods.find((item) => item.id === moodId);
  const savedRecipe = wav ? EMPTY_RECIPE : (saved?.recipe ?? EMPTY_RECIPE);
  const dirty =
    !!wav ||
    mood !== (saved?.mood ?? "") ||
    transcript !== (saved?.transcript ?? "") ||
    (!profile && (!!name || !!japaneseName)) ||
    JSON.stringify(recipe) !== JSON.stringify(savedRecipe) ||
    (editingNames &&
      profile &&
      (name !== profile?.name ||
        japaneseName !== (profile?.japanese_name ?? "")));
  const source =
    uploadUrl ||
    (moodId
      ? `${voiceMoodAudio(profileId, moodId)}&revision=${sourceRevision}`
      : "");

  function guard(action: () => void) {
    if (busy) return;
    if (dirty) setPendingAction(() => action);
    else action();
  }

  useEffect(() => {
    if (!closeRequest || !onClose) return;
    closeRequest.current = () => guard(onClose);
    return () => {
      closeRequest.current = null;
    };
  });

  useEffect(() => {
    if (!pendingAction) return;
    if (!confirmation.current?.open) confirmation.current?.showModal();
    keepEditing.current?.focus();
  }, [pendingAction]);

  function finishConfirmation(discard: boolean) {
    confirmation.current?.close();
    setPendingAction(null);
    if (discard) pendingAction?.();
  }

  function selectMood(id: string, parent?: VoiceProfile) {
    const voiceMood = parent?.moods.find((item) => item.id === id);
    setMoodId(id);
    setMood(voiceMood?.mood ?? "");
    setTranscript(voiceMood?.transcript ?? "");
    setRecipe(voiceMood?.recipe ?? EMPTY_RECIPE);
    setWav(undefined);
    setValid(false);
    setError("");
    setNotice("");
    setFileRevision((value) => value + 1);
  }

  function selectProfile(id: string) {
    const next = profiles.find((item) => item.id === id);
    setProfileId(id);
    setName(next?.name ?? "");
    setJapaneseName(next?.japanese_name ?? "");
    setRenaming(false);
    selectMood(next?.moods[0]?.id ?? "", next);
  }

  function saveResult(next: VoiceProfile, selected: string) {
    setProfileId(next.id);
    setName(next.name);
    setJapaneseName(next.japanese_name ?? "");
    selectMood(selected, next);
    setSourceRevision((value) => value + 1);
    setNotice(
      `${next.moods.find((item) => item.id === selected)?.mood ?? mood.trim()} saved`,
    );
    onSaved(next, selected);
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

  function audioForm(value: AudioRecipe) {
    const form = new FormData();
    if (wav) form.set("wav", wav);
    form.set("recipe", JSON.stringify(value));
    return form;
  }

  function save(event: FormEvent) {
    event.preventDefault();
    if (!valid || (!profile && !namesValid)) return;
    void run(async () => {
      const form = audioForm(recipe);
      form.set("mood", mood.trim());
      form.set("transcript", transcript.trim());
      if (!profileId) {
        form.set("name", name);
        form.set("japanese_name", japaneseName);
      }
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
          No voice profiles yet. Add both names, a mood, a WAV and a transcript
          to create your first voice.
        </p>
      )}
      <form onSubmit={save}>
        <fieldset disabled={busy}>
          <div className={profile ? styles.columns : styles.singleColumn}>
            <section
              className={styles.section}
              aria-labelledby="profile-details"
            >
              <h3 id="profile-details">Profile &amp; mood</h3>
              {profile && (
                <div className={styles.profilePicture}>
                  <AvatarUpload
                    label="Clone profile picture"
                    caption={cloneProfileLabel(profile)}
                    name={profile.japanese_name?.trim() || profile.name}
                    src={
                      profile.has_avatar
                        ? voiceProfileAvatarUrl(profile.id, avatarRevision)
                        : undefined
                    }
                    onUpload={(file) =>
                      void run(async () => {
                        const updated = await uploadVoiceProfileAvatar(
                          profile.id,
                          file,
                        );
                        setAvatarRevision((value) => value + 1);
                        onSaved(updated, moodId);
                      })
                    }
                    onRemove={() =>
                      void run(async () => {
                        await deleteVoiceProfileAvatar(profile.id);
                        onSaved({ ...profile, has_avatar: false }, moodId);
                      })
                    }
                  />
                </div>
              )}
              {profiles.length > 0 && (
                <div className={styles.row}>
                  <label>
                    Voice profile
                    <select
                      value={profileId}
                      onChange={(event) => {
                        const id = event.target.value;
                        guard(() => selectProfile(id));
                      }}
                    >
                      <option value="" disabled>
                        New voice profile
                      </option>
                      {profiles.map((item) => (
                        <option key={item.id} value={item.id}>
                          {cloneProfileLabel(item)}
                        </option>
                      ))}
                    </select>
                  </label>
                  {profileId && (
                    <button
                      type="button"
                      className={styles.secondary}
                      onClick={() => guard(() => selectProfile(""))}
                    >
                      Add voice profile
                    </button>
                  )}
                </div>
              )}
              {needsNames && (
                <p className={styles.hint} role="status">
                  Add both names to use this clone. All existing recordings will
                  be kept.
                </p>
              )}
              {editingNames && (
                <div>
                  <label>
                    English name
                    <input
                      placeholder="Kyoko"
                      required
                      maxLength={100}
                      aria-describedby="english-name-tip"
                      aria-invalid={!!name && !validEnglishName(name)}
                      value={name}
                      onChange={(event) => setName(event.target.value)}
                    />
                  </label>
                  <label>
                    Japanese name (Japanese characters)
                    <input
                      placeholder="きょうこ"
                      required
                      maxLength={100}
                      aria-describedby="japanese-name-tip"
                      aria-invalid={
                        !!japaneseName && !validJapaneseName(japaneseName)
                      }
                      value={japaneseName}
                      onChange={(event) => setJapaneseName(event.target.value)}
                    />
                  </label>
                  {profile && (
                    <button
                      type="button"
                      className={styles.secondary}
                      disabled={
                        !namesValid ||
                        (name === profile.name &&
                          japaneseName === (profile.japanese_name ?? ""))
                      }
                      onClick={() =>
                        void run(async () => {
                          const next = await renameVoiceProfile(
                            profileId,
                            name,
                            japaneseName,
                          );
                          setName(next.name);
                          setJapaneseName(next.japanese_name ?? "");
                          setRenaming(false);
                          onSaved(next, moodId);
                        })
                      }
                    >
                      Save profile name
                    </button>
                  )}
                </div>
              )}
              {editingNames && (
                <>
                  <p id="english-name-tip" className={styles.hint}>
                    Use A–Z letters only, e.g. Kyoko. No spaces or punctuation.
                  </p>
                  <p id="japanese-name-tip" className={styles.hint}>
                    Use hiragana, katakana, or kanji, e.g. きょうこ or 京子. No
                    spaces or punctuation.
                  </p>
                </>
              )}
              {profile && !editingNames && (
                <button
                  type="button"
                  className={styles.secondary}
                  onClick={() => {
                    setName(profile.name);
                    setJapaneseName(profile.japanese_name ?? "");
                    setRenaming(true);
                  }}
                >
                  Rename profile
                </button>
              )}
              {profile && (
                <div className={styles.row}>
                  <label>
                    Moods
                    <select
                      value={moodId}
                      onChange={(event) => {
                        const id = event.target.value;
                        guard(() => selectMood(id, profile));
                      }}
                    >
                      <option value="" disabled>
                        New mood
                      </option>
                      {profile.moods.map((voiceMood) => (
                        <option key={voiceMood.id} value={voiceMood.id}>
                          {voiceMood.mood}
                        </option>
                      ))}
                    </select>
                  </label>
                  <button
                    type="button"
                    className={styles.secondary}
                    disabled={!moodId}
                    onClick={() => guard(() => selectMood("", profile))}
                  >
                    Add mood
                  </button>
                </div>
              )}
              <label>
                Mood name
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
                  aria-describedby="transcript-tip"
                  required
                  maxLength={10000}
                  value={transcript}
                  onChange={(event) => setTranscript(event.target.value)}
                />
              </label>
              <p id="transcript-tip" className={styles.hint}>
                Type the words heard in the edited clip.
              </p>
            </section>
            <section
              className={styles.section}
              aria-labelledby="reference-audio"
            >
              <h3 id="reference-audio">Reference audio</h3>
              <label>
                {moodId ? "Replace WAV" : "Upload WAV"}
                <input
                  type="file"
                  key={fileRevision}
                  accept=".wav,audio/wav"
                  required={!moodId}
                  onChange={(event) => {
                    setWav(event.target.files?.[0]);
                    setRecipe(
                      event.target.files?.length
                        ? EMPTY_RECIPE
                        : (saved?.recipe ?? EMPTY_RECIPE),
                    );
                    setValid(false);
                  }}
                />
              </label>
              {!moodId && !wav && (
                <p className={styles.hint}>
                  Upload one WAV per mood. Use the exact words spoken in the
                  clip as its transcript.
                </p>
              )}
              {source && (
                <WaveformEditor
                  key={`${source}:${fileRevision}`}
                  source={source}
                  recipe={recipe}
                  savedRecipe={savedRecipe}
                  onChange={setRecipe}
                  onValid={setValid}
                  renderAudio={(value, signal) =>
                    previewVoiceMood(
                      profileId,
                      moodId,
                      audioForm(value),
                      signal,
                    )
                  }
                />
              )}
            </section>
          </div>
          <div className={styles.actions}>
            <button
              type="submit"
              disabled={!valid || (!profile && !namesValid)}
            >
              {moodId
                ? "Save mood"
                : profileId
                  ? "Add mood"
                  : "Create voice profile"}
            </button>
          </div>
        </fieldset>
      </form>
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
      {pendingAction && (
        <dialog
          ref={confirmation}
          className={styles.confirmation}
          role="alertdialog"
          aria-labelledby="discard-draft-title"
          onCancel={(event) => {
            event.preventDefault();
            event.stopPropagation();
            finishConfirmation(false);
          }}
        >
          <h3 id="discard-draft-title">
            Discard unsaved changes to{" "}
            {saved?.mood || mood.trim() || "this mood"}?
          </h3>
          <div className={styles.row}>
            <button
              ref={keepEditing}
              type="button"
              className={styles.secondary}
              onClick={() => finishConfirmation(false)}
            >
              Keep editing
            </button>
            <button type="button" onClick={() => finishConfirmation(true)}>
              Discard changes
            </button>
          </div>
        </dialog>
      )}
    </section>
  );
}
