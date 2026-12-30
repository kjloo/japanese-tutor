import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { fetchVideoSubtitles, getVideoStreamUrl } from "../../../api/video";
import { AnkiSource } from "../../../types/AnkiTypes";
import { defaultProcessVideoSettings } from "../../../types/ProcessVideoSettings";
import AnkiExporter from "../../AnkiExporter/AnkiExporter";
import VideoPlayer from "../VideoPlayer";

vi.mock("../../../api/video");
vi.mock("../../AnkiExporter/AnkiExporter", () => ({
  default: vi.fn(({ onOpen }: { onOpen?: () => void }) => (
    <button onClick={onOpen}>Export to Anki</button>
  )),
}));

afterEach(() => vi.restoreAllMocks());

it("only exports the active subtitle and pauses playback when opening", async () => {
  vi.mocked(fetchVideoSubtitles).mockResolvedValue({
    content: {},
    subtitles: ["WEBVTT", "00:00:01.000 --> 00:00:03.000", "雨が降る。"],
  });
  vi.mocked(getVideoStreamUrl).mockReturnValue("/video");
  const pause = vi
    .spyOn(HTMLMediaElement.prototype, "pause")
    .mockImplementation(() => {});
  const { container } = render(
    <VideoPlayer
      source="video.mp4"
      settings={{
        ...defaultProcessVideoSettings(),
        anki_config_id: "video-preset",
      }}
    />,
  );
  expect(
    screen.queryByRole("button", { name: "Export to Anki" }),
  ).not.toBeInTheDocument();
  const video = container.querySelector("video")!;
  await act(async () => {});
  Object.defineProperty(video, "duration", { value: 10 });
  video.currentTime = 2;
  fireEvent.timeUpdate(video);
  fireEvent.click(
    await screen.findByRole("button", { name: "Export to Anki" }),
  );
  expect(pause).toHaveBeenCalledOnce();
  expect(vi.mocked(AnkiExporter).mock.lastCall?.[0]).toMatchObject({
    trigger: true,
    source: AnkiSource.MINING,
    initialConfigId: "video-preset",
    sentence: "雨が降る。",
  });
  video.currentTime = 4;
  fireEvent.timeUpdate(video);
  expect(
    screen.queryByRole("button", { name: "Export to Anki" }),
  ).not.toBeInTheDocument();
});
