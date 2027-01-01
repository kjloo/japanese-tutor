import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import styles from "./Avatar.module.css";

const MAX_CROP_SIDE = 512;
const MAX_PHOTO_BYTES = 5 * 1024 * 1024;

type Point = { x: number; y: number };
type ImageSize = { width: number; height: number };
type Framing = { zoom: number; center?: Point };

function midpoint(a: Point, b: Point): Point {
  return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
}

function distance(a: Point, b: Point) {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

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

function moveFrame(
  bounds: ImageSize,
  frame: Framing,
  from: Point,
  to: Point,
  factor: number,
): Framing {
  const previous = squareCrop(bounds, frame.zoom, frame.center);
  const zoom = Math.min(3, Math.max(1, frame.zoom * factor));
  const size = (previous.size * frame.zoom) / zoom;
  return {
    zoom,
    center: cropCenter(
      squareCrop(bounds, zoom, {
        x: previous.x + from.x * previous.size + (0.5 - to.x) * size,
        y: previous.y + from.y * previous.size + (0.5 - to.y) * size,
      }),
    ),
  };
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
  const position = useRef<HTMLDivElement>(null);
  const pointers = useRef(new Map<number, Point>());
  const [url, setUrl] = useState("");
  const [bounds, setBounds] = useState<ImageSize>();
  const [frame, setFrame] = useState<Framing>({ zoom: 1 });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const oversize = file.size > MAX_PHOTO_BYTES;
  const crop = bounds && squareCrop(bounds, frame.zoom, frame.center);

  useLayoutEffect(() => {
    const modal = dialog.current;
    modal?.showModal();
    return () => {
      if (modal?.open) modal.close();
    };
  }, []);

  useLayoutEffect(() => {
    function handleEscape(event: KeyboardEvent) {
      if (event.key !== "Escape" || event.isComposing || !dialog.current?.open)
        return;
      event.preventDefault();
      event.stopImmediatePropagation();
      dialog.current.close();
      onCancel();
    }
    window.addEventListener("keydown", handleEscape, { capture: true });
    return () => window.removeEventListener("keydown", handleEscape, true);
  }, [onCancel]);

  useEffect(() => {
    if (oversize) return;
    const source = URL.createObjectURL(file);
    setUrl(source);
    return () => URL.revokeObjectURL(source);
  }, [file, oversize]);

  useLayoutEffect(() => {
    if (bounds && preview.current && image.current) {
      drawCrop(
        preview.current,
        image.current,
        squareCrop(bounds, frame.zoom, frame.center),
      );
    }
  }, [bounds, frame]);

  useEffect(() => {
    const target = position.current;
    if (!target || !bounds) return;
    const imageBounds = bounds;
    const handleWheel = (event: WheelEvent) => {
      const { left, top, width } = target.getBoundingClientRect();
      if (!width || !event.deltaY) return;
      event.preventDefault();
      const anchor = {
        x: (event.clientX - left) / width,
        y: (event.clientY - top) / width,
      };
      const unit =
        event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? width : 1;
      const factor = Math.exp((-event.deltaY * unit) / 500);
      setFrame((current) =>
        moveFrame(imageBounds, current, anchor, anchor, factor),
      );
    };
    target.addEventListener("wheel", handleWheel, { passive: false });
    return () => target.removeEventListener("wheel", handleWheel);
  }, [bounds]);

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
        Drag to position the photo. Scroll or pinch over the circle to zoom.
        With the crop focused, use arrow keys to move and + or − to zoom.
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
        ref={position}
        className={styles.cropPreview}
        role="group"
        aria-label="Crop position"
        tabIndex={crop ? 0 : undefined}
        onPointerDown={(event) => {
          if (!crop || event.button !== 0 || pointers.current.size === 2)
            return;
          pointers.current.set(event.pointerId, {
            x: event.clientX,
            y: event.clientY,
          });
          event.currentTarget.setPointerCapture(event.pointerId);
        }}
        onPointerMove={(event) => {
          const previous = pointers.current.get(event.pointerId);
          if (!bounds || !previous) return;
          const { left, top, width } =
            event.currentTarget.getBoundingClientRect();
          if (!width) return;
          const next = { x: event.clientX, y: event.clientY };
          const other = [...pointers.current].find(
            ([id]) => id !== event.pointerId,
          )?.[1];
          pointers.current.set(event.pointerId, next);
          const relative = ({ x, y }: Point) => ({
            x: (x - left) / width,
            y: (y - top) / width,
          });
          const from = relative(other ? midpoint(previous, other) : previous);
          const to = relative(other ? midpoint(next, other) : next);
          const factor = other
            ? Math.max(1, distance(next, other)) /
              Math.max(1, distance(previous, other))
            : 1;
          setFrame((current) => moveFrame(bounds, current, from, to, factor));
        }}
        onPointerUp={(event) => pointers.current.delete(event.pointerId)}
        onPointerCancel={(event) => pointers.current.delete(event.pointerId)}
        onLostPointerCapture={(event) =>
          pointers.current.delete(event.pointerId)
        }
        onKeyDown={(event) => {
          if (
            !bounds ||
            !crop ||
            event.ctrlKey ||
            event.metaKey ||
            event.altKey
          )
            return;
          const anchor = { x: 0.5, y: 0.5 };
          const to = { ...anchor };
          let factor = 1;
          switch (event.key) {
            case "ArrowLeft":
              to.x -= 0.05;
              break;
            case "ArrowRight":
              to.x += 0.05;
              break;
            case "ArrowUp":
              to.y -= 0.05;
              break;
            case "ArrowDown":
              to.y += 0.05;
              break;
            case "+":
            case "=":
              factor = 1.2;
              break;
            case "-":
              factor = 1 / 1.2;
              break;
            default:
              return;
          }
          event.preventDefault();
          setFrame((current) => moveFrame(bounds, current, anchor, to, factor));
        }}
      >
        <canvas
          ref={preview}
          width={MAX_CROP_SIDE}
          height={MAX_CROP_SIDE}
          aria-hidden="true"
        />
      </div>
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
