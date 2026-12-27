import { demuxVideo } from "./demux";

// Decode off the main thread. Retain compressed frames, never a whole reel of
// full-resolution bitmaps. The owner terminates this worker outside its scene.
self.onmessage = async ({
  data,
}: MessageEvent<{ url: string; width: number }>) => {
  let decoder: VideoDecoder | undefined;
  try {
    const response = await fetch(data.url);
    if (!response.ok) throw new Error("Video unavailable");
    const {
      samples,
      config,
      width: sourceWidth,
      height: sourceHeight,
    } = demuxVideo(await response.arrayBuffer());
    if (!(await VideoDecoder.isConfigSupported(config)).supported)
      throw new Error("Unsupported decoder");
    const width = Math.min(data.width, sourceWidth);
    const height = Math.round((width * sourceHeight) / sourceWidth);
    const canvas = new OffscreenCanvas(width, height);
    const context = canvas.getContext("2d", { alpha: false });
    if (!context) throw new Error("Canvas unavailable");
    const timestamps = samples
      .map((s) => Math.round((s.cts * 1e6) / s.timescale))
      .sort((a, b) => a - b);
    const indices = new Map(timestamps.map((t, i) => [t, i]));
    self.postMessage({ count: samples.length, width, height });
    let queued = 0;
    let failed = false;
    let chain = Promise.resolve();
    decoder = new VideoDecoder({
      output: (frame) => {
        queued++;
        chain = chain.then(async () => {
          try {
            context.drawImage(frame, 0, 0, width, height);
            const index = indices.get(frame.timestamp);
            const blob = await canvas.convertToBlob({
              type: "image/jpeg",
              quality: 0.86,
            });
            self.postMessage({ index, blob });
          } catch {
            failed = true;
          } finally {
            frame.close();
            queued--;
          }
        });
      },
      error: () => {
        failed = true;
      },
    });
    decoder.configure(config);
    for (const sample of samples) {
      while (!failed && (queued > 4 || decoder.decodeQueueSize > 6))
        await new Promise((resolve) => setTimeout(resolve, 8));
      if (failed) throw new Error("Decode failed");
      decoder.decode(
        new EncodedVideoChunk({
          type: sample.is_sync ? "key" : "delta",
          timestamp: Math.round((sample.cts * 1e6) / sample.timescale),
          duration: Math.round((sample.duration * 1e6) / sample.timescale),
          data: sample.data!,
        }),
      );
    }
    await decoder.flush();
    await chain;
    if (failed) throw new Error("Frame conversion failed");
    self.postMessage({ done: true });
  } catch {
    self.postMessage({ failed: true });
  } finally {
    if (decoder && decoder.state !== "closed") decoder.close();
  }
};
