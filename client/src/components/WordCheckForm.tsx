import {
  useState,
  useEffect,
  FunctionComponent,
  useCallback,
  useRef,
} from "react";
import { io, Socket } from "socket.io-client";
import { AnkiSource } from "../types/AnkiTypes";
import AnkiExporter from "./AnkiExporter/AnkiExporter";

interface WordDefinition {
  definition: string;
  kanji: string;
  hiragana: string;
  romaji: string;
}

interface WordData {
  word: string;
  frequency: number;
  definition: WordDefinition | false;
}

const WordCheckForm: FunctionComponent<{ onReady?: (sid: string) => void }> = ({
  onReady,
}) => {
  const [wordData, setWordData] = useState<WordData | null>(null);
  const socketRef = useRef<Socket | null>(null);

  useEffect(() => {
    const socket = io();
    socketRef.current = socket;

    socket.on("word_check", (data: WordData) => {
      setWordData(data);
    });

    const notifyReady = () => {
      if (socket.id) {
        onReady?.(socket.id);
      }
    };
    if (onReady) {
      if (socket.connected) {
        notifyReady();
      } else {
        socket.once("connect", notifyReady);
      }
    }

    return () => {
      socket.off("word_check");
      if (onReady) {
        socket.off("connect", notifyReady);
      }
      socket.disconnect();
    };
  }, [onReady]);

  const handleResponse = useCallback(
    (answer: boolean) => {
      if (wordData && socketRef.current) {
        socketRef.current.emit("word_response", {
          word: wordData.word,
          answer,
        });
        setWordData(null);
      }
    },
    [wordData],
  );

  useEffect(() => {
    const handleKeyPress = (event: KeyboardEvent) => {
      if (event.target instanceof Element && event.target.closest("dialog"))
        return;
      if (event.key === "y") {
        handleResponse(true);
      } else if (event.key === "n") {
        handleResponse(false);
      }
    };

    window.addEventListener("keydown", handleKeyPress);
    return () => window.removeEventListener("keydown", handleKeyPress);
  }, [handleResponse]);

  const definition = wordData?.definition || undefined;

  return (
    <div>
      {wordData ? (
        <div className="card">
          <h2 className="title">Word Check</h2>
          <p>
            <strong>Frequency:</strong> {wordData.frequency}
          </p>
          <p>
            <strong>Word:</strong> {wordData.word}
          </p>
          <p>
            <strong>Definition:</strong> {definition?.definition}
          </p>
          <p>
            <strong>Kanji:</strong> {definition?.kanji}
          </p>
          <p>
            <strong>Hiragana:</strong> {definition?.hiragana}
          </p>
          <p>
            <strong>Romaji:</strong> {definition?.romaji}
          </p>
          <button onClick={() => handleResponse(true)}>Yes</button>
          <button onClick={() => handleResponse(false)}>No</button>
          <AnkiExporter
            key={wordData.word}
            trigger
            source={AnkiSource.MINING}
            initialWord={wordData.word}
            initialValues={{
              ...definition,
              kanji: definition?.kanji || wordData.word,
            }}
          />
        </div>
      ) : (
        <p>Waiting for a word...</p>
      )}
    </div>
  );
};

export default WordCheckForm;
