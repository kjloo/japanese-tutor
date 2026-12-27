import { useId, useState } from "react";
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
  src,
  onUpload,
  onRemove,
  disabled,
}: {
  label: string;
  src?: string;
  onUpload: (file: File) => void;
  onRemove: () => void;
  disabled?: boolean;
}) {
  const hint = useId();
  return (
    <div className={styles.upload}>
      <Avatar src={src} name={label} label={`${label} preview`} />
      <div className={styles.controls}>
        <label>
          {label}
          <input
            type="file"
            accept="image/png,image/jpeg,image/webp,image/gif"
            aria-describedby={hint}
            disabled={disabled}
            onChange={(event) => {
              const file = event.target.files?.[0];
              event.target.value = "";
              if (file) onUpload(file);
            }}
          />
        </label>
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
    </div>
  );
}
