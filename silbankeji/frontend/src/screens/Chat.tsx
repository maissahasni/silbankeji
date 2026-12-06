import { useCallback, useEffect, useRef, useState } from "react";
import { api, chatStream, type Json } from "../api";
import { CardView } from "../components/Cards";
import { Icon } from "../components/icons";
import { Slip } from "../components/Slip";
import { tr } from "../i18n";
import { Silbankeji } from "../mascot/Silbankeji";
import { useApp } from "../store";
import { arabicVoice, canSpeak, listen, speak, stopSpeaking, type Listener, type VoiceProblem } from "../voice";

type Msg = { id: number; role: "user" | "assistant"; text: string; cards: Json[]; proposals: Json[]; pending?: boolean; failed?: boolean; speech?: string };
const PROBLEM_TEXT: Record<VoiceProblem, "voiceUnsupported" | "voiceInsecure" | "voiceDenied" | "voiceNoMic" | "voiceNetwork" | "voiceNoSpeech" | "voiceOther"> = {
  unsupported: "voiceUnsupported", insecure: "voiceInsecure", denied: "voiceDenied", nomic: "voiceNoMic", network: "voiceNetwork", nospeech: "voiceNoSpeech", other: "voiceOther",
};
type EngineInfo = { engine: string; model?: string; note?: string };

const SUGGEST: Record<string, [string, string][]> = {
  artisan: [["9addech 3andi", "قدّاش عندي"], ["chnowa el score mte3i", "شنوّة السكور متاعي"], ["n7eb nesleff", "نحب نتسلّف"], ["a3mel lien 30 dinar", "اعمل لين 30 دينار"]],
  parent: [["ab3ath 20 dinar l Yasmine", "ابعث 20 دينار ليسمين"], ["9addech 3andi", "قدّاش عندي"], ["n7eb net3allem", "نحب نتعلّم"]],
  student: [["n7eb net3allem", "نحب نتعلّم"], ["quiz", "كويز"], ["9addech 3andi", "قدّاش عندي"]],
  elder: [["win el wakil", "وين الوكيل"], ["dhay3et el mfatih", "ضيّعت المفتاح"], ["9addech 3andi", "قدّاش عندي"]],
  cash_agent: [["dakhkhel 20 dinar l Haj Salem", "دخّل 20 دينار لحاج سالم"], ["9addech 3andi", "قدّاش عندي"]],
  customer: [["9addech 3andi", "قدّاش عندي"], ["n7eb net3allem", "نحب نتعلّم"], ["n7eb nkhalles facture steg", "نحب نخلّص فاتورة ستاق"]],
};
const TOOL_WORD: Record<string, [string, string]> = {
  get_balance: ["el solde", "السولد"], get_activity: ["el 7arakat", "الحركات"], get_score: ["el score", "السكور"], create_transfer: ["el wara9a", "الورقة"],
  pay_bill: ["el facture", "الفاتورة"], recharge_phone: ["el recharge", "الشارجي"], request_credit: ["el salaf", "السلف"], check_credit_eligibility: ["el salaf", "السلف"],
  start_scam_quiz: ["el quiz", "الكويز"], get_ledger_summary: ["el 7sab", "الحساب"], find_cash_agent: ["el wakil", "الوكيل"], create_payment_link: ["el lien", "اللين"],
  create_savings_goal: ["el hadaf", "الهدف"], deposit_savings: ["el hadaf", "الهدف"], explain_decision: ["el sabab", "السبب"],
};
let counter = 0;

