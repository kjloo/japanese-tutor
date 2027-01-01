import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  confirmAvatarCrop,
  croppedAvatar,
  loadAvatarCrop,
  mockAvatarCrop,
} from "../../../../test/avatarCrop";
import { Avatar, AvatarUpload } from "../Avatar";

describe("Avatar", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("shows the initial when an avatar cannot be loaded", () => {
    const view = render(
      <Avatar name="ゆい" label="Yui avatar" src="/missing.png" />,
    );
    fireEvent.error(screen.getByAltText("Yui avatar"));
    expect(screen.getByRole("img", { name: "Yui avatar" })).toHaveTextContent(
      "ゆ",
    );
    view.rerender(<Avatar name="ゆい" label="Yui avatar" src="/updated.png" />);
    expect(screen.getByAltText("Yui avatar")).toHaveAttribute(
      "src",
      "/updated.png",
    );
  });

  it.each([
    { name: "Arima", initial: "A" },
    { name: undefined, initial: "C" },
    { name: "", initial: "•" },
  ])(
    "shows $initial for the preview name $name when there is no picture",
    ({ name, initial }) => {
      render(
        <AvatarUpload
          name={name}
          label="Clone profile picture"
          onUpload={vi.fn()}
          onRemove={vi.fn()}
        />,
      );
      expect(
        screen.getByRole("img", { name: "Clone profile picture preview" }),
      ).toHaveTextContent(initial);
    },
  );

  it("uses the named picture as the file picker trigger", () => {
    const { drawImage, revokeObjectURL } = mockAvatarCrop();
    const onUpload = vi.fn();
    const file = new File(["image"], "portrait.jpg", { type: "image/jpeg" });
    render(
      <AvatarUpload
        label="Clone profile picture"
        name="有馬"
        caption="Arima (有馬)"
        onUpload={onUpload}
        onRemove={vi.fn()}
      />,
    );
    const group = screen.getByRole("group", { name: "Arima (有馬)" });
    const input = screen.getByLabelText("Clone profile picture");
    expect(group).toContainElement(input);
    expect(input.closest("label")).toContainElement(
      screen.getByRole("img", { name: "Clone profile picture preview" }),
    );
    expect(input).toHaveAccessibleDescription(/512 × 512 px/);
    expect(screen.queryByRole("button", { name: /remove/i })).toBeNull();
    fireEvent.change(input, { target: { files: [] } });
    expect(onUpload).not.toHaveBeenCalled();
    fireEvent.change(input, { target: { files: [file] } });
    expect(
      screen.getByRole("dialog", { name: "Crop profile picture" }),
    ).toBeInTheDocument();
    expect(onUpload).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Save crop" })).toBeDisabled();
    const image = loadAvatarCrop();
    const crop = screen.getByRole("group", { name: "Crop position" });
    expect(screen.queryByRole("slider")).not.toBeInTheDocument();
    fireEvent.keyDown(crop, { key: "+" });
    expect(drawImage.mock.lastCall?.[3]).toBeCloseTo(400 / 1.2);
    fireEvent.keyDown(crop, { key: "-" });
    expect(drawImage).toHaveBeenLastCalledWith(
      image,
      200,
      0,
      400,
      400,
      0,
      0,
      512,
      512,
    );
    fireEvent.keyDown(crop, { key: "ArrowRight" });
    fireEvent.click(screen.getByRole("button", { name: "Save crop" }));
    expect(drawImage).toHaveBeenLastCalledWith(
      image,
      180,
      0,
      400,
      400,
      0,
      0,
      400,
      400,
    );
    expect(onUpload).toHaveBeenCalledWith(croppedAvatar());
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:avatar-crop");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it.each([
    { key: "+", ctrlKey: true },
    { key: "-", metaKey: true },
    { key: "+", altKey: true },
  ])("leaves modified shortcut $key unhandled (%j)", (shortcut) => {
    const { drawImage } = mockAvatarCrop();
    render(
      <AvatarUpload
        label="Clone profile picture"
        onUpload={vi.fn()}
        onRemove={vi.fn()}
      />,
    );
    fireEvent.change(screen.getByLabelText("Clone profile picture"), {
      target: {
        files: [new File(["image"], "photo.png", { type: "image/png" })],
      },
    });
    loadAvatarCrop();
    const crop = screen.getByRole("group", { name: "Crop position" });
    fireEvent.keyDown(crop, { key: "+" });
    drawImage.mockClear();
    expect(fireEvent.keyDown(crop, shortcut)).toBe(true);
    expect(drawImage).not.toHaveBeenCalled();
  });

  it("zooms with the wheel and pinches, then pans with the remaining pointer", () => {
    const { drawImage } = mockAvatarCrop();
    render(
      <AvatarUpload
        label="Clone profile picture"
        onUpload={vi.fn()}
        onRemove={vi.fn()}
      />,
    );
    fireEvent.change(screen.getByLabelText("Clone profile picture"), {
      target: {
        files: [new File(["image"], "photo.png", { type: "image/png" })],
      },
    });
    const crop = screen.getByRole("group", { name: "Crop position" });
    vi.spyOn(crop, "getBoundingClientRect").mockReturnValue(
      new DOMRect(0, 0, 200, 200),
    );
    const wheel = () =>
      fireEvent.wheel(crop, { clientX: 100, clientY: 100, deltaY: -80 });
    expect(wheel()).toBe(true);
    expect(drawImage).not.toHaveBeenCalled();
    loadAvatarCrop();
    expect(wheel()).toBe(false);
    expect(drawImage.mock.lastCall?.[3]).toBeLessThan(400);
    fireEvent.keyDown(crop, { key: "-" });
    const capture = vi.fn();
    crop.setPointerCapture = capture;
    fireEvent.pointerDown(crop, {
      pointerId: 1,
      clientX: 50,
      clientY: 100,
      button: 0,
    });
    fireEvent.pointerDown(crop, {
      pointerId: 2,
      clientX: 150,
      clientY: 100,
      button: 0,
    });
    expect(capture.mock.calls).toEqual([[1], [2]]);
    fireEvent.pointerMove(crop, { pointerId: 2, clientX: 200, clientY: 100 });
    const [, x, y, size] = drawImage.mock.lastCall!;
    expect(size).toBeCloseTo(400 / 1.5);
    fireEvent.pointerUp(crop, { pointerId: 2 });
    fireEvent.pointerMove(crop, { pointerId: 1, clientX: 70, clientY: 100 });
    expect(drawImage.mock.lastCall?.[1]).toBeCloseTo(x - size / 10);
    expect(drawImage.mock.lastCall?.[2]).toBeCloseTo(y);
    expect(drawImage.mock.lastCall?.[3]).toBe(size);
  });

  it.each(["Cancel", "native cancel", "Escape keydown"])(
    "discards the crop with %s without uploading",
    (action) => {
      const { revokeObjectURL } = mockAvatarCrop();
      const onUpload = vi.fn();
      render(
        <AvatarUpload
          label="Clone profile picture"
          onUpload={onUpload}
          onRemove={vi.fn()}
        />,
      );
      fireEvent.change(screen.getByLabelText("Clone profile picture"), {
        target: {
          files: [new File(["image"], "photo.png", { type: "image/png" })],
        },
      });
      const dialog = screen.getByRole("dialog", {
        name: "Crop profile picture",
      });
      if (action === "Escape keydown") {
        const shortcut = vi.fn();
        window.addEventListener("keydown", shortcut);
        try {
          expect(
            fireEvent.keyDown(dialog, { key: "Escape", code: "Escape" }),
          ).toBe(false);
          expect(shortcut).not.toHaveBeenCalled();
        } finally {
          window.removeEventListener("keydown", shortcut);
        }
      } else if (action === "native cancel")
        fireEvent(dialog, new Event("cancel", { cancelable: true }));
      else fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
      expect(onUpload).not.toHaveBeenCalled();
      expect(revokeObjectURL).toHaveBeenCalledWith("blob:avatar-crop");
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    },
  );

  it("reports an unreadable image or a failed export without uploading", () => {
    const { toBlob } = mockAvatarCrop();
    toBlob.mockImplementation((callback) => callback(null));
    const onUpload = vi.fn();
    render(
      <AvatarUpload
        label="Clone profile picture"
        onUpload={onUpload}
        onRemove={vi.fn()}
      />,
    );
    const selectPhoto = () => {
      fireEvent.change(screen.getByLabelText("Clone profile picture"), {
        target: {
          files: [new File(["image"], "photo.png", { type: "image/png" })],
        },
      });
    };
    selectPhoto();
    fireEvent.error(screen.getByAltText("Photo to crop"));
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Could not open this photo.",
    );
    expect(screen.getByRole("button", { name: "Save crop" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    selectPhoto();
    confirmAvatarCrop();
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Could not save this crop.",
    );
    expect(onUpload).not.toHaveBeenCalled();
  });

  it("does not decode photos over the upload size limit", () => {
    mockAvatarCrop();
    const onUpload = vi.fn();
    render(
      <AvatarUpload
        label="Clone profile picture"
        onUpload={onUpload}
        onRemove={vi.fn()}
      />,
    );
    fireEvent.change(screen.getByLabelText("Clone profile picture"), {
      target: {
        files: [new File([new Uint8Array(5 * 1024 * 1024 + 1)], "large.png")],
      },
    });
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Choose a photo up to 5 MiB.",
    );
    expect(URL.createObjectURL).not.toHaveBeenCalled();
    expect(onUpload).not.toHaveBeenCalled();
  });

  it("explains resizing and lets a learner replace or remove their photo", () => {
    mockAvatarCrop();
    const onUpload = vi.fn();
    const onRemove = vi.fn();
    const file = new File(["image"], "portrait.jpg", { type: "image/jpeg" });
    render(
      <AvatarUpload
        label="Your profile picture"
        src="/portrait.png"
        onUpload={onUpload}
        onRemove={onRemove}
      />,
    );
    expect(screen.getByText(/512 × 512 px/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Your profile picture"), {
      target: { files: [file] },
    });
    confirmAvatarCrop();
    expect(onUpload).toHaveBeenCalledWith(croppedAvatar());
    fireEvent.click(
      screen.getByRole("button", { name: "Remove your profile picture" }),
    );
    expect(onRemove).toHaveBeenCalledOnce();
  });
});
