import { useEffect, useState } from "react";
import { api, ApiError, type Json } from "../api";
import { CardView, SummaryView } from "../components/Cards";
import { Icon, type IconName } from "../components/icons";
import { Qr } from "../components/ui";
import { dt, tr } from "../i18n";
import { useApp } from "../store";

type View = "menu" | "learn" | "shop" | "keychain" | "settings" | "hood";

export function More() {
  const { profile, locale } = useApp();
  const [view, setView] = useState<View>("menu");
  if (!profile) return null;
  const items: { id: View; label: string; icon: IconName; show: boolean }[] = [
    { id: "learn", label: tr("learn", locale), icon: "book", show: true },
    { id: "shop", label: tr("shop", locale), icon: "store", show: !!profile.merchant },
    { id: "keychain", label: tr("keychain", locale), icon: "key", show: !!profile.keychain },
    { id: "hood", label: tr("hood", locale), icon: "cpu", show: true },
    { id: "settings", label: tr("settings", locale), icon: "settings", show: true },
  ];
  if (view === "menu")
    return (
      <div className="screen">
        <ul className="menu">
          {items.filter((i) => i.show).map((i) => (
            <li key={i.id}>
              <button className="row menu-row" onClick={() => setView(i.id)} data-testid={`menu-${i.id}`}>
                <span className="row-ico" aria-hidden><Icon name={i.icon} size={19} /></span>
                <span className="row-title">{i.label}</span>
                <Icon name="chevron" size={18} className="chev flip-rtl" />
              </button>
            </li>
          ))}
        </ul>
      </div>
    );
  return (
    <div className="screen">
      <button className="ghost back" onClick={() => setView("menu")}><Icon name="chevron" size={16} style={{ transform: locale === "ar" ? "none" : "scaleX(-1)" }} /> {tr("more", locale)}</button>
      {view === "learn" && <Learn />}
      {view === "shop" && <Shop />}
      {view === "keychain" && <Keychain />}
      {view === "hood" && <Hood />}
      {view === "settings" && <Settings />}
    </div>
  );
}

function Learn() {
  const { profile, locale, refresh } = useApp();
  const [cards, setCards] = useState<Json[]>([]);
  const call = async (tool: string, args: Json = {}) => {
    const r = await api<Json>(`/tools/${tool}`, { body: { args } });
    setCards(r.cards ?? []);
    await refresh();
  };
  useEffect(() => {
    if (profile?.mode === "sandbox") void api<Json>("/me/missions").then((r) => setCards([{ type: "missions", items: r.missions }]));
  }, [profile?.mode]);
  if (!profile) return null;
  const on = profile.mode === "sandbox";
  return (
    <>
      <section className="panel">
        <h2 className="h-sm">{tr("practice", locale)}</h2>
        <p className="muted">{tr("practiceOn", locale)}</p>
        <button className={`btn ${on ? "" : "primary"}`} onClick={() => call("start_sandbox_mission", { enabled: !on })} data-testid="toggle-sandbox">
          {on ? (locale === "ar" ? "اخرج للفلوس الحقيقية" : "Ekhrej lel flous el 7a9i9iyin") : (locale === "ar" ? "ادخل للتجربة" : "Dkhol lel tajriba")}
        </button>
      </section>
      <section className="panel">
        <h2 className="h-sm">{tr("quizTitle", locale)}</h2>
        <button className="btn" onClick={() => call("start_scam_quiz")} data-testid="start-quiz">{locale === "ar" ? "ابدا الكويز" : "Ibda el quiz"}</button>
      </section>
      {cards.map((c, i) => (
        <section className="panel" key={i}>
          <CardView card={c} />
        </section>
      ))}
    </>
  );
}

