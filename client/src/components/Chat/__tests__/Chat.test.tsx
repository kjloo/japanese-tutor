import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  ChatRole,
  JLPTLevel,
  sendTutorChat,
  TutorMode,
  TutorRegister,
} from "../../../api/llm";
import Chat from "../Chat";

vi.mock("../../../api/llm", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../../api/llm")>()),
  sendTutorChat: vi.fn(),
}));

const send = vi.mocked(sendTutorChat);

function submit(content: string) {
  fireEvent.change(screen.getByRole("textbox", { name: "Message" }), {
    target: { value: content },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
}

describe("Chat", () => {
  beforeEach(() => {
    send.mockReset();
  });

  it("shows defaults, keeps the target out of everyday mode, and skips blank messages", () => {
    render(<Chat />);
    expect(screen.getByLabelText("JLPT Level")).toHaveValue(JLPTLevel.N5);
    expect(screen.getByLabelText("Register")).toHaveValue(TutorRegister.CASUAL);
    expect(screen.getByLabelText("Mode")).toHaveValue(TutorMode.EVERYDAY);
    expect(
      screen.queryByLabelText("Target (optional)"),
    ).not.toBeInTheDocument();

    submit(" ");
    expect(send).not.toHaveBeenCalled();
  });

  it("sends the selected settings, optional target, and complete thread", async () => {
    send
      .mockResolvedValueOnce("駅で忘れ物をしたの？")
      .mockResolvedValueOnce("そうなんだ。");
    render(<Chat />);
    fireEvent.change(screen.getByLabelText("JLPT Level"), {
      target: { value: JLPTLevel.N4 },
    });
    fireEvent.change(screen.getByLabelText("Register"), {
      target: { value: TutorRegister.PROFESSIONAL },
    });
    fireEvent.change(screen.getByLabelText("Mode"), {
      target: { value: TutorMode.VOCABULARY },
    });
    fireEvent.change(screen.getByLabelText("Target (optional)"), {
      target: { value: " 忘れ物 " },
    });
    submit("駅で練習したいです");
    await screen.findByText("駅で忘れ物をしたの？");

    submit("はい");
    await screen.findByText("そうなんだ。");
    expect(send).toHaveBeenLastCalledWith({
      messages: [
        { role: ChatRole.USER, content: "駅で練習したいです" },
        { role: ChatRole.ASSISTANT, content: "駅で忘れ物をしたの？" },
        { role: ChatRole.USER, content: "はい" },
      ],
      jlpt_level: JLPTLevel.N4,
      register: TutorRegister.PROFESSIONAL,
      mode: TutorMode.VOCABULARY,
      target_item: "忘れ物",
    });
  });

  it("keeps errors out of model history and clears the thread on New Session", async () => {
    send
      .mockRejectedValueOnce(new Error("Unavailable"))
      .mockResolvedValue("こんにちは");
    render(<Chat />);
    fireEvent.change(screen.getByLabelText("Mode"), {
      target: { value: TutorMode.GRAMMAR },
    });
    expect(screen.getByLabelText("Target (optional)")).toHaveValue("");
    submit("はじめまして");
    await screen.findByRole("alert");

    submit("元気ですか");
    await screen.findByText("こんにちは");
    expect(send.mock.calls[1][0].messages).toEqual([
      { role: ChatRole.USER, content: "はじめまして" },
      { role: ChatRole.USER, content: "元気ですか" },
    ]);
    expect(send.mock.calls[1][0]).not.toHaveProperty("target_item");

    fireEvent.click(screen.getByRole("button", { name: "New Session" }));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.queryByText("元気ですか")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Mode")).toHaveValue(TutorMode.GRAMMAR);
    submit("新しい話");
    await screen.findByText("こんにちは");
    expect(send.mock.calls[2][0].messages).toEqual([
      { role: ChatRole.USER, content: "新しい話" },
    ]);
  });
});
