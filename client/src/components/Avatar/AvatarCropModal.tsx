import {
  useEffect,
  useId,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import styles from "./Avatar.module.css";

const MAX_CROP_SIDE = 512;
const MAX_PHOTO_BYTES = 5 * 1024 * 1024;

type Point = { x: number; y: number };
type ImageSize = { width: number; height: number };

function squareCrop(
  { width, height }: ImageSize,
  zoom: number,
  center?: Point,
) {
  const size = Math.min(width, height) / zoom;
  return {
    x: Math.min(Math.max((center?.x ?? width / 2) - size / 2, 0), width - size),
    y: Math.min(
      Math.max((center?.y ?? height / 2) - size / 2, 0),
      height - size,
    ),
    size,
  };
}

function cropCenter({ x, y, size }: ReturnType<typeof squareCrop>): Point {
  return { x: x + size / 2, y: y + size / 2 };
}

function drawCrop(
  canvas: HTMLCanvasElement,
  image: HTMLImageElement,
  { x, y, size }: ReturnType<typeof squareCrop>,
) {
  const context = canvas.getContext("2d");
  if (!context) return false;
  context.clearRect(0, 0, canvas.width, canvas.height);
  context.drawImage(image, x, y, size, size, 0, 0, canvas.width, canvas.height);
  return true;
}

export default function AvatarCropModal({
  file,
  onCancel,
  onSave,
}: {
  file: File;
  onCancel: () => void;
  onSave: (file: File) => void;
}) {
  const title = useId();
  const instructions = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const image = useRef<HTMLImageElement>(null);
  const preview = useRef<HTMLCanvasElement>(null);
  const drag = useRef<{
    id: number;
    origin: Point;
    center: Point;
    sourcePerPixel: number;
  } | null>(null);
  const [url, setUrl] = useState("");
  const [bounds, setBounds] = useState<ImageSize>();
  const [center, setCenter] = useState<Point>();
  const [zoom, setZoom] = useState(1);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const oversize = file.size > MAX_PHOTO_BYTES;
  const crop = useMemo(
    () => bounds && squareCrop(bounds, zoom, center),
    [bounds, center, zoom],
  );

  useLayoutEffect(() => {
    const modal = dialog.current;
    modal?.showModal();
    return () => {
      if (modal?.open) modal.close();
    };
  }, []);

  useEffect(() => {
    if (oversize) return;
    const source = URL.createObjectURL(file);
    setUrl(source);
    return () => URL.revokeObjectURL(source);
  }, [file, oversize]);

  useLayoutEffect(() => {
    if (crop && preview.current && image.current) {
      drawCrop(preview.current, image.current, crop);
    }
  }, [crop]);

  function close() {
    dialog.current?.close();
    onCancel();
  }

  function save() {
    if (!crop || !image.current || saving) return;
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = Math.min(
      MAX_CROP_SIDE,
      Math.max(1, Math.round(crop.size)),
    );
    if (!drawCrop(canvas, image.current, crop)) {
      setError("Could not save this crop.");
      return;
    }
    setError("");
    setSaving(true);
    canvas.toBlob((blob) => {
      if (!dialog.current?.open) return;
      setSaving(false);
      if (!blob) {
        setError("Could not save this crop.");
        return;
      }
      dialog.current.close();
      onSave(new File([blob], "avatar.png", { type: "image/png" }));
    }, "image/png");
  }

  return (
    <dialog
      ref={dialog}
      className={styles.cropDialog}
      aria-modal="true"
      aria-labelledby={title}
      aria-describedby={instructions}
      onCancel={(event) => {
        event.preventDefault();
        event.stopPropagation();
        close();
      }}
    >
      <h2 id={title}>Crop profile picture</h2>
      <p id={instructions}>
        Drag the photo or use the arrow keys to position it. Zoom to adjust what
        appears inside the circle.
      </p>
      {url && (
        <img
          ref={image}
          src={url}
          alt="Photo to crop"
          hidden
          onLoad={({ currentTarget }) => {
            const { naturalWidth: width, naturalHeight: height } =
              currentTarget;
            if (width && height) setBounds({ width, height });
            else setError("Could not open this photo.");
          }}
          onError={() => setError("Could not open this photo.")}
        />
      )}
      <div
        className={styles.cropPreview}
        role="group"
        aria-label="Crop position"
        tabIndex={crop ? 0 : undefined}
        onPointerDown={(event) => {
          if (!crop || event.button !== 0 || drag.current) return;
          drag.current = {
            id: event.pointerId,
            origin: { x: event.clientX, y: event.clientY },
            center: cropCenter(crop),
            sourcePerPixel:
              crop.size / event.currentTarget.getBoundingClientRect().width,
          };
          event.currentTarget.setPointerCapture(event.pointerId);
        }}
        onPointerMove={(event) => {
          const start = drag.current;
          if (!bounds || start?.id !== event.pointerId) return;
          setCenter(
            cropCenter(
              squareCrop(bounds, zoom, {
                x:
                  start.center.x -
                  (event.clientX - start.origin.x) * start.sourcePerPixel,
                y:
                  start.center.y -
                  (event.clientY - start.origin.y) * start.sourcePerPixel,
              }),
            ),
          );
        }}
        onLostPointerCapture={(event) => {
          if (drag.current?.id === event.pointerId) drag.current = null;
        }}
        onKeyDown={(event) => {
          if (!bounds || !crop) return;
          const step = crop.size / 20;
          const position = cropCenter(crop);
          switch (event.key) {
            case "ArrowLeft":
              position.x += step;
              break;
            case "ArrowRight":
              position.x -= step;
              break;
            case "ArrowUp":
              position.y += step;
              break;
            case "ArrowDown":
              position.y -= step;
              break;
            default:
              return;
          }
          event.preventDefault();
          setCenter(cropCenter(squareCrop(bounds, zoom, position)));
        }}
      >
        <canvas
          ref={preview}
          width={MAX_CROP_SIDE}
          height={MAX_CROP_SIDE}
          aria-hidden="true"
        />
      </div>
      <label className={styles.zoom}>
        Zoom
        <input
          type="range"
          min={1}
          max={3}
          step={0.01}
          value={zoom}
          disabled={!crop}
          onChange={(event) => {
            if (!bounds || !crop) return;
            const next = Number(event.target.value);
            setCenter(cropCenter(squareCrop(bounds, next, cropCenter(crop))));
            setZoom(next);
          }}
        />
      </label>
      {(oversize || error) && (
        <p role="alert">{oversize ? "Choose a photo up to 5 MiB." : error}</p>
      )}
      <div className={styles.cropActions}>
        <button type="button" onClick={close}>
          Cancel
        </button>
        <button type="button" disabled={!crop || saving} onClick={save}>
          Save crop
        </button>
      </div>
    </dialog>
  );
}
