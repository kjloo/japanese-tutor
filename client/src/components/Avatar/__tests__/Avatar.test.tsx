import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Avatar, AvatarUpload } from "../Avatar";

describe("Avatar", () => {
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

  it("explains resizing and lets a learner replace or remove their photo", () => {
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
    expect(onUpload).toHaveBeenCalledWith(file);
    fireEvent.click(
      screen.getByRole("button", { name: "Remove your profile picture" }),
    );
    expect(onRemove).toHaveBeenCalledOnce();
  });
});
