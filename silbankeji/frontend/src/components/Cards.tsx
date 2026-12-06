import { useState } from "react";
import { api, type Json } from "../api";
import { dt, tr, type Locale } from "../i18n";
import { useApp } from "../store";
import { Slip } from "./Slip";
import { Icon, type IconName } from "./icons";
import { Meter, Qr, Ring } from "./ui";

const CATEGORY: Record<string, [string, string]> = {
  p2p: ["Flous", "فلوس"], family: ["A3ila", "عايلة"], merchant: ["7anout", "حانوت"], sales: ["Bi3", "بيع"], bill: ["Facture", "فاتورة"],
  recharge: ["Recharge", "شارجي"], savings: ["Twfir", "توفير"], welcome: ["Welcome", "ترحيب"], credit: ["Salaf", "سلف"], premium: ["Premium", "بريميوم"],
  cash_in: ["Cash in", "كاش دخل"], cash_out: ["Cash out", "كاش خرج"],
};
const CAT_ICON: Record<string, IconName> = {
  p2p: "send", family: "users", merchant: "store", sales: "cart", bill: "bolt", recharge: "phone", savings: "target", welcome: "gift", credit: "coins", premium: "sparkle", cash_in: "arrowIn", cash_out: "arrowOut",
};
export const catName = (key: string, locale: Locale) => CATEGORY[key]?.[locale === "ar" ? 1 : 0] ?? key;

const COMPONENT: Record<string, [string, string]> = {
  transaction_count: ["9addech tekhdem bih", "قدّاش تخدم بيه"],
  regularity: ["Tekhdem bih kol jom3a", "تخدم بيه كل جمعة"],
  counterparty_diversity: ["Men chkoun t3amalt m3ahom", "من شكون تعاملت معاهم"],
  family_network: ["El a3ila fel wallet", "العايلة في الوالات"],
  category_variety: ["Anwe3 el 3amaliyet", "أنواع العمليات"],
};
export const componentName = (key: string, locale: Locale) => COMPONENT[key]?.[locale === "ar" ? 1 : 0] ?? key;

