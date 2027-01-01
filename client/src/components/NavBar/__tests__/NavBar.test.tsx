import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import NavBar from "../NavBar";

describe("NavBar", () => {
  it("keeps Home and Mine available while capabilities are loading", () => {
    render(
      <MemoryRouter>
        <NavBar capabilities={null} />
      </MemoryRouter>,
    );

    const nav = within(
      screen.getByRole("navigation", { name: "Main navigation" }),
    );
    expect(nav.getByRole("link", { name: "Home" })).toHaveAttribute(
      "href",
      "/",
    );
    expect(nav.getByRole("link", { name: "Mine" })).toHaveAttribute(
      "href",
      "/mine",
    );
    expect(nav.queryByRole("link", { name: "Chat" })).not.toBeInTheDocument();
    expect(nav.queryByRole("link", { name: "TTS" })).not.toBeInTheDocument();
  });

  it("only shows optional links whose capability is true", () => {
    const { rerender } = render(
      <MemoryRouter>
        <NavBar capabilities={{ chat: false, tts: false }} />
      </MemoryRouter>,
    );

    expect(
      screen.queryByRole("link", { name: "Chat" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "TTS" })).not.toBeInTheDocument();

    rerender(
      <MemoryRouter>
        <NavBar capabilities={{ chat: true, tts: false }} />
      </MemoryRouter>,
    );
    expect(screen.getByRole("link", { name: "Chat" })).toHaveAttribute(
      "href",
      "/chat",
    );
    expect(screen.queryByRole("link", { name: "TTS" })).not.toBeInTheDocument();

    rerender(
      <MemoryRouter>
        <NavBar capabilities={{ chat: true, tts: true }} />
      </MemoryRouter>,
    );
    expect(screen.getByRole("link", { name: "TTS" })).toHaveAttribute(
      "href",
      "/tts",
    );
  });

  it("updates the current page when following a navigation link", () => {
    render(
      <MemoryRouter>
        <NavBar capabilities={null} />
      </MemoryRouter>,
    );
    const home = screen.getByRole("link", { name: "Home" });
    const mine = screen.getByRole("link", { name: "Mine" });
    expect(home).toHaveAttribute("aria-current", "page");

    fireEvent.click(mine);
    expect(mine).toHaveAttribute("aria-current", "page");
    expect(home).not.toHaveAttribute("aria-current");

    fireEvent.click(home);
    expect(home).toHaveAttribute("aria-current", "page");
    expect(mine).not.toHaveAttribute("aria-current");
  });
});
