import {
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
  type MouseEvent,
  type RefObject,
} from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { toApiError } from "../../api/client";
import {
  deleteLearnerAvatar,
  fetchLearnerAvatarStatus,
  fetchProfiles,
  learnerAvatarUrl,
  uploadLearnerAvatar,
  type VoiceProfile,
} from "../../api/speech";
import type { Capabilities } from "../../api/system";
import CapabilityGate from "../../features/CapabilityGate";
import { optionalFeatures } from "../../features/optionalFeatures";
import AnkiCard from "../AnkiCard/AnkiCard";
import { AvatarUpload } from "../Avatar/Avatar";
import VoiceProfileEditor from "../TTS/VoiceProfileEditor";
import styles from "./Settings.module.css";

const categories = [
  { id: "profile", label: "My Profile", description: "Your profile picture" },
  {
    id: "voice-profiles",
    label: "Voice Profiles",
    description: "Clone voices and moods",
  },
  {
    id: "anki",
    label: "Anki",
    description: "Decks, note types, and field mappings",
  },
] as const;

const mobileQuery = "(max-width: 768px)";
const tts = optionalFeatures.find(({ capability }) => capability === "tts")!;

function subscribeToViewport(notify: () => void) {
  const query = window.matchMedia?.(mobileQuery);
  query?.addEventListener("change", notify);
  return () => query?.removeEventListener("change", notify);
}

function isMobileViewport() {
  return window.matchMedia?.(mobileQuery).matches ?? false;
}

export default function Settings({
  capabilities,
}: {
  capabilities: Capabilities | null;
}) {
  const { section } = useParams();
  const navigate = useNavigate();
  const closeVoiceRequest = useRef<(() => void) | null>(null);
  const pendingPath = useRef<string | null>(null);
  const mobile = useSyncExternalStore(
    subscribeToViewport,
    isMobileViewport,
    () => false,
  );
  const active = categories.find(({ id }) => id === (section ?? "profile"));
  const showCategories = !mobile || !section;

  function guardVoiceNavigation(
    event: MouseEvent<HTMLAnchorElement>,
    path: string,
  ) {
    if (
      active?.id !== "voice-profiles" ||
      path === "/settings/voice-profiles" ||
      !closeVoiceRequest.current ||
      event.defaultPrevented ||
      event.button !== 0 ||
      event.metaKey ||
      event.altKey ||
      event.ctrlKey ||
      event.shiftKey
    )
      return;

    event.preventDefault();
    pendingPath.current = path;
    closeVoiceRequest.current();
  }

  function finishVoiceNavigation() {
    const path = pendingPath.current;
    pendingPath.current = null;
    if (path) void navigate(path);
  }

  return (
    <section className={styles.settings} aria-label="Settings">
      {showCategories ? (
        <h1 className={styles.heading}>Settings</h1>
      ) : (
        <Link
          className={styles.back}
          to="/settings"
          onClick={(event) => guardVoiceNavigation(event, "/settings")}
        >
          <span aria-hidden="true">←</span> Settings
        </Link>
      )}
      <div className={styles.layout}>
        {showCategories && (
          <nav className={styles.categories} aria-label="Settings categories">
            {categories.map(({ id, label, description }) => (
              <Link
                key={id}
                to={`/settings/${id}`}
                onClick={(event) =>
                  guardVoiceNavigation(event, `/settings/${id}`)
                }
                aria-current={!mobile && active?.id === id ? "page" : undefined}
              >
                <span>
                  <strong>{label}</strong>
                  <small>{description}</small>
                </span>
                <span className={styles.chevron} aria-hidden="true">
                  ›
                </span>
              </Link>
            ))}
          </nav>
        )}
        {(!mobile || section) && (
          <div className={styles.detail}>
            {!active ? (
              <p>Page not found</p>
            ) : active.id === "anki" ? (
              <AnkiCard />
            ) : (
              <>
                <h2>{active.label}</h2>
                {active.id === "profile" ? (
                  <ProfileSettings />
                ) : (
                  <CapabilityGate
                    capabilities={capabilities}
                    required={tts.capability}
                    pending={<p role="status">Loading…</p>}
                    unavailable={
                      <div>
                        <p>
                          {tts.label} is not enabled because it has not been
                          configured on the server.
                        </p>
                        <a href={tts.setup.href}>{tts.setup.label}</a>
                      </div>
                    }
                  >
                    <VoiceSettings
                      closeRequest={closeVoiceRequest}
                      onClose={finishVoiceNavigation}
                    />
                  </CapabilityGate>
                )}
              </>
            )}
          </div>
        )}
      </div>
    </section>
  );
}

function ProfileSettings() {
  const [hasAvatar, setHasAvatar] = useState(false);
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    void fetchLearnerAvatarStatus()
      .then(
        ({ has_avatar }) => {
          if (active) setHasAvatar(has_avatar);
        },
        () => {
          if (active) setError("Could not load your profile picture.");
        },
      )
      .finally(() => {
        if (active) setBusy(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function changeAvatar(file?: File) {
    setBusy(true);
    setError("");
    try {
      if (file) {
        const { has_avatar } = await uploadLearnerAvatar(file);
        setHasAvatar(has_avatar);
        setRevision((value) => value + 1);
      } else {
        await deleteLearnerAvatar();
        setHasAvatar(false);
      }
    } catch (failure) {
      setError(
        toApiError(failure, "Could not update your profile picture.").message,
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <AvatarUpload
        label="Your profile picture"
        src={hasAvatar ? learnerAvatarUrl(revision) : undefined}
        disabled={busy}
        onUpload={(file) => void changeAvatar(file)}
        onRemove={() => void changeAvatar()}
      />
      {error && <p role="alert">{error}</p>}
    </>
  );
}

function VoiceSettings({
  closeRequest,
  onClose,
}: {
  closeRequest: RefObject<(() => void) | null>;
  onClose: () => void;
}) {
  const [profiles, setProfiles] = useState<VoiceProfile[]>();
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    void fetchProfiles().then(
      (items) => {
        if (active) setProfiles(items);
      },
      (failure) => {
        if (active)
          setError(
            toApiError(failure, "Could not load voice profiles.").message,
          );
      },
    );
    return () => {
      active = false;
    };
  }, []);

  if (error) return <p role="alert">{error}</p>;
  if (!profiles) return <p role="status">Loading voice profiles…</p>;

  return (
    <VoiceProfileEditor
      profiles={profiles}
      closeRequest={closeRequest}
      onClose={onClose}
      onSaved={(profile) =>
        setProfiles((items) =>
          [
            ...(items ?? []).filter(({ id }) => id !== profile.id),
            profile,
          ].sort((a, b) => a.name.localeCompare(b.name)),
        )
      }
    />
  );
}
