// Voice in and out, with the browser's own speech engines. Nothing is recorded or uploaded by the app.
//
// In:  SpeechRecognition (Chrome, Edge, Safari). Chrome sends the audio to Google's recogniser, so it needs
//      internet; Firefox has none. Tunisian Arabic (ar-TN) first, then close neighbours.
// Out: speechSynthesis with an Arabic voice. The server sends the reply in Arabic script ("speech") because
//      Arabic voices cannot read Arabizi.

export type VoiceProblem = "unsupported" | "insecure" | "denied" | "nomic" | "network" | "nospeech" | "other";

/* eslint-disable @typescript-eslint/no-explicit-any */
const recognitionCtor = (): any => (window as any).SpeechRecognition ?? (window as any).webkitSpeechRecognition;

export const canListen = () => typeof window !== "undefined" && !!recognitionCtor();
export const canSpeak = () => typeof window !== "undefined" && "speechSynthesis" in window && typeof SpeechSynthesisUtterance !== "undefined";

const LANGS = ["ar-TN", "ar-DZ", "ar-MA", "ar-EG", "ar-SA"];

export type Listener = { stop: () => void };

export function listen(handlers: {
  onStart: () => void;
  onInterim: (text: string) => void;
  onFinal: (text: string) => void;
  onProblem: (problem: VoiceProblem) => void;
  onEnd: () => void;
}): Listener | null {
  const Ctor = recognitionCtor();
  if (!Ctor) {
    handlers.onProblem("unsupported");
    return null;
  }
  if (!window.isSecureContext) {
    handlers.onProblem("insecure");
    return null;
  }
  let langIndex = 0;
  let finished = false;
  let heard = false;
  let current: any = null;

  const begin = () => {
    const rec = new Ctor();
    current = rec;
    rec.lang = LANGS[langIndex];
    rec.interimResults = true;
    rec.continuous = false;
    rec.maxAlternatives = 1;
    let failed = false;
    rec.onstart = () => handlers.onStart();
    rec.onresult = (event: any) => {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const piece = event.results[i][0]?.transcript ?? "";
        if (event.results[i].isFinal) {
          const text = piece.trim();
          if (text && !finished) {
            heard = true;
            finished = true;
            handlers.onFinal(text);
          }
        } else interim += piece;
      }
      if (interim && !finished) handlers.onInterim(interim.trim());
    };
    rec.onerror = (event: any) => {
      const code = String(event?.error ?? "");
      if (code === "language-not-supported" && langIndex < LANGS.length - 1) {
        langIndex += 1;
        failed = true;
        begin();
        return;
      }
      if (code === "aborted") return;
      failed = true;
      finished = true;
      const map: Record<string, VoiceProblem> = {
        "not-allowed": "denied",
        "service-not-allowed": "denied",
        "audio-capture": "nomic",
        network: "network",
        "no-speech": "nospeech",
      };
      handlers.onProblem(map[code] ?? "other");
    };
    rec.onend = () => {
      if (failed && !finished) return; // a retry with another language is starting
      if (!heard && !finished) {
        finished = true;
        handlers.onProblem("nospeech");
      }
      handlers.onEnd();
    };
    try {
      rec.start();
    } catch {
      finished = true;
      handlers.onProblem("other");
      handlers.onEnd();
    }
  };
  begin();
  return { stop: () => current?.stop() };
}

// ---------------------------------------------------------------- speaking

let cachedVoices: SpeechSynthesisVoice[] = [];
const refreshVoices = () => {
  if (canSpeak()) cachedVoices = window.speechSynthesis.getVoices();
};
if (canSpeak()) {
  refreshVoices();
  window.speechSynthesis.addEventListener?.("voiceschanged", refreshVoices);
}

/** Best Arabic voice installed: Tunisian, then other Maghreb, then any Arabic. Undefined when there is none. */
export function arabicVoice(): SpeechSynthesisVoice | undefined {
  if (!cachedVoices.length) refreshVoices();
  for (const lang of ["ar-TN", "ar-DZ", "ar-MA", "ar-LY", "ar-EG", "ar-SA", "ar"]) {
    const found = cachedVoices.find((v) => v.lang.replace("_", "-").toLowerCase().startsWith(lang.toLowerCase()));
    if (found) return found;
  }
  return undefined;
}

/** Short pieces: Chrome stops reading long utterances after about 15 seconds. */
export function chunks(text: string): string[] {
  const pieces = text.split(/(?<=[.!?؟،:])\s+/).map((p) => p.trim()).filter(Boolean);
  const out: string[] = [];
  for (const piece of pieces) {
    if (piece.length <= 180) out.push(piece);
    else for (let i = 0; i < piece.length; i += 160) out.push(piece.slice(i, i + 160));
  }
  return out;
}

let token = 0;

export function stopSpeaking() {
  token += 1;
  if (canSpeak()) window.speechSynthesis.cancel();
}

export function speak(text: string, handlers: { onStart?: () => void; onEnd?: () => void } = {}): boolean {
  if (!canSpeak() || !text.trim()) return false;
  const synth = window.speechSynthesis;
  synth.cancel();
  const mine = ++token;
  const voice = arabicVoice();
  const parts = chunks(text);
  let index = 0;
  const next = () => {
    if (mine !== token) return;
    if (index >= parts.length) {
      handlers.onEnd?.();
      return;
    }
    const utterance = new SpeechSynthesisUtterance(parts[index++]);
    utterance.lang = voice?.lang || "ar-TN";
    if (voice) utterance.voice = voice;
    utterance.rate = 0.95;
    utterance.onstart = () => {
      if (index === 1) handlers.onStart?.();
    };
    utterance.onend = next;
    utterance.onerror = () => {
      if (mine === token) handlers.onEnd?.();
    };
    try {
      synth.speak(utterance);
    } catch {
      handlers.onEnd?.();
    }
  };
  try {
    next();
  } catch {
    return false; // a broken speech engine must never break the chat
  }
  return true;
}
