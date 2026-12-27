import { useEffect, useRef, useState } from "react";
import type { Turn } from "./state";

export function useSpeech(turn: Turn | undefined, ready: boolean) {
  const [enabled, setEnabled] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [error, setError] = useState("");
  const spoken = useRef<Turn | undefined>(undefined);
  const current = useRef<SpeechSynthesisUtterance | null>(null);
  const supported =
    typeof window.speechSynthesis !== "undefined" &&
    typeof SpeechSynthesisUtterance !== "undefined";
  function stop() {
    if (!current.current) return;
    current.current = null;
    window.speechSynthesis.cancel();
    setPlaying(false);
  }
  useEffect(() => {
    const hide = () => {
      if (document.hidden) stop();
    };
    document.addEventListener("visibilitychange", hide);
    return () => {
      document.removeEventListener("visibilitychange", hide);
      stop();
    };
  }, []);
  useEffect(() => {
    stop();
    if (
      !supported ||
      !enabled ||
      !ready ||
      !turn?.speech ||
      spoken.current === turn
    )
      return;
    spoken.current = turn;
    const audio = new SpeechSynthesisUtterance(turn.speech);
    const hindi =
      /[\u0900-\u097f]/.test(turn.speech) ||
      /^(hi|hindi|hinglish)(-|$)/i.test(turn.language ?? "");
    audio.lang = hindi ? "hi-IN" : "en-IN";
    const voices = window.speechSynthesis.getVoices();
    const voice =
      voices.find((v) => v.lang === audio.lang) ??
      voices.find((v) => v.lang.startsWith(audio.lang.slice(0, 2)));
    if (voice) audio.voice = voice;
    current.current = audio;
    audio.onend = () => {
      if (current.current === audio) {
        current.current = null;
        setPlaying(false);
      }
    };
    audio.onerror = () => {
      if (current.current === audio) {
        current.current = null;
        setPlaying(false);
        setError("Spoken replies aren’t available on this device.");
        setEnabled(false);
      }
    };
    setPlaying(true);
    window.speechSynthesis.speak(audio);
    return stop;
  }, [turn, ready, enabled, supported]);
  function toggle() {
    setError("");
    if (enabled) stop();
    else spoken.current = undefined;
    setEnabled(!enabled);
  }
  return { supported, enabled, playing, toggle, stop, error };
}
