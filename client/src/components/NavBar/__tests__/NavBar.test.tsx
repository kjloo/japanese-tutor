import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import NavBar from "../NavBar";

describe("NavBar", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  function useMobileViewport() {
    vi.stubGlobal("matchMedia", () => ({
      matches: true,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }));
  }

  it("collapses to labeled icon links and expands again", () => {
    render(
      <MemoryRouter initialEntries={["/mine"]}>
        <NavBar capabilities={null} />
      </MemoryRouter>,
    );
    const toggle = screen.getByRole("button", { name: "Collapse sidebar" });
    const mine = screen.getByRole("link", { name: "Mine" });
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(mine).not.toHaveAttribute("title");
    expect(screen.getByText("Japanese Tutor")).toBeInTheDocument();

    fireEvent.click(toggle);
    expect(toggle).toHaveAccessibleName("Expand sidebar");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(mine).toHaveAttribute("title", "Mine");
    expect(mine).toHaveAttribute("aria-current", "page");
    expect(screen.queryByText("Japanese Tutor")).not.toBeInTheDocument();

    fireEvent.click(toggle);
    expect(toggle).toHaveAccessibleName("Collapse sidebar");
    expect(mine).not.toHaveAttribute("title");
  });

  it("uses the logo to go Home", () => {
    render(
      <MemoryRouter initialEntries={["/mine"]}>
        <NavBar capabilities={null} />
      </MemoryRouter>,
    );
    const logo = screen.getByRole("link", { name: "Japanese Tutor home" });
    expect(logo).toHaveAttribute("href", "/");
    expect(logo.querySelector("img")).toHaveAttribute(
      "src",
      "/japanese-tutor.svg",
    );
    fireEvent.click(logo);
    expect(screen.getByRole("link", { name: "Home" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("always links to Settings and keeps it active on category pages", () => {
    render(
      <MemoryRouter initialEntries={["/settings/voice-profiles"]}>
        <NavBar capabilities={{ chat: false, tts: false }} />
      </MemoryRouter>,
    );
    const settings = screen.getByRole("link", { name: "Settings" });
    expect(settings).toHaveAttribute("href", "/settings");
    expect(settings).toHaveAttribute("aria-current", "page");
  });

  it("opens the mobile drawer and closes it on selection, backdrop, or Escape", () => {
    useMobileViewport();
    const { container } = render(
      <MemoryRouter>
        <NavBar capabilities={{ chat: false, tts: false }} />
      </MemoryRouter>,
    );
    const dialog = container.querySelector("dialog")!;
    dialog.showModal = () => {
      dialog.open = true;
    };
    dialog.close = () => {
      dialog.open = false;
    };
    const trigger = screen.getByRole("button", {
      name: "Open navigation menu",
    });
    expect(trigger).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("navigation")).not.toBeInTheDocument();
    const headerLogo = screen.getByRole("link", {
      name: "Japanese Tutor home",
    });
    expect(headerLogo).toHaveTextContent("Japanese Tutor");
    expect(headerLogo.querySelector("img")).toHaveAttribute(
      "src",
      "/japanese-tutor.svg",
    );

    fireEvent.click(trigger);
    expect(trigger).toHaveAttribute("aria-expanded", "true");
    const drawer = screen.getByRole("dialog", { name: "Navigation menu" });
    expect(
      within(drawer).queryByRole("link", { name: "Chat" }),
    ).not.toBeInTheDocument();
    expect(
      within(drawer).queryByRole("link", { name: "TTS" }),
    ).not.toBeInTheDocument();
    fireEvent.click(within(drawer).getByRole("link", { name: "Mine" }));
    expect(trigger).toHaveAttribute("aria-expanded", "false");

    fireEvent.click(trigger);
    expect(screen.getByRole("link", { name: "Mine" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    fireEvent.click(drawer);
    expect(trigger).toHaveAttribute("aria-expanded", "false");

    fireEvent.click(trigger);
    fireEvent(drawer, new Event("cancel", { cancelable: true }));
    expect(trigger).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("navigation")).not.toBeInTheDocument();
  });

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
