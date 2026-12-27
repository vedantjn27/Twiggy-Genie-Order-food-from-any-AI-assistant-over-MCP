import { z } from "zod";
import { accountRequest, AccountError } from "../api/session";
import type { components } from "../api/schema";

export const maxSeconds = 60;
export const maxBytes = 10 * 1024 * 1024;
const formats = [
  "audio/webm;codecs=opus",
  "audio/webm",
  "audio/ogg;codecs=opus",
  "audio/ogg",
  "audio/mp4",
  "audio/wav",
];
const transcript: z.ZodType<components["schemas"]["Transcription"]> = z.object({
  text: z.string().trim().min(1).max(2000),
  language: z.string().min(1).max(40),
  provider: z.enum(["groq", "gemini"]),
});
export function format() {
  if (
    typeof MediaRecorder === "undefined" ||
    !navigator.mediaDevices?.getUserMedia
  )
    return;
  return formats.find((type) => MediaRecorder.isTypeSupported(type));
}
export async function transcribe(audio: Blob, signal: AbortSignal) {
  if (!audio.size) throw new Error("Empty recording");
  if (audio.size > maxBytes)
    throw new AccountError(413, "Recording too large", "AUDIO_TOO_LARGE");
  const file = new FormData();
  file.append(
    "file",
    audio,
    "recording." + audio.type.split(";")[0]?.split("/")[1],
  );
  return transcript.parse(
    await accountRequest("voice/transcribe", "POST", file, signal),
  );
}
export function voiceError(error: unknown) {
  if (error instanceof DOMException) {
    if (error.name === "NotAllowedError")
      return "Allow microphone access in your browser settings, or type your message.";
    if (error.name === "NotFoundError")
      return "Connect a microphone or type your message.";
    if (error.name === "NotReadableError")
      return "Your microphone may be in use. Close other apps and try again.";
  }
  if (error instanceof AccountError) {
    if (error.code === "AUDIO_TOO_LARGE" || error.code === "AUDIO_DURATION")
      return "Try a shorter recording, up to 60 seconds and 10 MB.";
    if (error.code === "RATE_LIMITED") return error.message;
    if (error.code === "AUDIO_FORMAT")
      return "We couldn’t read this recording. Try again or type your message.";
  }
  return "We couldn’t turn that recording into text. Try again or type your message.";
}

export async function capture(
  signal: AbortSignal,
  onStart: () => void,
  finish: AbortSignal,
) {
  const mimeType = format();
  if (!mimeType) throw new Error("Unsupported microphone");
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  let stopped = false;
  const stopTracks = () => {
    if (stopped) return;
    stopped = true;
    stream.getTracks().forEach((track) => track.stop());
  };
  try {
    signal.throwIfAborted();
    const recorder = new MediaRecorder(stream, { mimeType });
    const chunks: Blob[] = [];
    let bytes = 0;
    return await new Promise<Blob>((resolve, reject) => {
      const stop = () => {
        if (recorder.state !== "inactive") recorder.stop();
        stopTracks();
      };
      const abort = () => {
        cleanup();
        stop();
        reject(signal.reason);
      };
      const deadline = setTimeout(stop, maxSeconds * 1000 - 250);
      const cleanup = () => {
        clearTimeout(deadline);
        signal.removeEventListener("abort", abort);
        finish.removeEventListener("abort", stop);
      };
      recorder.ondataavailable = (event) => {
        if (signal.aborted || !event.data.size) return;
        bytes += event.data.size;
        if (bytes > maxBytes) {
          reject(
            new AccountError(413, "Recording too large", "AUDIO_TOO_LARGE"),
          );
          stop();
        } else chunks.push(event.data);
      };
      recorder.onstop = () => {
        cleanup();
        stopTracks();
        if (!signal.aborted)
          resolve(new Blob(chunks, { type: recorder.mimeType || mimeType }));
      };
      recorder.onerror = () => {
        cleanup();
        stopTracks();
        reject(new Error("Recording interrupted"));
      };
      signal.addEventListener("abort", abort, { once: true });
      finish.addEventListener("abort", stop, { once: true });
      try {
        recorder.start(250);
        onStart();
      } catch (error) {
        cleanup();
        reject(error);
      }
    });
  } finally {
    stopTracks();
  }
}