function Shop() {
  const { profile, locale, version } = useApp();
  const [links, setLinks] = useState<Json[]>([]);
  const [summary, setSummary] = useState<Json | null>(null);
  const [form, setForm] = useState({ amount: "", descr: "" });
  const [created, setCreated] = useState<Json | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api<Json>("/me/links").then((r) => setLinks(r.links));
    api<Json>("/me/summary").then(setSummary);
  }, [version, created]);
  if (!profile?.merchant) return null;
  const create = async () => {
    const millimes = Math.round(parseFloat(form.amount.replace(",", ".")) * 1000);
    const r = await api<Json>("/tools/create_payment_link", { body: { args: { amount_millimes: millimes, description: form.descr } } });
    if (r.ok) {
      setCreated(r.cards[0]);
      setError("");
      setForm({ amount: "", descr: "" });
    } else setError(r.message || r.errorCode);
  };
  return (
    <>
      <section className="panel center">
        <h2 className="h-sm">{profile.merchant.tradeName}</h2>
        <Qr value={profile.merchant.qrPayload} label={`QR ${profile.merchant.tradeName}`} />
        <span className="mono">{profile.merchant.publicCode}</span>
      </section>
      {summary?.sales?.count > 0 && (
        <section className="panel"><SummaryView data={summary as Json} /></section>
      )}
      <section className="panel">
        <h2 className="h-sm">{tr("createLink", locale)}</h2>
        <label className="field"><span>{tr("amount", locale)}</span><input inputMode="decimal" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} data-testid="link-amount" /></label>
        <label className="field"><span>{tr("descr", locale)}</span><input value={form.descr} maxLength={80} onChange={(e) => setForm({ ...form, descr: e.target.value })} /></label>
        {error && <p className="slip-msg" role="alert">{error}</p>}
        <button className="btn primary" onClick={create} disabled={!form.amount} data-testid="link-create">{tr("create", locale)}</button>
        {created && <div className="msg-card"><CardView card={created as Json} /></div>}
      </section>
      {links.length > 0 && (
        <ul className="activity">
          {links.map((l) => (
            <li key={l.code}>
              <div className="row">
                <span className="row-main"><span className="row-title mono">{l.code}</span><span className="muted small">{l.description || "—"}</span></span>
                <span className="num">{dt(l.amountMillimes)}<br /><span className="muted small">{l.status}</span></span>
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function Keychain() {
  const { profile, locale, refresh } = useApp();
  const [msg, setMsg] = useState("");
  if (!profile?.keychain) return null;
  const blocked = profile.keychain.status !== "active";
  const block = async () => {
    const r = await api<Json>("/tools/block_keychain", { body: { args: { device_code: profile.keychain!.code } } });
    setMsg(r.message);
    await refresh();
  };
  return (
    <section className="panel center">
      <h2 className="h-sm">{tr("keychain", locale)}</h2>
      <Qr value={`silbankeji:key:${profile.keychain.code}`} label={`QR ${profile.keychain.code}`} />
      <span className="mono">{profile.keychain.code}</span>
      <p className={blocked ? "slip-msg" : "muted"}>{blocked ? (locale === "ar" ? "المفتاح مبلوكي" : "El mfta7 mbloki") : (locale === "ar" ? "المفتاح يخدم" : "El mfta7 yekhdem")}</p>
      {!blocked && <button className="btn danger" onClick={block}>{tr("block", locale)}</button>}
      {msg && <p role="status">{msg}</p>}
    </section>
  );
}

function Hood() {
  const { version } = useApp();
  const [data, setData] = useState<Json | null>(null);
  useEffect(() => {
    api<Json>("/me/trace").then(setData);
  }, [version]);
  if (!data) return null;
  return (
    <section className="panel hood" data-testid="hood">
      <p className="small">engine: <strong>{data.engine}</strong>{data.model ? ` · ${data.model}` : ""}</p>
      <h3 className="h-xs">tools</h3>
      <ul className="trace">
        {data.toolCalls.length === 0 && <li className="muted">—</li>}
        {data.toolCalls.map((t: Json, i: number) => (
          <li key={i}>
            <span className="mono">{t.tool}</span> <span className={t.action === "tool.error" ? "bad" : "ok"}>{t.action === "tool.error" ? "error" : "ok"}</span>
            {t.codes.length > 0 && <span className="codes"> {t.codes.join(" · ")}</span>}
          </li>
        ))}
      </ul>
      <h3 className="h-xs">score</h3>
      <p className="codes">{data.scoreReasonCodes.join(" · ")}</p>
      <h3 className="h-xs">credit</h3>
      <p className="codes">{data.creditReasonCodes.join(" · ") || "—"}</p>
      <p className="muted small">Notes inside payments are untrusted text. Credit is decided by the policy engine, not by the model.</p>
    </section>
  );
}

function Settings() {
  const { profile, locale, setLocale, refresh, signOut } = useApp();
  const [busy, setBusy] = useState(false);
  if (!profile) return null;
  const demo = async (path: string) => {
    setBusy(true);
    try {
      await api(path, { body: {} });
      await refresh();
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <section className="panel">
        <h2 className="h-sm">{tr("language", locale)}</h2>
        <div className="seg" role="group">
          <button className={locale === "arabizi" ? "on" : ""} onClick={() => setLocale("arabizi")}>Arabizi</button>
          <button className={locale === "ar" ? "on" : ""} onClick={() => setLocale("ar")}>عربية</button>
        </div>
      </section>
      <section className="panel">
        <label className="check">
          <input type="checkbox" checked={profile.nudgesMuted} onChange={async (e) => { await api("/me", { method: "PATCH", body: { nudgesMuted: e.target.checked } }); await refresh(); }} />
          <span>{locale === "ar" ? "طفّي التفكير بالتنبيهات" : "Tfi tfakkir el tanbihet"}</span>
        </label>
        <p className="muted small">{tr("nudgesHint", locale)}</p>
      </section>
      <EnginePanel />
      <section className="panel">
        <h2 className="h-sm">{tr("demoTools", locale)}</h2>
        <div className="stack">
          <button className="btn" disabled={busy} onClick={() => demo("/demo/boost")} data-testid="demo-boost">{tr("boost", locale)}</button>
          <button className="btn" disabled={busy} onClick={async () => { await demo("/demo/reset"); signOut(); }} data-testid="demo-reset">{tr("reset", locale)}</button>
        </div>
      </section>
      <button className="btn" onClick={signOut} data-testid="switch">{tr("switchPersona", locale)}</button>
    </>
  );
}

type Probe = { ok: boolean; models: string[]; model: string; toolCalling: string; latencyMs: number | null; error: string; hint: string };

function EnginePanel() {
  const { locale } = useApp();
  const [cfg, setCfg] = useState<Json | null>(null);
  const [provider, setProvider] = useState("auto");
  const [mode, setMode] = useState("llm");
  const [baseUrl, setBaseUrl] = useState("");
  const [model, setModel] = useState("");
  const [probe, setProbe] = useState<Probe | null>(null);
  const [busy, setBusy] = useState<"" | "test" | "save">("");
  const [note, setNote] = useState("");
  const [locked, setLocked] = useState(false);

  useEffect(() => {
    api<Json>("/engine")
      .then((e) => {
        setCfg(e);
        setProvider(e.provider);
        setMode(e.mode);
        setBaseUrl(e.lmstudio.baseUrl);
        setModel(e.lmstudio.model);
      })
      .catch(() => setLocked(true));
  }, []);
  if (locked || !cfg) return null;

  const test = async () => {
    setBusy("test");
    setNote("");
    try {
      const r = await api<Probe>("/engine/test", { body: { baseUrl, model } });
      setProbe(r);
      if (r.ok && !model && r.model) setModel("");
    } catch (error) {
      setProbe({ ok: false, models: [], model: "", toolCalling: "unknown", latencyMs: null, error: error instanceof ApiError ? error.message : tr("offline", locale), hint: "" });
    } finally {
      setBusy("");
    }
  };
  const save = async () => {
    setBusy("save");
    try {
      const e = await api<Json>("/engine", { method: "PUT", body: { provider, mode, baseUrl, model } });
      setCfg(e);
      setNote(tr("engineSaved", locale));
    } catch (error) {
      setNote(error instanceof ApiError ? error.message : tr("offline", locale));
    } finally {
      setBusy("");
    }
  };
  const providers: [string, string][] = [["auto", "Auto"], ["rules", tr("engineRules", locale)], ["lmstudio", "LM Studio"], ["anthropic", "Claude"]];
  const toolWord = (t: string) => (t === "native" ? tr("engineNative", locale) : t === "text" ? tr("engineText", locale) : tr("engineNone", locale));
  return (
    <section className="panel" data-testid="engine-panel">
      <h2 className="h-sm">{tr("engine", locale)}</h2>
      <p className="muted small">{tr("engineHint", locale)}</p>
      <div className="seg stretch" role="group" aria-label={tr("engine", locale)} style={{ marginTop: 12 }}>
        {providers.map(([id, label]) => (
          <button key={id} className={provider === id ? "on" : ""} onClick={() => setProvider(id)} data-testid={`engine-${id}`}>{label}</button>
        ))}
      </div>
      <p className="small muted" style={{ marginTop: 8 }}>
        {tr("via", locale)} <strong>{cfg.effective === "lmstudio" ? "LM Studio" : cfg.effective === "anthropic" ? "Claude" : tr("engineRules", locale)}</strong>
      </p>

      {provider === "lmstudio" && (
        <>
          <label className="field">
            <span>{tr("engineAddress", locale)}</span>
            <input value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} dir="ltr" inputMode="url" autoComplete="off" data-testid="engine-url" />
          </label>
          <label className="field">
            <span>{tr("engineModel", locale)}</span>
            {probe?.models.length ? (
              <select value={model} onChange={(e) => setModel(e.target.value)} dir="ltr" data-testid="engine-model">
                <option value="">{tr("engineAuto", locale)}</option>
                {probe.models.map((m) => <option key={m} value={m}>{m}</option>)}
              </select>
            ) : (
              <input value={model} onChange={(e) => setModel(e.target.value)} dir="ltr" placeholder={tr("engineAuto", locale)} autoComplete="off" data-testid="engine-model" />
            )}
          </label>
          {probe && (
            <p className={`engine-status ${probe.ok ? "" : "bad"}`} role="status" data-testid="engine-result">
              <Icon name={probe.ok ? "check" : "x"} size={16} />
              <span>
                {probe.ok
                  ? `${tr("engineOk", locale)} · ${probe.model} · ${tr("engineTools", locale)}: ${toolWord(probe.toolCalling)}${probe.latencyMs ? ` · ${(probe.latencyMs / 1000).toFixed(1)}s` : ""}`
                  : probe.error}
              </span>
            </p>
          )}
          {probe?.hint && <p className="engine-guide">{probe.hint}</p>}
          {!probe && <p className="engine-guide">{tr("engineGuide", locale)}</p>}
        </>
      )}

      {provider !== "rules" && (
        <div role="radiogroup" aria-label={tr("engineMode", locale)}>
          <h3 className="h-xs">{tr("engineMode", locale)}</h3>
          {([["llm", tr("engineModeLlm", locale)], ["hybrid", tr("engineModeHybrid", locale)]] as const).map(([id, label]) => (
            <label key={id} className={`radio-card ${mode === id ? "on" : ""}`}>
              <input type="radio" name="engine-mode" checked={mode === id} onChange={() => setMode(id)} />
              <span><strong>{id === "llm" ? "LLM" : "Hybrid"}</strong>{label}</span>
            </label>
          ))}
        </div>
      )}

      <div className="engine-actions">
        {provider === "lmstudio" && (
          <button className="btn icon-in-btn" onClick={test} disabled={busy !== ""} data-testid="engine-test">
            <Icon name="plug" size={18} /> {busy === "test" ? "…" : tr("engineTest", locale)}
          </button>
        )}
        <button className="btn primary" onClick={save} disabled={busy !== ""} data-testid="engine-save">{busy === "save" ? "…" : tr("engineSave", locale)}</button>
      </div>
      {note && <p role="status" className="small" style={{ marginTop: 8 }}>{note}</p>}
    </section>
  );
}
