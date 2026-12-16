import { describe, expect, it } from "vitest";
import * as api from "../index";

describe("api barrel exports", () => {
  it("re-exports shared client utilities and domain functions", () => {
    expect(typeof api.ApiError).toBe("function");
    expect(typeof api.createDomainClient).toBe("function");
    expect(typeof api.fetchAnkiDecks).toBe("function");
    expect(typeof api.startFrequencyProcess).toBe("function");
    expect(typeof api.fetchInputs).toBe("function");
    expect(typeof api.generateLlmResponse).toBe("function");
    expect(typeof api.fetchLanguages).toBe("function");
    expect(typeof api.fetchProfiles).toBe("function");
    expect(typeof api.generateSpeech).toBe("function");
    expect(typeof api.fetchCapabilities).toBe("function");
    expect(typeof api.getVideoStreamUrl).toBe("function");
    expect(typeof api.fetchVideoSubtitles).toBe("function");
    expect(typeof api.syncIgnoreList).toBe("function");
    expect(typeof api.exportIgnoreList).toBe("function");
  });
});
