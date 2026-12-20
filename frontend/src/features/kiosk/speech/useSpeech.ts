import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, type Prompt } from "../../../api/screening";
import { synthesize, transcribe } from "../../../api/speech";
import { copy } from "../copy";
import { capture } from "./capture";

export type Stage = "requesting" | "recording" | "transcribing";
export type Notice =
  "repeat" | "reviewVoice" | "micFailed" | "asrFailed" | "ttsFailed";

export function useSpeech(
  token: string,
  prompt: Prompt,
  onClear: (message: string) => void,
  paused: boolean,
  onDraft: (text: string) => void,
) {
  const [stage, setStage] = useState<Stage | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [alert, setAlert] = useState<{ text: string; language: string } | null>(
    null,
  );
  const [speaker, setSpeaker] = useState<AudioContext | null>(null);
  const mic = useRef<AbortController | null>(null);
  const stop = useRef<(() => void) | null>(null);
  const playback = useRef<AbortController | null>(null);
  const t = copy[prompt.language];

  const interrupt = useCallback(() => {
    playback.current?.abort();
    mic.current?.abort();
  }, []);

  useEffect(() => {
    const hide = () => {
      if (document.hidden) interrupt();
    };
    document.addEventListener("visibilitychange", hide);
    window.addEventListener("pagehide", interrupt);
    return () => {
      document.removeEventListener("visibilitychange", hide);
      window.removeEventListener("pagehide", interrupt);
      mic.current?.abort();
    };
  }, [interrupt]);

  useEffect(() => {
    if (paused) mic.current?.abort();
  }, [paused]);

  useEffect(() => {
    if (!speaker) return;
    return () => {
      void speaker.close().catch(() => {});
    };
  }, [speaker]);

  useEffect(() => {
    if (!speaker || paused || document.hidden) return;
    const controller = new AbortController();
    playback.current = controller;
    const { signal } = controller;
    async function play(context: AudioContext) {
      const bytes = await synthesize(token, signal);
      signal.throwIfAborted();
      const buffer = await context.decodeAudioData(bytes);
      signal.throwIfAborted();
      const source = context.createBufferSource();
      source.buffer = buffer;
      source.connect(context.destination);
      source.start();
      signal.addEventListener("abort", () => source.stop(), { once: true });
    }
    play(speaker).catch((error) => {
      if (signal.aborted) return;
      if (error instanceof ApiError && error.status === 401)
        return onClear(t.expired);
      setNotice("ttsFailed");
      setSpeaker(null);
    });
    return () => controller.abort();
  }, [speaker, token, prompt, t, onClear, paused]);

  function toggleSpeaker() {
    setNotice(null);
    if (speaker) {
      playback.current?.abort();
      setSpeaker(null);
      return;
    }
    try {
      // Unlock playback during the button gesture, before the network request.
      const context = new AudioContext();
      setSpeaker(context);
      void context.resume().catch(() => {
        if (context.state === "closed") return;
        setSpeaker(null);
        setNotice("ttsFailed");
      });
    } catch {
      setNotice("ttsFailed");
    }
  }

  async function dictate() {
    if (mic.current || paused) return;
    playback.current?.abort();
    const controller = new AbortController();
    const { signal } = controller;
    mic.current = controller;
    signal.addEventListener(
      "abort",
      () => {
        if (mic.current === controller) {
          mic.current = null;
          stop.current = null;
          setStage(null);
        }
      },
      { once: true },
    );
    setNotice(null);
    setStage("requesting");
    let uploaded = false;
    try {
      const wav = await capture(signal, (finish) => {
        stop.current = finish;
        setStage("recording");
      });
      signal.throwIfAborted();
      setStage("transcribing");
      uploaded = true;
      const result = await transcribe(token, signal, wav);
      signal.throwIfAborted();
      if (result.urgent_message)
        setAlert({ text: result.urgent_message, language: result.language });
      if (result.repeat || !result.text.trim() || result.text.length > 1000) {
        setNotice("repeat");
      } else {
        onDraft(result.text.trim());
        setNotice("reviewVoice");
      }
    } catch (error) {
      if (signal.aborted) return;
      if (error instanceof ApiError && error.status === 401)
        return onClear(t.expired);
      setNotice(uploaded ? "asrFailed" : "micFailed");
    } finally {
      if (mic.current === controller) {
        mic.current = null;
        stop.current = null;
        setStage(null);
      }
    }
  }

  return {
    stage,
    alert,
    notice,
    reading: !!speaker,
    toggleSpeaker,
    dictate,
    finish: () => stop.current?.(),
    interrupt,
    clearNotice: () => setNotice(null),
    clearAlert: () => setAlert(null),
  };
}
