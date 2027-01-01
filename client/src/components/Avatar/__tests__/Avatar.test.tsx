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
    fireEvent.change(screen.getByRole("slider", { name: "Zoom" }), {
      target: { value: "2" },
    });
    fireEvent.keyDown(screen.getByRole("group", { name: "Crop position" }), {
      key: "ArrowRight",
    });
    fireEvent.click(screen.getByRole("button", { name: "Save crop" }));
    expect(drawImage).toHaveBeenLastCalledWith(
      image,
      290,
      100,
      200,
      200,
      0,
      0,
      200,
      200,
    );
    expect(onUpload).toHaveBeenCalledWith(croppedAvatar());
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:avatar-crop");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it.each(["Cancel", "Escape"])(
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
      if (action === "Escape")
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