export function ActivityList({ items, onOpen }: { items: Json[]; onOpen?: (item: Json) => void }) {
  const { locale } = useApp();
  if (!items.length) return <p className="muted">{tr("nothingYet", locale)}</p>;
  return (
    <ul className="activity">
      {items.map((item) => (
        <li key={item.id}>
          <button className="row" onClick={() => onOpen?.(item)} disabled={!onOpen}>
            <span className={`dot cat-${item.category}`} aria-hidden><Icon name={item.kind === "opening" ? "gift" : CAT_ICON[item.category] ?? (item.signedMillimes > 0 ? "arrowIn" : "arrowOut")} size={18} /></span>
            <span className="row-main">
              <span className="row-title">{item.kind === "opening" ? (locale === "ar" ? "السولد متاع البداية (تجربة)" : "Solde el bidaya (tajriba)") : item.label}</span>
              <span className="muted small">
                {item.kind === "opening" ? tr("simulated", locale) : catName(item.category, locale)} · <span className="num">{new Date(item.createdAt).toLocaleDateString("fr-TN", { day: "2-digit", month: "short" })}</span>
                {item.family ? (locale === "ar" ? " · بلا عمولة" : " · bla 3omoula") : ""}
                {item.gaming ? " · ⚠" : ""}
              </span>
            </span>
            <span className={`num amt ${item.signedMillimes > 0 ? "in" : "out"}`}>
              {item.signedMillimes > 0 ? "+" : ""}
              {dt(item.signedMillimes)}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}

export function SummaryView({ data }: { data: Json }) {
  const { locale } = useApp();
  const max = Math.max(1, ...data.byCategory.map((c: Json) => c.millimes));
  const dayMax = Math.max(1, ...data.daily.map((d: Json) => Math.max(d.inMillimes, d.outMillimes)));
  return (
    <div className="summary">
      <div className="split">
        <div>
          <span className="muted small">{tr("in", locale)}</span>
          <div className="num big in">{dt(data.incomeMillimes)}</div>
        </div>
        <div>
          <span className="muted small">{tr("out", locale)}</span>
          <div className="num big out">{dt(data.spentMillimes)}</div>
        </div>
      </div>
      {data.byCategory.length > 0 && (
        <ul className="bars">
          {data.byCategory.slice(0, 5).map((c: Json) => (
            <li key={c.category}>
              <span>{catName(c.category, locale)}</span>
              <span className="bar-track">
                <span className="bar-fill" style={{ width: `${(c.millimes / max) * 100}%` }} />
              </span>
              <span className="num small">{dt(c.millimes)}</span>
            </li>
          ))}
        </ul>
      )}
      <div className="spark" role="img" aria-label={tr("month", locale)}>
        {data.daily.map((d: Json) => (
          <span key={d.day} className="spark-col" title={d.day}>
            <i className="s-in" style={{ height: `${(d.inMillimes / dayMax) * 100}%` }} />
            <i className="s-out" style={{ height: `${(d.outMillimes / dayMax) * 100}%` }} />
          </span>
        ))}
      </div>
      {data.sales?.count > 0 && (
        <p className="small muted">
          {locale === "ar" ? "المبيعات" : "El mabi3at"}: <span className="num">{dt(data.sales.totalMillimes)}</span> · {data.sales.count} {locale === "ar" ? "عملية" : "3amaliya"} · {data.sales.customers} {locale === "ar" ? "حرفاء" : "7orofa"}
        </p>
      )}
    </div>
  );
}

export function ScoreView({ card }: { card: Json }) {
  const { locale } = useApp();
  return (
    <div className="score-view">
      <Ring value={card.score} label="Score" />
      <div className="score-parts">
        {card.components.map((c: Json) => (
          <Meter key={c.key} label={componentName(c.key, locale)} value={Math.round(c.points)} max={c.max} note={`${c.value}/${c.target}`} />
        ))}
        {card.premiumBonus > 0 && <div className="chip">Premium +{card.premiumBonus}</div>}
        {card.gaming && <div className="chip chip-warn">GAMING_PATTERN</div>}
      </div>
    </div>
  );
}

function CreditView({ card }: { card: Json }) {
  const { locale } = useApp();
  const [slip, setSlip] = useState<Json | null>(null);
  const [error, setError] = useState("");
  const L = locale === "ar" ? 1 : 0;
  const ask = async (tool: string, args: Json) => {
    const r = await api<Json>(`/tools/${tool}`, { body: { args } });
    if (r.proposal) setSlip(r.proposal);
    else setError(r.message);
  };
  return (
    <div className="credit-view">
      {card.eligible ? (
        <>
          <p className="big num">{dt(card.limitMillimes)}</p>
          <p className="muted small">
            {card.tenorDays} {["ayyem", "أيام"][L]} · 0% · {["prêteur partenaire (simulé)", "مقرض شريك (تجريبي)"][L]}
          </p>
          <button className="btn primary" onClick={() => ask("request_credit", { amount_millimes: card.limitMillimes })}>
            {tr("credit", locale)} {dt(card.limitMillimes)}
          </button>
        </>
      ) : (
        <p className="muted">
          {card.blocks?.length ? card.blocks.join(", ") : `${card.score}/100 · ${["lezmek", "لازمك"][L]} ${card.needScore ?? 40}`}
        </p>
      )}
      {card.openLoan && (
        <div className="loan">
          <div className="split">
            <span>{["Mazel 3lik", "مازال عليك"][L]}</span>
            <strong className="num">{dt(card.openLoan.outstandingMillimes)}</strong>
          </div>
          <ul className="small">
            {card.openLoan.installments.map((i: Json) => (
              <li key={i.seq}>
                {new Date(i.dueAt).toLocaleDateString("fr-TN")} · <span className="num">{dt(i.amountMillimes)}</span> {i.paid ? "✓" : ""}
              </li>
            ))}
          </ul>
          <button className="btn" onClick={() => ask("repay_credit", { installments: 1 })}>
            {tr("repay", locale)}
          </button>
        </div>
      )}
      {error && <p className="muted small">{error}</p>}
      {slip && <Slip proposal={slip} />}
      {card.reasonCodes?.length > 0 && <p className="codes">{card.reasonCodes.join(" · ")}</p>}
    </div>
  );
}

function QuizView({ card }: { card: Json }) {
  const { locale, refresh } = useApp();
  const [current, setCurrent] = useState<Json>(card);
  const [result, setResult] = useState<Json | null>(null);
  const answer = async (id: string) => {
    const r = await api<Json>("/tools/answer_scam_quiz", { body: { args: { scenario_id: current.scenarioId, answer: id } } });
    setResult(r.cards?.[0] ?? null);
  };
  const next = async () => {
    const r = await api<Json>("/tools/start_scam_quiz", { body: { args: {} } });
    const quiz = r.cards?.find((c: Json) => c.type === "quiz");
    setResult(null);
    if (quiz) setCurrent(quiz);
    await refresh();
  };
  return (
    <div className="quiz">
      <p className="quiz-prompt">{current.prompt}</p>
      {!result ? (
        <div className="quiz-options">
          {current.options.map((o: Json) => (
            <button key={o.id} className={`btn ${o.id === "scam" ? "danger" : ""}`} onClick={() => answer(o.id)}>
              {o.label}
            </button>
          ))}
        </div>
      ) : (
        <>
          <p className={`quiz-result ${result.correct ? "ok" : "bad"}`}>
            {result.correct ? "✓" : "✗"} {result.why}
          </p>
          <p className="muted small">
            {result.right}/{result.total}
          </p>
          <button className="btn" onClick={next}>
            {locale === "ar" ? "اللي بعدو" : "El li ba3dou"}
          </button>
        </>
      )}
    </div>
  );
}

function PaymentLinkView({ card }: { card: Json }) {
  const { locale } = useApp();
  return (
    <div className="link-view">
      <Qr value={card.url} size={132} label={`QR ${card.code}`} />
      <div>
        <div className="num big">{dt(card.amountMillimes)}</div>
        <div className="mono">{card.code}</div>
        {card.description && <div className="muted small">{card.description}</div>}
        <div className="muted small">{tr("simulated", locale)}</div>
      </div>
    </div>
  );
}

const MISSION: Record<string, [string, string]> = {
  first_send: ["Ab3ath flous l wa7ed", "ابعث فلوس لواحد"],
  first_pay: ["Khalles 7anout wala facture", "خلّص حانوت ولا فاتورة"],
  scam_quiz: ["Jaweb 3 as2la fel quiz mta3 el arnaque", "جاوب 3 أسئلة في كويز النصب"],
};

export function MissionsView({ card }: { card: Json }) {
  const { locale } = useApp();
  return (
    <div>
      <p className="muted small">{tr("practiceOn", locale)}</p>
      <ul className="missions">
        {card.items.map((m: Json) => (
          <li key={m.id} className={m.done ? "done" : ""}>
            <Icon name={m.done ? "check" : "target"} size={16} /> {MISSION[m.id]?.[locale === "ar" ? 1 : 0] ?? m.id}
            {m.total ? ` (${m.progress}/${m.total})` : ""}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function CardView({ card }: { card: Json }) {
  const { locale } = useApp();
  switch (card.type) {
    case "balance":
      return (
        <div className="card-balance">
          <span className="muted small">{tr("balance", locale)}{card.book === "sandbox" ? ` · ${tr("practice", locale)}` : ""}</span>
          <div className="num big">{dt(card.amountMillimes)}</div>
        </div>
      );
    case "activity":
      return <ActivityList items={card.items} />;
    case "summary":
      return <SummaryView data={card} />;
    case "score":
      return <ScoreView card={card} />;
    case "credit":
      return <CreditView card={card} />;
    case "quiz":
      return <QuizView card={card} />;
    case "quizResult":
      return (
        <p className={`quiz-result ${card.correct ? "ok" : "bad"}`}>
          {card.correct ? "✓" : "✗"} {card.why}
        </p>
      );
    case "missions":
      return <MissionsView card={card} />;
    case "goal":
      return (
        <div className="goal">
          <strong>{card.name}</strong>
          <Meter label="" value={Math.round(card.savedMillimes / 1000)} max={Math.max(1, Math.round(card.targetMillimes / 1000))} note={`${dt(card.savedMillimes)} / ${dt(card.targetMillimes)}`} />
        </div>
      );
    case "paymentLink":
      return <PaymentLinkView card={card} />;
    case "agents":
      return (
        <ul className="agents">
          {card.items.map((a: Json) => (
            <li key={a.name}>
              <strong>{a.name}</strong> <span className="muted small">{a.addressLabel}</span>
            </li>
          ))}
        </ul>
      );
    default:
      return null;
  }
}
