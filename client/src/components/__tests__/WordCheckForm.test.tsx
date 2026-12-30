import {
  render,
  screen,
  fireEvent,
  waitFor,
  act,
} from "@testing-library/react";
import { vi } from "vitest";
import { io } from "socket.io-client";
import { AnkiSource } from "../../types/AnkiTypes";
import AnkiExporter from "../AnkiExporter/AnkiExporter";

vi.mock("../AnkiExporter/AnkiExporter", () => ({
  default: vi.fn(() => <button>Export to Anki</button>),
}));

// Create mock functions at module scope (hoisted with vi.mock)
const mockOn = vi.fn();
const mockOnce = vi.fn();
const mockOff = vi.fn();
const mockEmit = vi.fn();

vi.mock("socket.io-client", () => {
  return {
    io: vi.fn(() => ({
      id: "word-check-sid",
      on: mockOn,
      once: mockOnce,
      off: mockOff,
      emit: mockEmit,
      disconnect: vi.fn(),
    })),
  };
});

import WordCheckForm from "../WordCheckForm";

// Helper to get the registered callback for a given event
function getCallbackForEvent(
  eventName: string,
): ((data: unknown) => void) | undefined {
  const calls = mockOn.mock.calls as [string, (data: unknown) => void][];
  const call = calls.find((c) => c[0] === eventName);
  return call?.[1];
}

describe("WordCheckForm", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  test("shows waiting message initially", () => {
    render(<WordCheckForm />);
    expect(io).toHaveBeenCalledWith();
    expect(screen.getByText(/waiting for a word/i)).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Export to Anki" }),
    ).not.toBeInTheDocument();
  });

  test("signals readiness only after subscribing and connecting", () => {
    const onReady = vi.fn();
    render(<WordCheckForm onReady={onReady} />);

    expect(getCallbackForEvent("word_check")).toBeDefined();
    expect(mockOnce).toHaveBeenCalledWith("connect", expect.any(Function));
    expect(mockOn.mock.invocationCallOrder[0]).toBeLessThan(
      mockOnce.mock.invocationCallOrder[0],
    );
    expect(onReady).not.toHaveBeenCalled();

    mockOnce.mock.calls[0][1]();
    expect(onReady).toHaveBeenCalledOnce();
    expect(onReady).toHaveBeenCalledWith("word-check-sid");
  });

  test("renders word data when socket emits", async () => {
    const mockData = {
      word: "test",
      frequency: 42,
      definition: {
        definition: "a trial",
        kanji: "試",
        hiragana: "し",
        romaji: "shi",
      },
    };

    render(<WordCheckForm />);
    const callback = getCallbackForEvent("word_check");
    expect(callback).toBeDefined();

    // Simulate receiving data via socket
    await act(async () => {
      callback?.(mockData);
    });

    await waitFor(() => {
      expect(screen.getByText("test")).toBeInTheDocument();
      expect(screen.getByText("42")).toBeInTheDocument();
    });
    expect(
      screen.getByRole("button", { name: "Export to Anki" }),
    ).toBeVisible();
    expect(vi.mocked(AnkiExporter).mock.lastCall?.[0]).toMatchObject({
      trigger: true,
      source: AnkiSource.MINING,
      initialWord: "test",
      initialValues: { kanji: "試", definition: "a trial" },
    });
    expect(vi.mocked(AnkiExporter).mock.lastCall?.[0]).not.toHaveProperty(
      "sentence",
    );
  });

  test("exports a word when the processing result has no dictionary definition", async () => {
    render(<WordCheckForm />);
    await act(async () => {
      getCallbackForEvent("word_check")?.({
        word: "走る",
        frequency: 1,
        definition: false,
      });
    });
    expect(vi.mocked(AnkiExporter).mock.lastCall?.[0]).toMatchObject({
      initialWord: "走る",
      initialValues: { kanji: "走る" },
    });
    expect(
      vi.mocked(AnkiExporter).mock.lastCall?.[0].initialValues,
    ).not.toHaveProperty("definition");
  });

  test("clicking Yes/No emits response", async () => {
    const mockData = {
      word: "sample",
      frequency: 10,
      definition: {
        definition: "example",
        kanji: "例",
        hiragana: "れい",
        romaji: "rei",
      },
    };

    render(<WordCheckForm />);
    const callback = getCallbackForEvent("word_check");
    expect(callback).toBeDefined();
    await act(async () => {
      callback?.(mockData);
    });

    await waitFor(() => screen.getByText(/word:/i));
    const yesBtn = screen.getByText("Yes");
    fireEvent.click(yesBtn);
    expect(mockEmit).toHaveBeenCalledWith("word_response", {
      word: "sample",
      answer: true,
    });
  });
});
