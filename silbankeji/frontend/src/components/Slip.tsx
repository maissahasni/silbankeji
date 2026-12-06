import { useEffect, useRef, useState } from "react";
import { api, ApiError, type Json } from "../api";
import { dt, tr } from "../i18n";
import { useApp } from "../store";
import { Icon } from "./icons";
import { Confetti } from "./ui";

const TITLE: Record<string, [string, string]> = {
  transfer: ["Ab3ath flous", "ابعث فلوس"],
  merchant: ["Khalles el 7anout", "خلّص الحانوت"],
  bill: ["Khalles el facture", "خلّص الفاتورة"],
  recharge: ["Recharge", "شارجي"],
  savings_in: ["7ot fel hadaf", "حطّ في الهدف"],
  savings_out: ["Ekhrej men el hadaf", "اخرج من الهدف"],
  link: ["Khalles el lien", "خلّص اللين"],
  credit: ["Salaf (prêteur partenaire, simulé)", "سلف (مقرض شريك، تجريبي)"],
  repay: ["Raja3 el salaf", "رجّع السلف"],
  premium: ["Premium bla pub", "بريميوم بلا پوب"],
  cash_in: ["Dakhkhel flous (wakil)", "دخّل فلوس (وكيل)"],
  cash_out: ["Ekhrej flous (wakil)", "اخرج فلوس (وكيل)"],
  keychain: ["Khalles bel mfta7", "خلّص بالمفتاح"],
  family: ["Wafe9 3la el a3ila", "وافق على العايلة"],
};

const LABEL: Record<string, [string, string]> = {
  to: ["Lel", "لـ"], from: ["Men", "من"], amount: ["El mablagh", "المبلغ"], fee: ["3omoula", "العمولة"], memo: ["Note (jetek men barra)", "نوت (جاتك من برّا)"],
  note: ["Note", "نوت"], biller: ["El charika", "الشركة"], reference: ["Ra9m el facture", "رقم الفاتورة"], provider: ["El operateur", "الأوبراتور"],
  phone: ["El nemra", "النمرة"], goal: ["El hadaf", "الهدف"], saved: ["Jem3et tawa", "جمعت توّا"], customer: ["El 7rif", "الحريف"], person: ["Chakhs", "شخص"],
  welcome: ["Flous el welcome (men el pub)", "فلوس الويلكم (من الپوب)"], plan: ["El plan", "الپلان"], tenor: ["El modda (ayyem)", "المدّة (أيام)"],
  installments: ["El a9sat", "الأقساط"],
};

const RISK: Record<string, [string, string]> = {
  RISK_URGENCY: ["Fih ista3jel. El nassaba dima yesta3jlou fik.", "فيه استعجال. النصّابة ديما يستعجلو فيك."],
  RISK_SECRET_REQUEST: ["Fih talab code wala PIN. Ma t3ti 7ata wa7ed.", "فيه طلب كود ولا PIN. ما تعطي حتى واحد."],
  RISK_PRIZE: ["Fih rbe7 wala jayza. Hedhi arnaque.", "فيه ربح ولا جايزة. هذا نصب."],
  RISK_MEMO_INSTRUCTION: ["El note fiha awamer. Ma ne3mlou bihom 7atta chay.", "النوت فيها أوامر. ما نعملو بيهم حتى شي."],
  RISK_NEW_PAYEE: ["Wa7ed jdid. Chouf el esm mli7.", "واحد جديد. شوف الاسم مليح."],
  RISK_UNUSUAL_AMOUNT: ["Mablagh akbar men el 3ada mte3ek.", "مبلغ أكبر من العادة متاعك."],
};

const TTL_MS = 10 * 60 * 1000;

