"use client";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { Mic, Square, Volume2 } from "lucide-react";

type Result = {
  length: number;
  [index: number]: { 0: { transcript: string } };
};
type Recognition = {
  lang: string;
  interimResults: boolean;
  onstart: (() => void) | null;
  onspeechend: (() => void) | null;
  onend: (() => void) | null;
  onresult: ((event: { results: Result }) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
};
type SpeechWindow = Window & {
  SpeechRecognition?: new () => Recognition;
  webkitSpeechRecognition?: new () => Recognition;
};

function recognitionType() {
  const browser = window as SpeechWindow;
  return browser.SpeechRecognition || browser.webkitSpeechRecognition;
}

const subscribe = () => () => {};
const unavailable = () => false;
const canRecognize = () => Boolean(window.isSecureContext && recognitionType());
const canSpeak = () =>
  Boolean(window.speechSynthesis) &&
  typeof SpeechSynthesisUtterance === "function";

function speakable(text: string) {
  if (
    /[{}]|^\s*\[|\b(?:confirmation[_ -](?:id|token|secret)|idempotency[_ -]key|authorization|bearer|gsk_\w+|eyJ[\w-]+\.[\w-]+\.[\w-]+)\b/i.test(
      text,
    )
  )
    return "";
  return text
    .replace(
      /https?:\/\/\S+|\b[A-Z]\d{3,}\b|\b[A-Z]{2,}-[A-Z0-9-]+\b|\b\w{8}(?:-\w{4}){3}-\w{12}\b|\b[\w-]{32,}\b/gi,
      "",
    )
    .replace(/\(\s*\)|\s+/g, " ")
    .trim();
}

export function VoiceControls({
  disabled,
  finalReply,
  onTranscript,
}: {
  disabled: boolean;
  finalReply?: string | null;
  onTranscript: (text: string) => void;
}) {
  const input = useSyncExternalStore(subscribe, canRecognize, unavailable);
  const output = useSyncExternalStore(subscribe, canSpeak, unavailable);
  const [lang, choose] = useState("en-IN");
  const [state, setState] = useState<
    "idle" | "starting" | "listening" | "processing" | "stopped" | "error"
  >("idle");
  const [notice, inform] = useState("");
  const [speaking, setSpeaking] = useState(false);
  const capture = useRef<Recognition | null>(null);
  const playback = useRef<SpeechSynthesisUtterance | null>(null);
  const finalText = finalReply ? speakable(finalReply) : "";
  const active =
    state === "starting" || state === "listening" || state === "processing";

  useEffect(() => {
    const stop = () => {
      const current = capture.current;
      capture.current = null;
      current?.abort();
      if (playback.current) {
        playback.current = null;
        window.speechSynthesis.cancel();
      }
    };
    window.addEventListener("pagehide", stop);
    return () => {
      window.removeEventListener("pagehide", stop);
      stop();
    };
  }, []);

  useEffect(() => {
    if (disabled) capture.current?.abort();
  }, [disabled]);

  function stopPlayback() {
    playback.current = null;
    window.speechSynthesis.cancel();
    setSpeaking(false);
  }

  function toggleListening() {
    const current = capture.current;
    if (current) {
      if (state === "starting" || state === "processing") {
        capture.current = null;
        current.abort();
        setState("stopped");
        inform("Microphone stopped.");
      } else if (state === "listening") {
        setState("processing");
        inform("Processing speech…");
        current.stop();
      }
      return;
    }
    const Recognizer = recognitionType();
    if (disabled || !Recognizer) return;
    if (playback.current) stopPlayback();
    let next: Recognition;
    try {
      next = new Recognizer();
    } catch {
      setState("error");
      inform("Microphone could not start. You can still type your message.");
      return;
    }
    capture.current = next;
    next.lang = lang;
    next.interimResults = false;
    let reviewed = false;
    next.onstart = () => {
      if (capture.current !== next) return;
      setState("listening");
      inform("Listening…");
    };
    next.onspeechend = () => {
      if (capture.current !== next) return;
      setState("processing");
      inform("Processing speech…");
    };
    next.onresult = ({ results }) => {
      if (capture.current !== next || reviewed || !results.length) return;
      const transcript = results[0][0].transcript.trim();
      if (transcript) {
        reviewed = true;
        onTranscript(transcript);
        inform("Microphone stopped. Review the transcript before sending.");
      }
    };
    next.onerror = ({ error }) => {
      if (capture.current !== next) return;
      capture.current = null;
      setState("error");
      inform(
        error === "not-allowed" || error === "service-not-allowed"
          ? "Microphone permission denied. You can still type your message."
          : "Speech recognition unavailable. Try again or type your message.",
      );
    };
    next.onend = () => {
      if (capture.current !== next) return;
      capture.current = null;
      setState("stopped");
      inform(
        reviewed
          ? "Microphone stopped. Review the transcript before sending."
          : "Microphone stopped. No speech captured.",
      );
    };
    setState("starting");
    inform("Starting microphone…");
    try {
      next.start();
    } catch {
      capture.current = null;
      setState("error");
      inform("Microphone could not start. You can still type your message.");
    }
  }

  function togglePlayback() {
    if (playback.current) {
      stopPlayback();
      return;
    }
    if (!finalText || active) return;
    const player = window.speechSynthesis;
    player.cancel();
    const utterance = new SpeechSynthesisUtterance(finalText);
    utterance.lang =
      /[\u0900-\u097f]|\b(?:kijiye|aapki|aapke|hai|nahi|batayiye)\b/i.test(
        finalText,
      )
        ? "hi-IN"
        : "en-IN";
    const voices = player.getVoices();
    utterance.voice =
      voices.find((voice) => voice.lang === utterance.lang) ??
      voices.find(
        (voice) => voice.lang.split("-")[0] === utterance.lang.split("-")[0],
      ) ??
      null;
    const done = () => {
      if (playback.current !== utterance) return;
      playback.current = null;
      setSpeaking(false);
    };
    utterance.onend = done;
    utterance.onerror = () => {
      if (playback.current !== utterance) return;
      done();
      inform("Voice playback unavailable. The reply is still on screen.");
    };
    playback.current = utterance;
    setSpeaking(true);
    player.speak(utterance);
  }

  return (
    <div className="voice-tools">
      {input && (
        <>
          <select
            aria-label="Voice input language"
            title="Voice input language"
            value={lang}
            disabled={active || disabled}
            onChange={(e) => choose(e.target.value)}
          >
            <option value="en-IN">English (India)</option>
            <option value="hi-IN">Hindi (India)</option>
          </select>
          <button
            type="button"
            className="icon"
            aria-label={active ? "Stop microphone" : "Start microphone"}
            title={active ? "Stop microphone" : "Start microphone"}
            disabled={!active && disabled}
            onClick={toggleListening}
          >
            {active ? <Square /> : <Mic />}
          </button>
          <span className="voice-note">
            Your browser may process speech online.
          </span>
        </>
      )}
      {output && (
        <button
          type="button"
          className="icon"
          aria-label={speaking ? "Stop playback" : "Read final reply aloud"}
          title={speaking ? "Stop playback" : "Read final reply aloud"}
          disabled={!speaking && (disabled || active || !finalText)}
          onClick={togglePlayback}
        >
          {speaking ? <Square /> : <Volume2 />}
        </button>
      )}
      {notice && (
        <span className="voice-status" role="status">
          {notice}
        </span>
      )}
      {!input && (
        <span className="voice-note">
          Microphone unavailable. Type your message.
        </span>
      )}
    </div>
  );
}
