import { useEffect, useRef, useState } from "react";
import { Dialog } from "radix-ui";
import { Mic, Square, X } from "lucide-react";
import { Button } from "../components/ui/button";
import { capture, format, maxSeconds, transcribe, voiceError } from "./voice";

type Props = {
  onClose: () => void;
  onSend: (text: string, language: string) => void;
  reviewing: boolean;
  disabled: boolean;
  compose: (text: string) => string;
};
export function VoiceDialog({
  onClose,
  onSend,
  reviewing,
  disabled,
  compose,
}: Props) {
  const [stage, setStage] = useState<
    "intro" | "permission" | "recording" | "reading" | "editing"
  >("intro");
  const [seconds, setSeconds] = useState(0);
  const [text, setText] = useState("");
  const [language, setLanguage] = useState("");
  const [error, setError] = useState("");
  const active = useRef<AbortController | null>(null);
  const finish = useRef<AbortController | null>(null);
  const stopButton = useRef<HTMLButtonElement>(null);
  const editor = useRef<HTMLTextAreaElement>(null);
  const supported = !!format();
  useEffect(() => {
    const cancel = () => active.current?.abort();
    const hide = () => {
      if (document.hidden) cancel();
    };
    document.addEventListener("visibilitychange", hide);
    window.addEventListener("pagehide", cancel);
    return () => {
      document.removeEventListener("visibilitychange", hide);
      window.removeEventListener("pagehide", cancel);
      cancel();
      active.current = null;
    };
  }, []);
  useEffect(() => {
    if (stage === "editing") editor.current?.focus();
    if (stage !== "recording") return;
    stopButton.current?.focus();
    const start = performance.now();
    const timer = setInterval(
      () =>
        setSeconds(
          Math.min(maxSeconds, Math.floor((performance.now() - start) / 1000)),
        ),
      250,
    );
    return () => clearInterval(timer);
  }, [stage]);
  async function record() {
    if (active.current || disabled) return;
    const controller = (active.current = new AbortController());
    const end = (finish.current = new AbortController());
    setSeconds(0);
    setError("");
    setStage("permission");
    try {
      const audio = await capture(
        controller.signal,
        () => setStage("recording"),
        end.signal,
      );
      controller.signal.throwIfAborted();
      setStage("reading");
      const result = await transcribe(audio, controller.signal);
      controller.signal.throwIfAborted();
      setText(result.text);
      setLanguage(result.language);
      setStage("editing");
    } catch (error) {
      if (active.current !== controller) return;
      setError(
        controller.signal.aborted
          ? "Recording stopped. Start again when you’re ready."
          : voiceError(error),
      );
      setStage(text ? "editing" : "intro");
    } finally {
      if (active.current === controller) active.current = null;
    }
  }
  const message = compose(text);
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="overlay" />
        <Dialog.Content className="review voice-dialog">
          <Dialog.Title>
            {reviewing ? "Reply by voice" : "Talk to Genie"}
          </Dialog.Title>
          <Dialog.Description>
            Speak in English, Hindi or Hinglish. Your recording is sent for
            transcription. You can edit the words before sending them to Genie.
          </Dialog.Description>
          {error && (
            <div role="alert" className="food-warning">
              {error}
            </div>
          )}
          {stage === "intro" && (
            <>
              {supported ? (
                <>
                  <p className="hint">Record up to {maxSeconds} seconds.</p>
                  <Button disabled={disabled} onClick={record}>
                    <Mic size={18} />
                    Start recording
                  </Button>
                </>
              ) : (
                <p role="status">
                  Voice recording isn’t available here. Try a supported browser
                  or type your message.
                </p>
              )}
            </>
          )}
          {stage === "permission" && (
            <p role="status">Waiting for microphone access…</p>
          )}
          {stage === "recording" && (
            <div className="voice-recording">
              <span role="status">Listening…</span>
              <span aria-label="Recording time">
                0:{String(seconds).padStart(2, "0")} / 1:00
              </span>
              <Button ref={stopButton} onClick={() => finish.current?.abort()}>
                <Square size={16} />
                Stop and transcribe
              </Button>
            </div>
          )}
          {stage === "reading" && (
            <p role="status">Turning your recording into text…</p>
          )}
          {stage === "editing" && (
            <>
              <label className="field">
                Edit transcript
                <textarea
                  ref={editor}
                  rows={4}
                  value={text}
                  onChange={(event) => setText(event.target.value)}
                  maxLength={2000}
                />
              </label>
              {message !== text.trim() && <p className="hint">{message}</p>}
              {message.length > 2000 && (
                <p role="alert">Shorten your message to 2,000 characters.</p>
              )}
              {reviewing && (
                <p className="hint">
                  An affirmative reply can confirm the order you just reviewed.
                  Large orders need a separate amount confirmation.
                </p>
              )}
              <div className="actions">
                <Button variant="outline" disabled={disabled} onClick={record}>
                  Record again
                </Button>
                <Button
                  disabled={disabled || !text.trim() || message.length > 2000}
                  onClick={() => onSend(message, language)}
                >
                  Send transcript
                </Button>
              </div>
            </>
          )}
          <Button variant="plain" onClick={onClose}>
            {stage === "editing" ? "Discard transcript" : "Cancel"}
          </Button>
          <Dialog.Close aria-label="Close voice input" className="close">
            <X size={20} />
          </Dialog.Close>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