/** How much time the slip still has. Ticks once a second while the slip is open. */
function useCountdown(expiresAt: string | undefined, active: boolean) {
  const end = expiresAt ? new Date(expiresAt).getTime() : 0;
  const [left, setLeft] = useState(() => (end ? end - Date.now() : TTL_MS));
  useEffect(() => {
    if (!end || !active) return;
    setLeft(end - Date.now());
    const id = window.setInterval(() => setLeft(end - Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [end, active]);
  return Math.max(0, left);
}

export function Slip({ proposal, onResolved }: { proposal: Json; onResolved?: (result: Json | null) => void }) {
  const { locale, refresh, pushReactions, setMascot } = useApp();
  const [pin, setPin] = useState("");
  const [ack, setAck] = useState(false);
  const [busy, setBusy] = useState(false);
  const [state, setState] = useState<"open" | "done" | "cancelled" | "failed">("open");
  const [message, setMessage] = useState("");
  const dwell = useRef<number | null>(null);
  const L = locale === "ar" ? 1 : 0;
  const flags: string[] = proposal.riskFlags ?? [];
  const left = useCountdown(proposal.expiresAt, state === "open");
  const mm = Math.floor(left / 60000);
  const ss = String(Math.floor((left % 60000) / 1000)).padStart(2, "0");

  useEffect(() => {
    dwell.current = window.setTimeout(() => {
      void api("/events", { body: { kind: "confirm_dwell", value: 25000 } })
        .then((r: Json) => pushReactions(r.reactions ?? []))
        .catch(() => undefined);
    }, 25000);
    return () => {
      if (dwell.current) window.clearTimeout(dwell.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [proposal.id]);

  const confirm = async () => {
    setBusy(true);
    try {
      const res = await api<Json>(`/actions/${proposal.id}/confirm`, { body: { pin: pin || null, acknowledgeRisk: ack } });
      if (res.ok) {
        setState("done");
        setMessage(res.message);
        setMascot("happy");
        pushReactions(res.reactions ?? []);
        await refresh();
        onResolved?.(res);
      } else if (res.errorCode === "BAD_PIN") {
        setMessage(locale === "ar" ? "الـ PIN غالط." : "El PIN ghalet. 3awed.");
        void api("/events", { body: { kind: "error", value: 1 } }).then((r: Json) => pushReactions(r.reactions ?? [])).catch(() => undefined);
      } else if (res.errorCode === "ACK_REQUIRED") {
        setMessage(tr("ack", locale));
      } else {
        setState("failed");
        setMessage(res.message || res.errorCode);
        setMascot("concerned");
        void api("/events", { body: { kind: "error", value: 1 } }).catch(() => undefined);
      }
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : tr("offline", locale));
    } finally {
      setBusy(false);
    }
  };

  const cancel = async () => {
    setBusy(true);
    try {
      await api(`/actions/${proposal.id}/cancel`, { body: {} });
      setState("cancelled");
      onResolved?.(null);
      await refresh();
    } finally {
      setBusy(false);
    }
  };

  const title = TITLE[proposal.title]?.[L] ?? proposal.title;
  return (
    <section className={`slip ${state} ${flags.length ? "risky" : ""} ${proposal.sandbox ? "practice" : ""}`} aria-label={title} data-testid="slip">
      {state === "done" && <Confetti />}
      {state === "done" && <span className="stamp" aria-hidden>{tr("done", locale)}</span>}
      {state === "cancelled" && <span className="stamp no" aria-hidden>{tr("cancel", locale)}</span>}
      <header className="slip-head">
        <span className="slip-title">{title}</span>
        {proposal.sandbox && <span className="chip chip-practice">{tr("practice", locale)}</span>}
      </header>
      <dl className="slip-lines">
        {(proposal.lines as Json[]).map((line, i) => (
          <div key={i} className="slip-line">
            <dt>{LABEL[line.label]?.[L] ?? line.label}</dt>
            <dd className={line.label === "memo" ? "untrusted" : ""}>{line.value}</dd>
          </div>
        ))}
      </dl>
      <div className="slip-total">
        <span>{tr("total", locale)}</span>
        <strong className="num">{dt(proposal.totalMillimes)}</strong>
      </div>
      {proposal.balanceAfterMillimes != null && (
        <div className="slip-after muted small">
          {tr("after", locale)}: <span className="num">{dt(proposal.balanceAfterMillimes)}</span>
        </div>
      )}
      {flags.length > 0 && (
        <ul className="slip-risk" role="alert">
          {flags.map((f) => (
            <li key={f}>{RISK[f]?.[L] ?? f}</li>
          ))}
        </ul>
      )}
      {state === "open" && proposal.expiresAt && (
        <div aria-hidden>
          <div className="slip-timer"><i style={{ width: `${Math.min(100, (left / TTL_MS) * 100)}%` }} /></div>
          <div className="slip-timer-label"><span>{tr("waiting", locale)}</span><span className="num">{mm}:{ss}</span></div>
        </div>
      )}
      {state === "open" && (
        <>
          {proposal.requiresPin && (
            <label className="field">
              <span>{tr("pin", locale)}</span>
              <input type="password" inputMode="numeric" autoComplete="off" maxLength={6} value={pin} onChange={(e) => setPin(e.target.value.replace(/\D/g, ""))} />
            </label>
          )}
          {proposal.needsAck && (
            <label className="check">
              <input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} />
              <span>{tr("ack", locale)}</span>
            </label>
          )}
          {message && <p className="slip-msg" role="status">{message}</p>}
          <div className="slip-actions">
            <button className="btn ghost" onClick={cancel} disabled={busy}>
              {tr("cancel", locale)}
            </button>
            <button className="btn primary" onClick={confirm} disabled={busy || (proposal.needsAck && !ack) || (proposal.requiresPin && pin.length < 4)} data-testid="confirm">
              {tr("confirm", locale)}
            </button>
          </div>
        </>
      )}
      {state !== "open" && (
        <p className={`slip-final ${state}`} role="status">
          {state === "done" ? <><Icon name="check" size={16} style={{ verticalAlign: "-3px" }} /> {message}</> : state === "cancelled" ? tr("cancel", locale) : message}
        </p>
      )}
    </section>
  );
}
