import { fireEvent, screen } from "@testing-library/react";
import { vi } from "vitest";

export function mockAvatarCrop() {
  HTMLDialogElement.prototype.showModal ??= function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close ??= function () {
    this.open = false;
  };
  const revokeObjectURL = vi.fn();
  vi.stubGlobal(
    "URL",
    Object.assign(class extends URL {}, {
      createObjectURL: vi.fn(() => "blob:avatar-crop"),
      revokeObjectURL,
    }),
  );
  const drawImage = vi.fn();
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(
    { clearRect: vi.fn(), drawImage } as unknown as CanvasRenderingContext2D,
  );
  const toBlob = vi
    .spyOn(HTMLCanvasElement.prototype, "toBlob")
    .mockImplementation((callback) =>
      callback(new Blob(["cropped"], { type: "image/png" })),
    );
  return { drawImage, revokeObjectURL, toBlob };
}

export function loadAvatarCrop() {
  const image = screen.getByAltText("Photo to crop");
  Object.defineProperties(image, {
    naturalWidth: { value: 800 },
    naturalHeight: { value: 400 },
  });
  fireEvent.load(image);
  return image;
}

export function confirmAvatarCrop() {
  loadAvatarCrop();
  fireEvent.click(screen.getByRole("button", { name: "Save crop" }));
}

export function croppedAvatar() {
  return new File(["cropped"], "avatar.png", { type: "image/png" });
}
