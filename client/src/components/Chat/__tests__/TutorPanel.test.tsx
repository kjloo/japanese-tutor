import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import TutorPanel from "../TutorPanel";
import styles from "../TutorPanel.module.css";

describe("TutorPanel", () => {
  it("guides the learner to select a reply when nothing is selected", () => {
    render(<TutorPanel open onRetry={vi.fn()} />);

    expect(screen.getByRole("complementary", { name: "Tutor" })).toBeVisible();
    const title = screen.getByRole("heading", { name: "Tutor" });
    const badge = title.parentElement?.querySelector("svg");
    expect(badge).toBeVisible();
    expect(badge).toHaveAttribute("aria-hidden", "true");
    expect(
      screen.getByText(/choose a conversation partner reply/i),
    ).toBeVisible();
  });

  it("keeps the quote visible while loading or retrying", () => {
    const onRetry = vi.fn();
    const { rerender } = render(
      <TutorPanel
        open
        quote="えっ！"
        state={{ status: "loading" }}
        onRetry={onRetry}
      />,
    );
    expect(screen.getByText("えっ！")).toBeVisible();
    expect(screen.getByRole("status")).toHaveTextContent(
      "Preparing your lesson",
    );

    rerender(
      <TutorPanel
        open
        quote="えっ！"
        state={{ status: "error", message: "Model unavailable" }}
        onRetry={onRetry}
      />,
    );
    expect(screen.getByText("えっ！")).toBeVisible();
    expect(screen.getByRole("alert")).toHaveTextContent("Model unavailable");
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(onRetry).toHaveBeenCalledOnce();
  });

  it("renders the reply quote above distinct lesson sections and boxed notes, without speech controls", () => {
    render(
      <TutorPanel
        open
        quote="えっ、行くよ！"
        state={{
          status: "ready",
          lesson: {
            context: "The speaker is surprised but plans to go.",
            sentences: [
              {
                sentence: "行くよ！",
                reading: "いくよ",
                translation: "I'm going!",
                explanation: "The particle adds emphasis.",
              },
            ],
            grammar: [
              {
                point: "よ",
                meaning: "Emphasis",
                usage: "At the end of a sentence.",
              },
            ],
            expressions: [
              {
                expression: "えっ",
                reading: "えっ",
                meaning: "Huh?",
                nuance: "A quick reaction to unexpected news.",
              },
            ],
          },
        }}
        onRetry={vi.fn()}
      />,
    );
    expect(screen.getByText("えっ、行くよ！")).toBeVisible();
    const panel = screen.getByRole("complementary", { name: "Tutor" });
    const quote = within(panel).getByText("えっ、行くよ！", {
      selector: "blockquote",
    });
    const sections = within(panel).getAllByRole("region");
    expect(sections).toHaveLength(4);
    expect(quote.nextElementSibling).toBe(sections[0]);
    for (const name of [
      "Context",
      "Sentence Breakdown",
      "Grammar",
      "Words, Slang & Expressions",
    ]) {
      expect(screen.getByRole("heading", { name })).toBeVisible();
    }
    const [context, sentences, grammar, expressions] = sections;
    expect(context).toHaveAccessibleName("Context");
    expect(context).toHaveTextContent(
      "The speaker is surprised but plans to go.",
    );
    expect(sentences).toHaveAccessibleName("Sentence Breakdown");
    expect(grammar).toHaveAccessibleName("Grammar");
    expect(expressions).toHaveAccessibleName("Words, Slang & Expressions");
    for (const section of [sentences, grammar, expressions]) {
      const card = within(section).getByRole("listitem");
      expect(card).toHaveClass(styles.card);
      expect(card).toBeVisible();
    }
    expect(screen.getByText("The particle adds emphasis.")).toBeVisible();
    expect(screen.getByText("At the end of a sentence.")).toBeVisible();
    expect(
      screen.getByText("A quick reaction to unexpected news."),
    ).toBeVisible();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(panel.querySelector("audio, a[download]")).not.toBeInTheDocument();
  });

  it("shows every supplied sentence in order without empty or unchanged readings", () => {
    render(
      <TutorPanel
        open
        quote="えっ、そうなの！？ 明日も行くよ。またね。"
        state={{
          status: "ready",
          lesson: {
            context: "Surprise, then a plan.",
            sentences: [
              {
                sentence: "えっ、そうなの！？",
                reading: " えっ, そうなの!? ",
                translation: "Oh, really?",
                explanation: "Reacting to news.",
              },
              {
                sentence: "明日も行くよ。",
                reading: "あしたもいくよ。",
                translation: "I'll go tomorrow too.",
                explanation: "Adding another day.",
              },
              {
                sentence: "またね。",
                reading: " ",
                translation: "See you.",
                explanation: "A casual farewell.",
              },
            ],
            grammar: [],
            expressions: [
              {
                expression: "えっ！",
                reading: "えっ!",
                meaning: "Oh!",
                nuance: "Light surprise.",
              },
              {
                expression: "明日",
                reading: "あした",
                meaning: "Tomorrow",
                nuance: "The next day.",
              },
            ],
          },
        }}
        onRetry={vi.fn()}
      />,
    );

    const [sentences, expressions] = screen.getAllByRole("list");
    const [surprise, plans, farewell] =
      within(sentences).getAllByRole("listitem");
    expect(surprise).toHaveTextContent("えっ、そうなの！？Oh, really?");
    expect(plans).toHaveTextContent("明日も行くよ。あしたもいくよ。");
    expect(farewell.querySelector("span[lang=ja]")).not.toBeInTheDocument();
    expect(within(expressions).getAllByRole("listitem")[0]).toHaveTextContent(
      "えっ！Oh!",
    );
    expect(within(expressions).getByText("あした")).toBeVisible();
  });
});