export function Chat({ seed, onSeedUsed }: { seed?: string; onSeedUsed?: () => void }) {
  const { profile, locale, setMascot, mascot, pushReactions, refresh } = useApp();
  const [messages, setMessages] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const [status, setStatus] = useState<Json | null>(null);
  const [engine, setEngine] = useState<EngineInfo | null>(null);
  const bottom = useRef<HTMLDivElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const listener = useRef<Listener | null>(null);
  const [voiceNote, setVoiceNote] = useState<string | null>(null);
  const [speakingId, setSpeakingId] = useState<number | null>(null);
  const [autoSpeak, setAutoSpeak] = useState(() => localStorage.getItem("sb.autospeak") === "1");
  const autoRef = useRef(autoSpeak);
  autoRef.current = autoSpeak;

  // Leaving the chat stops the microphone and the voice.
  useEffect(() => () => {
    listener.current?.stop();
    stopSpeaking();
  }, []);

  const say = useCallback(
    (id: number, speech: string) => {
      if (!speech || !canSpeak()) return;
      if (!arabicVoice()) setVoiceNote(tr("voiceNoVoice", locale));
      setSpeakingId(id);
      setMascot("speaking");
      const ok = speak(speech, {
        onEnd: () => {
          setSpeakingId((now) => (now === id ? null : now));
          setMascot("idle");
        },
      });
      if (!ok) setSpeakingId(null);
    },
    [locale, setMascot],
  );

  useEffect(() => {
    // Restore history, and bring back any slip that is still waiting for the person to press Confirm.
    Promise.all([api<Json>("/me/chat"), api<Json>("/actions/pending")]).then(([history, open]) => {
      const waiting = new Map<string, Json>((open.pending as Json[]).map((p) => [p.id, p]));
      setMessages(
        (history.messages as Json[]).map((m) => ({
          id: ++counter,
          role: m.role,
          text: m.text,
          speech: m.speech || "",
          cards: (m.cards as Json[]).filter((c) => c.type !== "state" && c.type !== "proposal" && c.type !== "speech"),
          proposals: (m.cards as Json[]).filter((c) => c.type === "proposal" && waiting.has(c.id)).map((c) => waiting.get(c.id) as Json),
        })),
      );
    });
  }, []);
  useEffect(() => {
    api<Json>("/engine")
      .then((e) => setEngine({ engine: e.effective, model: e.effective === "lmstudio" ? e.lmstudio.model : e.effective === "anthropic" ? e.anthropic.model : "" }))
      .catch(() => undefined);
  }, []);
  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, status]);
  // A slip grows when it is confirmed (stamp, message). Keep the end in view if the person was reading the end.
  useEffect(() => {
    const box = log.current;
    const inner = box?.firstElementChild;
    if (!box || !inner || typeof ResizeObserver === "undefined") return;
    const watcher = new ResizeObserver(() => {
      if (box.scrollHeight - box.scrollTop - box.clientHeight < 220) box.scrollTop = box.scrollHeight;
    });
    watcher.observe(inner);
    return () => watcher.disconnect();
  }, []);

  const send = useCallback(
    async (raw: string, viaVoice = false) => {
      const value = raw.trim();
      if (!value || busy) return;
      stopSpeaking();
      setSpeakingId(null);
      setVoiceNote(null);
      setText("");
      setBusy(true);
      setMascot("thinking");
      const id = ++counter;
      setStatus(null);
      setMessages((m) => [...m, { id: id, role: "user", text: value, cards: [], proposals: [] }, { id: id + 0.5, role: "assistant", text: "", cards: [], proposals: [], pending: true }]);
      const patch = (fn: (m: Msg) => Msg) => setMessages((all) => all.map((x) => (x.id === id + 0.5 ? fn(x) : x)));
      try {
        await chatStream(value, {
          onAvatar: (s) => setMascot(s as never),
          onStatus: (st) => setStatus(st),
          onText: (chunk) => {
            setMascot("speaking");
            setStatus(null);
            patch((m) => ({ ...m, pending: false, text: m.text + chunk }));
          },
          onCard: (c) => c.type !== "state" && patch((m) => ({ ...m, cards: [...m.cards, c] })),
          onProposal: (p) => patch((m) => ({ ...m, proposals: [...m.proposals, p] })),
          onReaction: (r) => pushReactions([r as never]),
          onError: (err) => {
            patch((m) => ({ ...m, pending: false, failed: true, text: err.message || tr("offline", locale) }));
            setMascot("concerned");
          },
          onDone: (info) => {
            setMascot(info.avatarState);
            setEngine({ engine: info.engine, model: info.model, note: info.engineNote });
            if (info.speech) {
              patch((m) => ({ ...m, speech: info.speech }));
              if (viaVoice || autoRef.current) say(id + 0.5, info.speech);
            }
          },
        });
      } catch {
        patch((m) => ({ ...m, pending: false, failed: true, text: tr("offline", locale) }));
        setMascot("concerned");
      } finally {
        patch((m) => ({ ...m, pending: false }));
        setStatus(null);
        setBusy(false);
        void refresh();
      }
    },
    [busy, locale, pushReactions, refresh, say, setMascot],
  );

  useEffect(() => {
    if (seed) {
      onSeedUsed?.();
      void send(seed);
    }
  }, [seed]); // eslint-disable-line react-hooks/exhaustive-deps

  const lastHolder = new Map<string, number>();
  messages.forEach((m) => m.proposals.forEach((p) => lastHolder.set(p.id, m.id)));

  const toggleMic = () => {
    if (listening) {
      listener.current?.stop();
      return;
    }
    stopSpeaking();
    setSpeakingId(null);
    setVoiceNote(null);
    listener.current = listen({
      onStart: () => {
        setListening(true);
        setMascot("listening");
      },
      onInterim: (heard) => setText(heard),
      onFinal: (heard) => {
        setText("");
        void send(heard, true);
      },
      onProblem: (problem) => {
        setVoiceNote(tr(PROBLEM_TEXT[problem], locale));
        setMascot("idle");
      },
      onEnd: () => setListening(false),
    });
  };

  const toggleAutoSpeak = () => {
    const next = !autoSpeak;
    setAutoSpeak(next);
    localStorage.setItem("sb.autospeak", next ? "1" : "0");
    if (!next) {
      stopSpeaking();
      setSpeakingId(null);
    }
  };

  return (
    <div className="chat">
      <div className={`chat-hero ${messages.length ? "compact" : ""}`}>
        <Silbankeji state={listening ? "listening" : mascot} size={messages.length ? 44 : 92} />
        <div className="voice-bar">
          {canSpeak() && (
            <button type="button" className={`voice-toggle ${autoSpeak ? "on" : ""}`} onClick={toggleAutoSpeak} aria-pressed={autoSpeak} data-testid="voice-toggle">
              <Icon name={autoSpeak ? "volume" : "volumeOff"} size={16} />
              <span>{tr(autoSpeak ? "speakOn" : "speakOff", locale)}</span>
            </button>
          )}
          {speakingId !== null && (
            <button type="button" className="voice-toggle on" onClick={() => { stopSpeaking(); setSpeakingId(null); setMascot("idle"); }} data-testid="voice-stop">
              <Icon name="stop" size={14} />
              <span>{tr("stopVoice", locale)}</span>
            </button>
          )}
        </div>
        <div className="engine-line" data-testid="engine-line">
          <span className={`engine-dot ${engine?.note ? "off" : ""}`} aria-hidden />
          {engine ? (
            <>
              <span>{engineLabel(engine.engine, locale)}</span>
              {engine.model ? <span className="mono">{engine.model}</span> : null}
              {engine.note ? <span className="chip chip-engine" title={engine.note}>{tr("engineRules", locale)}</span> : null}
            </>
          ) : null}
        </div>
      </div>
      <div className="chat-log" aria-live="polite" ref={log}>
        <div className="chat-inner">
        {messages.length === 0 && (
          <div className="chat-empty">
            <Icon name="sparkle" size={26} />
            <p>{tr("ask", locale)}</p>
          </div>
        )}
        {messages.map((m) => (
          <div key={m.id} className={`msg ${m.role}`}>
            {m.pending && !m.text && (
              <div className="msg-row">
                <span className="msg-avatar" aria-hidden><Silbankeji state="thinking" size={28} /></span>
                <p className="bubble typing" role="status" aria-label={tr("thinking", locale)}><i /><i /><i /></p>
              </div>
            )}
            {m.pending && !m.text && status?.state === "tool" && (
              <span className="status-pill"><span className="spin" aria-hidden />{tr("toolWorking", locale, { tool: TOOL_WORD[status.tool]?.[locale === "ar" ? 1 : 0] ?? "" }).trim()}</span>
            )}
            {m.text && (
              <div className="msg-row">
                {m.role === "assistant" && <span className="msg-avatar" aria-hidden><Silbankeji state={m.failed ? "concerned" : "idle"} size={28} /></span>}
                <p className="bubble">{m.text}</p>
                {m.role === "assistant" && m.speech && canSpeak() && (
                  <button type="button" className={`replay ${speakingId === m.id ? "on" : ""}`} onClick={() => (speakingId === m.id ? (stopSpeaking(), setSpeakingId(null), setMascot("idle")) : say(m.id, m.speech as string))} aria-label={tr(speakingId === m.id ? "stopVoice" : "replay", locale)} data-testid="replay">
                    <Icon name={speakingId === m.id ? "stop" : "volume"} size={16} />
                  </button>
                )}
              </div>
            )}
            {m.cards.map((c, i) => (
              <div className="msg-card" key={i}>
                <CardView card={c} />
              </div>
            ))}
            {m.proposals.filter((p) => lastHolder.get(p.id) === m.id).map((p) => (
              <Slip key={p.id} proposal={p} />
            ))}
          </div>
        ))}
        <div ref={bottom} />
        </div>
      </div>
      {voiceNote && (
        <p className="voice-note" role="status" data-testid="voice-note">
          <span>{voiceNote}</span>
          <button type="button" className="ghost small" onClick={() => setVoiceNote(null)} aria-label={tr("close", locale)}><Icon name="x" size={14} /></button>
        </p>
      )}
      <div className="chips" role="list">
        {(SUGGEST[profile?.role ?? "customer"] ?? SUGGEST.customer).map(([latin, arabic]) => (
          <button key={latin} role="listitem" className="chip-btn" onClick={() => void send(locale === "ar" ? arabic : latin)} disabled={busy}>
            {locale === "ar" ? arabic : latin}
          </button>
        ))}
      </div>
      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          void send(text);
        }}
      >
        <button type="button" className={`mic ${listening ? "on" : ""}`} onClick={toggleMic} aria-label={tr("speak", locale)} aria-pressed={listening} data-testid="mic">
          <Icon name="mic" size={22} />
        </button>
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder={listening ? tr("listening", locale) : tr("ask", locale)} aria-label={tr("ask", locale)} maxLength={600} data-testid="chat-input" />
        <button className="btn primary" type="submit" disabled={busy || !text.trim()} data-testid="chat-send">
          <Icon name="send" size={18} className="flip-rtl" /> <span className="sr-only">{tr("send", locale)}</span>
        </button>
      </form>
    </div>
  );
}

function engineLabel(engine: string, locale: "arabizi" | "ar") {
  if (engine === "lmstudio") return tr("engineLocal", locale);
  if (engine === "anthropic") return tr("engineClaude", locale);
  return tr("engineRules", locale);
}
