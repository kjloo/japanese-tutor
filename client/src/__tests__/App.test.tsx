import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { httpClient } from "../api/client";

vi.mock("../components/Chat/Chat", () => ({
  default: () => <div>Chat page</div>,
}));
vi.mock("../components/TTS/TTS", () => ({
  default: () => <div>TTS page</div>,
}));
vi.mock("../components/MineMenu/MineMenu", () => ({
  default: () => <div>Mine page</div>,
}));

function mainNavigation() {
  return within(screen.getByRole("navigation", { name: "Main navigation" }));
}

describe("configured features", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    window.history.replaceState({}, "", "/");
  });

  it("keeps Mine and hides Chat and TTS in word-frequency mode", async () => {
    const response = vi.spyOn(httpClient, "get").mockResolvedValue({
      data: { chat: false, tts: false },
    });
    render(<App />);
    await waitFor(() =>
      expect(response).toHaveBeenCalledWith(
        "/api/system/capabilities",
        undefined,
      ),
    );
    expect(screen.getByRole("button", { name: "Mine" })).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Chat" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "TTS" }),
    ).not.toBeInTheDocument();
  });

  it.each([
    ["/chat", "Chat", "Chat page"],
    ["/tts", "TTS", "TTS page"],
  ])(
    "explains how to enable a disabled route at %s",
    async (path, label, page) => {
      vi.spyOn(httpClient, "get").mockResolvedValue({
        data: { chat: false, tts: false },
      });
      window.history.replaceState({}, "", path);
      render(<App />);
      expect(
        await screen.findByText(
          `${label} is not enabled because it has not been configured on the server.`,
        ),
      ).toBeInTheDocument();
      expect(
        screen.getByRole("link", { name: "Set up an LLM provider" }),
      ).toHaveAttribute(
        "href",
        "https://github.com/kjloo/japanese-tutor#choosing-an-llm-mode",
      );
      expect(screen.queryByText(page)).not.toBeInTheDocument();
      const nav = mainNavigation();
      expect(nav.getByRole("link", { name: "Home" })).toBeInTheDocument();
      expect(nav.getByRole("link", { name: "Mine" })).toBeInTheDocument();
      expect(nav.queryByRole("link", { name: "Chat" })).not.toBeInTheDocument();
      expect(nav.queryByRole("link", { name: "TTS" })).not.toBeInTheDocument();
    },
  );

  it("shows Chat and TTS for a configured provider", async () => {
    vi.spyOn(httpClient, "get").mockResolvedValue({
      data: { chat: true, tts: true },
    });
    render(<App />);
    expect(
      await screen.findByRole("button", { name: "Chat" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "TTS" })).toBeInTheDocument();
  });

  it.each([
    ["/chat", "Chat page"],
    ["/tts", "TTS page"],
  ])("renders the enabled route at %s", async (path, page) => {
    vi.spyOn(httpClient, "get").mockResolvedValue({
      data: { chat: true, tts: true },
    });
    window.history.replaceState({}, "", path);
    render(<App />);
    expect(await screen.findByText(page)).toBeInTheDocument();
  });

  it("only shows features whose own capability is true", async () => {
    vi.spyOn(httpClient, "get").mockResolvedValue({
      data: { chat: true },
    });
    render(<App />);
    expect(
      await screen.findByRole("button", { name: "Chat" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "TTS" }),
    ).not.toBeInTheDocument();
  });

  it("does not render a feature if its capability could not be fetched", async () => {
    vi.spyOn(httpClient, "get").mockRejectedValue(new Error("Unavailable"));
    window.history.replaceState({}, "", "/chat");
    render(<App />);
    expect(
      await screen.findByRole("link", { name: "Set up an LLM provider" }),
    ).toBeInTheDocument();
    expect(screen.queryByText("Chat page")).not.toBeInTheDocument();
    const nav = mainNavigation();
    expect(nav.getByRole("link", { name: "Home" })).toBeInTheDocument();
    expect(nav.getByRole("link", { name: "Mine" })).toBeInTheDocument();
    expect(nav.queryByRole("link", { name: "Chat" })).not.toBeInTheDocument();
    expect(nav.queryByRole("link", { name: "TTS" })).not.toBeInTheDocument();
  });

  it("shows Page not found for unknown routes", () => {
    vi.spyOn(httpClient, "get").mockResolvedValue({ data: {} });
    window.history.replaceState({}, "", "/unknown");
    render(<App />);
    expect(screen.getByText("Page not found")).toBeInTheDocument();
  });

  it.each([
    ["/", "Home", "Japanese Tutor"],
    ["/mine", "Mine", "Mine page"],
    ["/chat", "Chat", "Chat page"],
    ["/tts", "TTS", "TTS page"],
    ["/unknown", null, "Page not found"],
  ])(
    "shows navigation and the current section at %s",
    async (path, active, page) => {
      vi.spyOn(httpClient, "get").mockResolvedValue({
        data: { chat: true, tts: true },
      });
      window.history.replaceState({}, "", path);
      render(<App />);

      const content = within(screen.getByRole("main"));
      expect(await content.findByText(page)).toBeInTheDocument();
      const nav = mainNavigation();
      for (const name of ["Home", "Mine", "Chat", "TTS", "Settings"]) {
        const link = await nav.findByRole("link", { name });
        if (name === active) {
          expect(link).toHaveAttribute("aria-current", "page");
        } else {
          expect(link).not.toHaveAttribute("aria-current");
        }
      }
    },
  );

  it.each([
    ["/settings", "My Profile"],
    ["/settings/voice-profiles", "Voice Profiles"],
  ])(
    "routes %s to Settings with optional features disabled",
    async (path, heading) => {
      vi.spyOn(httpClient, "get").mockResolvedValue({
        data: { chat: false, tts: false, has_avatar: false },
      });
      window.history.replaceState({}, "", path);
      render(<App />);

      expect(
        await screen.findByRole("heading", { name: heading }),
      ).toBeInTheDocument();
      expect(
        mainNavigation().getByRole("link", { name: "Settings" }),
      ).toHaveAttribute("aria-current", "page");
    },
  );

  it("switches from a feature to another feature and back to Home", async () => {
    vi.spyOn(httpClient, "get").mockResolvedValue({
      data: { chat: true, tts: true },
    });
    window.history.replaceState({}, "", "/mine");
    render(<App />);

    expect(await screen.findByText("Mine page")).toBeInTheDocument();
    const nav = mainNavigation();
    fireEvent.click(await nav.findByRole("link", { name: "Chat" }));
    expect(await screen.findByText("Chat page")).toBeInTheDocument();
    fireEvent.click(nav.getByRole("link", { name: "TTS" }));
    expect(await screen.findByText("TTS page")).toBeInTheDocument();
    fireEvent.click(nav.getByRole("link", { name: "Home" }));
    expect(
      await screen.findByRole("heading", { name: "Japanese Tutor", level: 1 }),
    ).toBeInTheDocument();
    expect(nav.getByRole("link", { name: "Home" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });
});
