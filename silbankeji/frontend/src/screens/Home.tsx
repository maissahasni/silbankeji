import { useEffect, useMemo, useRef, useState } from "react";
import { api, type Json } from "../api";
import { ActivityList } from "../components/Cards";
import { Icon, Khatem, type IconName } from "../components/icons";
import { Slip } from "../components/Slip";
import { Qr, Ring, Sparkline } from "../components/ui";
import { dt, tr } from "../i18n";
import { useApp } from "../store";

const ACTIONS: { key: "send" | "payQr" | "bills" | "recharge" | "save" | "credit"; icon: IconName; say: string; tone?: "gold" | "red" }[] = [
  { key: "send", icon: "send", say: "n7eb nab3ath flous" },
  { key: "payQr", icon: "qr", say: "n7eb nkhalles 7anout" },
  { key: "bills", icon: "bolt", say: "n7eb nkhalles facture steg", tone: "gold" },
  { key: "recharge", icon: "phone", say: "charjili 5 dinar ooredoo", tone: "gold" },
  { key: "save", icon: "target", say: "n7eb nwaffer 3la el 3id 100 dinar" },
  { key: "credit", icon: "coins", say: "n7eb nesleff", tone: "red" },
];

export function Home({ ask, goScore }: { ask: (text: string) => void; goScore: () => void }) {
  const { profile, locale, version, reaction, dismissReaction } = useApp();
  const [items, setItems] = useState<Json[] | null>(null);
  const [showQr, setShowQr] = useState(false);
  const [pulse, setPulse] = useState(false);
  const last = useRef<number | null>(null);

  useEffect(() => {
    api<Json>("/me/activity?limit=12").then((r) => setItems(r.items));
  }, [version]);

  const balance = profile?.balanceMillimes ?? 0;
  useEffect(() => {
    if (last.current !== null && last.current !== balance) {
      setPulse(true);
      const t = window.setTimeout(() => setPulse(false), 600);
      return () => window.clearTimeout(t);
    }
    last.current = balance;
  }, [balance]);
  useEffect(() => {
    last.current = balance;
  });

  // Rebuild the balance curve backwards from today's balance and the latest movements.
  const curve = useMemo(() => {
    if (!items || items.length < 2) return [];
    const pts: number[] = [balance];
    let running = balance;
    for (const it of items) {
      running -= it.signedMillimes;
      pts.unshift(running);
    }
    return pts;
  }, [items, balance]);

  if (!profile) return null;
  const L = locale === "ar" ? 1 : 0;
  const greeting =
    profile.activation === "never_opened" || profile.activation === "opened"
      ? [`Aslema ${profile.name}! Goulli chnowa t7eb ta3mel w ana nsa3dek.`, `عسلامة ${profile.name}! قولّي شنوّة تحب تعمل وأنا نعاونك.`][L]
      : [`Aslema bik ${profile.name}.`, `عسلامة بيك ${profile.name}`][L];
  const shortName = profile.name.split(" ")[0];

  return (
    <div className="home">
      <div className="speech" role="status">
        <p>{reaction ? reaction.message : greeting}</p>
        {reaction && (
          <button className="ghost small" onClick={dismissReaction}>
            {tr("close", locale)}
          </button>
        )}
      </div>

      <section className={`balance ${profile.mode}`} aria-label={tr("balance", locale)}>
        <Khatem className="khatem" size={130} />
        <Khatem className="khatem two" size={90} />
        <div className="balance-top">
          <Icon name="wallet" size={18} />
          <span>{tr("balance", locale)} · {shortName}</span>
        </div>
        <div className="balance-chips">
          {profile.mode === "sandbox" && <span className="chip chip-practice">{tr("practice", locale)}</span>}
          {profile.premium && <span className="chip"><Icon name="sparkle" size={12} /> Premium</span>}
        </div>
        <div className={`num balance-amount ${pulse ? "pulse" : ""}`} data-testid="balance">{dt(balance)}</div>
        <Sparkline points={curve} />
        <div className="balance-foot">
          <span>{profile.mode === "sandbox" ? tr("practiceOn", locale) : tr("prototype", locale)}</span>
          {profile.merchant && (
            <button className="btn light icon-in-btn" onClick={() => setShowQr((v) => !v)} aria-expanded={showQr}>
              <Icon name="qr" size={16} /> {profile.merchant.tradeName}
            </button>
          )}
        </div>
        {showQr && profile.merchant && (
          <div className="qr-wrap">
            <Qr value={profile.merchant.qrPayload} label={`QR ${profile.merchant.tradeName}`} />
            <span className="mono">{profile.merchant.publicCode}</span>
          </div>
        )}
      </section>

      <nav className="quick" aria-label="Actions">
        {ACTIONS.map((a) => (
          <button key={a.key} className="quick-btn" data-tone={a.tone} onClick={() => ask(a.say)} data-testid={`quick-${a.key}`}>
            <span className="quick-icon" aria-hidden><Icon name={a.icon} size={20} /></span>
            <span>{tr(a.key, locale)}</span>
          </button>
        ))}
      </nav>

      {profile.pending.length > 0 && (
        <section aria-label={tr("waiting", locale)}>
          <div className="section-title"><h2 className="h-sm">{tr("waiting", locale)}</h2></div>
          {profile.pending.map((p) => (
            <Slip key={p.id} proposal={p} />
          ))}
        </section>
      )}

      <button className="score-row" onClick={goScore}>
        <span className="mini-ring"><Ring value={profile.score} label={tr("score", locale)} size={46} /></span>
        <span className="score-mid">
          <strong>{tr("score", locale)}</strong>
          <span className="muted small num">{profile.score}/100</span>
        </span>
        <span className={`chip ${profile.creditEligible ? "chip-ok" : ""}`}>
          {tr("credit", locale)}{profile.creditEligible ? " ✓" : ""}
        </span>
      </button>

      <section>
        <div className="section-title"><h2 className="h-sm">{tr("recent", locale)}</h2></div>
        {items === null ? <div className="skeleton" /> : <ActivityList items={items.slice(0, 5)} />}
      </section>
    </div>
  );
}
