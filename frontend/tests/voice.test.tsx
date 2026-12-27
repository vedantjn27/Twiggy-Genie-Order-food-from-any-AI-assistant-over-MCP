import { afterEach, beforeEach, expect, it, vi } from "vitest";
import {
  render,
  cleanup,
  screen,
  renderHook,
  act,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { VoiceDialog } from "../src/chat/voice-dialog";
import { capture } from "../src/chat/voice";
import { useSpeech } from "../src/chat/speech";
import { accountRequest } from "../src/api/session";
vi.mock("../src/api/session", async (original) => ({
  ...(await original<typeof import("../src/api/session")>()),
  accountRequest: vi.fn(),
}));
const release = vi.fn();
const microphone = vi.fn(async () => ({
  getTracks: () => [{ stop: release }],
}));
class Recorder {
  static isTypeSupported(type: string) {
    return type === "audio/mp4";
  }
  state = "inactive";
  mimeType = "audio/mp4";
  onstop?: () => void;
  ondataavailable?: (data: { data: Blob }) => void;
  start() {
    this.state = "recording";
  }
  stop() {
    this.state = "inactive";
    this.ondataavailable?.({
      data: new Blob(["test"], { type: this.mimeType }),
    });
    this.onstop?.();
  }
}
beforeEach(() => {
  vi.stubGlobal("MediaRecorder", Recorder);
  Object.defineProperty(navigator, "mediaDevices", {
    value: { getUserMedia: microphone },
    configurable: true,
  });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, "mediaDevices");
  vi.useRealTimers();
  vi.clearAllMocks();
});
it("waits for an edited transcript and a separate send action", async () => {
  const send = vi.fn();
  vi.mocked(accountRequest).mockResolvedValueOnce({
    text: "do paneer",
    language: "hi",
    provider: "gemini",
  });
  render(
    <VoiceDialog
      onSend={send}
      onClose={vi.fn()}
      reviewing={false}
      disabled={false}
      compose={(text) => text.trim()}
    />,
  );
  expect(microphone).not.toHaveBeenCalled();
  await userEvent.click(
    screen.getByRole("button", { name: "Start recording" }),
  );
  await userEvent.click(
    await screen.findByRole("button", { name: "Stop and transcribe" }),
  );
  const input = await screen.findByRole("textbox", { name: "Edit transcript" });
  expect(release).toHaveBeenCalledTimes(1);
  expect(send).not.toHaveBeenCalled();
  await userEvent.type(input, " under ₹300");
  await userEvent.click(
    screen.getByRole("button", { name: "Send transcript" }),
  );
  expect(send).toHaveBeenCalledWith("do paneer under ₹300", "hi");
});
it("releases the microphone when permission arrives after cancellation", async () => {
  const controller = new AbortController();
  const start = vi.fn();
  const task = capture(controller.signal, start, new AbortController().signal);
  controller.abort();
  await expect(task).rejects.toThrow();
  expect(release).toHaveBeenCalledTimes(1);
  expect(start).not.toHaveBeenCalled();
});
it("discards a cancelled recording and never uploads it", async () => {
  const view = render(
    <VoiceDialog
      onSend={vi.fn()}
      onClose={vi.fn()}
      reviewing={false}
      disabled={false}
      compose={(text) => text}
    />,
  );
  await userEvent.click(
    screen.getByRole("button", { name: "Start recording" }),
  );
  await screen.findByRole("button", { name: "Stop and transcribe" });
  view.unmount();
  expect(release).toHaveBeenCalledTimes(1);
  expect(accountRequest).not.toHaveBeenCalled();
});
it("automatically stops recording before the backend duration limit", async () => {
  vi.useFakeTimers();
  const task = capture(
    new AbortController().signal,
    vi.fn(),
    new AbortController().signal,
  );
  await vi.advanceTimersByTimeAsync(60000);
  expect((await task).type).toBe("audio/mp4");
  expect(release).toHaveBeenCalledTimes(1);
});
it("only speaks after opt-in and stops playback when disabled", () => {
  const speak = vi.fn(),
    cancel = vi.fn();
  vi.stubGlobal("speechSynthesis", { speak, cancel, getVoices: () => [] });
  vi.stubGlobal(
    "SpeechSynthesisUtterance",
    class {
      constructor(public text: string) {}
    },
  );
  const turn = {
    role: "assistant" as const,
    steps: [],
    text: "Reply",
    speech: "Namaste",
    language: "hi",
  };
  const { result } = renderHook(() => useSpeech(turn, true));
  expect(speak).not.toHaveBeenCalled();
  act(() => result.current.toggle());
  expect(speak).toHaveBeenCalledWith(
    expect.objectContaining({ text: "Namaste", lang: "hi-IN" }),
  );
  act(() => result.current.toggle());
  expect(cancel).toHaveBeenCalledTimes(1);
});
