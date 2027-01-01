import { faCamera } from "@fortawesome/free-solid-svg-icons";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import { useId, useState } from "react";
import AvatarCropModal from "./AvatarCropModal";
import styles from "./Avatar.module.css";

export function Avatar({
  src,
  name,
  label,
}: {
  src?: string;
  name: string;
  label: string;
}) {
  return <AvatarImage key={src} src={src} name={name} label={label} />;
}

function AvatarImage({
  src,
  name,
  label,
}: {
  src?: string;
  name: string;
  label: string;
}) {
  const [failed, setFailed] = useState(false);
  return src && !failed ? (
    <img
      className={styles.avatar}
      src={src}
      alt={label}
      onError={() => setFailed(true)}
    />
  ) : (
    <span className={styles.avatar} role="img" aria-label={label}>
      {Array.from(name.trim())[0]?.toLocaleUpperCase() || "•"}
    </span>
  );
}

export function AvatarUpload({
  label,
  name,
  caption,
  src,
  onUpload,
  onRemove,
  disabled,
}: {
  label: string;
  name?: string;
  caption?: string;
  src?: string;
  onUpload: (file: File) => void;
  onRemove: () => void;
  disabled?: boolean;
}) {
  const hint = useId();
  const captionId = useId();
  const [photo, setPhoto] = useState<File>();
  const preview = (
    <Avatar src={src} name={name ?? label} label={`${label} preview`} />
  );
  const input = (
    <input
      type="file"
      accept="image/png,image/jpeg,image/webp,image/gif"
      aria-label={label}
      aria-describedby={hint}
      className={caption ? styles.fileInput : undefined}
      disabled={disabled}
      onChange={(event) => {
        const file = event.target.files?.[0];
        event.target.value = "";
        if (file) setPhoto(file);
      }}
    />
  );
  return (
    <div
      className={
        caption ? `${styles.upload} ${styles.namedUpload}` : styles.upload
      }
      role={caption ? "group" : undefined}
      aria-labelledby={caption ? captionId : undefined}
    >
      {caption ? (
        <label className={styles.pictureTrigger} title={label}>
          {preview}
          <span className={styles.cameraBadge} aria-hidden="true">
            <FontAwesomeIcon icon={faCamera} />
          </span>
          {input}
        </label>
      ) : (
        preview
      )}
      <div className={styles.controls}>
        {caption ? (
          <strong id={captionId}>{caption}</strong>
        ) : (
          <label>
            {label}
            {input}
          </label>
        )}
        <small id={hint}>
          PNG, JPEG, WebP or GIF, up to 5 MiB. Larger photos are resized to fit
          within 512 × 512 px.
        </small>
        {src && (
          <button type="button" disabled={disabled} onClick={onRemove}>
            Remove {label.toLowerCase()}
          </button>
        )}
      </div>
      {photo && (
        <AvatarCropModal
          file={photo}
          onCancel={() => setPhoto(undefined)}
          onSave={(cropped) => {
            setPhoto(undefined);
            onUpload(cropped);
          }}
        />
      )}
    </div>
  );
}
