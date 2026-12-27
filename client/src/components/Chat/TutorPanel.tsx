import { useId } from "react";
import type { TutorLessonResponse } from "../../api/llm";
import styles from "./TutorPanel.module.css";

export type TutorLessonState =
  | { status: "loading" }
  | { status: "ready"; lesson: TutorLessonResponse }
  | { status: "error"; message: string };

interface TutorPanelProps {
  open: boolean;
  quote?: string;
  state?: TutorLessonState;
  onRetry: () => void;
}

function Reading({ text, reading }: { text: string; reading: string }) {
  const trimFormatting = (value: string) => value.replace(/[\s\p{P}]/gu, "");
  const normalized = trimFormatting(reading);
  if (!normalized || normalized === trimFormatting(text)) return null;

  return (
    <span className={styles.reading} lang="ja">
      {reading.trim()}
    </span>
  );
}

function Lesson({
  context,
  sentences,
  grammar,
  expressions,
}: TutorLessonResponse) {
  const sectionId = useId();
  return (
    <>
      {context && (
        <section
          className={styles.section}
          aria-labelledby={`${sectionId}-context`}
        >
          <h3 id={`${sectionId}-context`}>Context</h3>
          <p className={styles.context}>{context}</p>
        </section>
      )}
      {sentences.length > 0 && (
        <section
          className={styles.section}
          aria-labelledby={`${sectionId}-sentences`}
        >
          <h3 id={`${sectionId}-sentences`}>Sentence Breakdown</h3>
          <ol>
            {sentences.map(
              ({ sentence, reading, translation, explanation }, index) => (
                <li key={index} className={styles.card}>
                  <strong lang="ja">{sentence}</strong>
                  <Reading text={sentence} reading={reading} />
                  <p className={styles.meaning}>{translation}</p>
                  <p>{explanation}</p>
                </li>
              ),
            )}
          </ol>
        </section>
      )}
      {grammar.length > 0 && (
        <section
          className={styles.section}
          aria-labelledby={`${sectionId}-grammar`}
        >
          <h3 id={`${sectionId}-grammar`}>Grammar</h3>
          <ul>
            {grammar.map(({ point, meaning, usage }, index) => (
              <li key={index} className={styles.card}>
                <strong lang="ja">{point}</strong>
                <p className={styles.meaning}>{meaning}</p>
                <p>{usage}</p>
              </li>
            ))}
          </ul>
        </section>
      )}
      {expressions.length > 0 && (
        <section
          className={styles.section}
          aria-labelledby={`${sectionId}-expressions`}
        >
          <h3 id={`${sectionId}-expressions`}>
            Words, Slang &amp; Expressions
          </h3>
          <ul>
            {expressions.map(
              ({ expression, reading, meaning, nuance }, index) => (
                <li key={index} className={styles.card}>
                  <strong lang="ja">{expression}</strong>
                  <Reading text={expression} reading={reading} />
                  <p className={styles.meaning}>{meaning}</p>
                  <p>{nuance}</p>
                </li>
              ),
            )}
          </ul>
        </section>
      )}
    </>
  );
}

export default function TutorPanel({
  open,
  quote,
  state,
  onRetry,
}: TutorPanelProps) {
  return (
    <aside
      id="tutor-lesson-panel"
      aria-labelledby="tutor-lesson-title"
      className={styles.panel}
      hidden={!open}
    >
      <header className={styles.heading}>
        <svg
          className={styles.badge}
          viewBox="0 0 36 36"
          aria-hidden="true"
          focusable="false"
        >
          <rect width="36" height="36" rx="11" fill="#d8f3e5" />
          <path
            d="M16 12V8m-2 0h4M11 13h10a5 5 0 0 1 5 5v4a5 5 0 0 1-5 5h-7l-5 3v-4a5 5 0 0 1-3-4v-4a5 5 0 0 1 5-5Z"
            fill="#fff"
            stroke="#23734c"
            strokeWidth="1.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M12 19h.1m7.8 0h.1m-6 3a2.8 2.8 0 0 0 4 0"
            fill="none"
            stroke="#23734c"
            strokeWidth="1.8"
            strokeLinecap="round"
          />
          <path d="m28 5 1 3 3 1-3 1-1 3-1-3-3-1 3-1Z" fill="#168259" />
          <circle cx="30" cy="25" r="1" fill="#57ae83" />
        </svg>
        <h2 id="tutor-lesson-title">Tutor</h2>
      </header>
      {quote ? (
        <>
          <p className={styles.quoteLabel}>
            Selected Conversation Partner reply
          </p>
          <blockquote lang="ja">{quote}</blockquote>
        </>
      ) : (
        <p className={styles.empty}>
          Choose a Conversation Partner reply and select{" "}
          <strong>Study with Tutor</strong> to break it down.
        </p>
      )}
      {state?.status === "loading" && (
        <p className={styles.empty} role="status">
          Preparing your lesson…
        </p>
      )}
      {state?.status === "error" && (
        <div className={styles.failure}>
          <p role="alert">Could not prepare the lesson. {state.message}</p>
          <button type="button" onClick={onRetry}>
            Retry
          </button>
        </div>
      )}
      {state?.status === "ready" && <Lesson {...state.lesson} />}
    </aside>
  );
}
