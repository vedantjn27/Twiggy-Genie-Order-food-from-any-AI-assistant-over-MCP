// @vitest-environment node
import { readFile, readdir } from "node:fs/promises";
import { describe, expect, it } from "vitest";
import { demuxVideo } from "../src/landing/demux";
import { clipProgress, frameIndex } from "../src/landing/progress";
import { destination } from "../src/account/destination";

describe("landing media", () => {
  it("extracts usable H.264 samples and configuration from every local reel", async () => {
    const directory = new URL("../public/assets/videos/", import.meta.url);
    const files = (await readdir(directory)).filter((file) =>
      file.endsWith(".mp4"),
    );
    expect(files).toHaveLength(11);
    for (const file of files) {
      const data = await readFile(new URL(file, directory));
      const { samples, config, width, height } = demuxVideo(
        Uint8Array.from(data).buffer,
      );
      expect(config.codec, file).toMatch(/^avc1/);
      expect(
        (config.description as Uint8Array).byteLength,
        file,
      ).toBeGreaterThan(6);
      expect((config.description as Uint8Array)[0], file).toBe(1);
      expect(width, file).toBeGreaterThan(0);
      expect(height, file).toBeGreaterThan(0);
      expect(samples.length, file).toBeGreaterThan(90);
      expect(
        samples.some((s) => s.is_sync),
        file,
      ).toBe(true);
      expect(
        samples.every(
          (s) => s.data?.byteLength && s.timescale > 0 && s.duration > 0,
        ),
        file,
      ).toBe(true);
      const times = samples.map((s) => Math.round((s.cts * 1e6) / s.timescale));
      expect(new Set(times).size, file).toBe(samples.length);
    }
  });
  it("keeps forward and reverse scrubbing within each clip and the last valid frame", () => {
    expect(
      [0, 0.3, 0.48, 0.66, 1].map((p) =>
        frameIndex(clipProgress(p, 0.3, 0.66), 101),
      ),
    ).toEqual([0, 0, 50, 100, 100]);
    expect(
      [1, 0.66, 0.48, 0.3, 0].map((p) =>
        frameIndex(clipProgress(p, 0.3, 0.66), 101),
      ),
    ).toEqual([100, 100, 50, 0, 0]);
    expect(frameIndex(NaN, 101)).toBe(0);
    expect(frameIndex(0.5, 0)).toBe(0);
  });
  it("preserves the Genie destination through sign-in without allowing external redirects", () => {
    expect(destination("/genie")).toBe("/genie");
    expect(destination("//genie.example")).toBe("/");
    expect(destination("/genie/../../evil")).toBe("/");
  });
});
