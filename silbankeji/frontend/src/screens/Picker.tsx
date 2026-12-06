import { useEffect, useState } from "react";
import { api, ApiError, type Json } from "../api";
import { Icon, Khatem } from "../components/icons";
import { Sheet } from "../components/ui";
import { ROLE_BLURB, tr } from "../i18n";
import { Silbankeji } from "../mascot/Silbankeji";
import { useApp } from "../store";

export function Picker() {
  const { locale, setLocale, signIn } = useApp();
  const [personas, setPersonas] = useState<Json[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [registering, setRegistering] = useState(false);
  const L = locale === "ar" ? 1 : 0;

  const load = () => {
    setFailed(false);
    api<Json>("/personas")
      .then((r) => setPersonas(r.personas))
      .catch(() => setFailed(true));
  };
  useEffect(load, []);

  return (
    <main className="picker">
      <Khatem className="khatem-bg" size={260} />
      <div className="picker-hero">
        <Silbankeji state="happy" size={132} />
        <h1>{locale === "ar" ? "عسلامة، أنا سلبنكجي" : "Aslema, ana Silbankeji"}</h1>
        <p className="muted">{tr("whoAreYou", locale)}</p>
        <button className="lang" onClick={() => setLocale(locale === "ar" ? "arabizi" : "ar")} aria-label={tr("language", locale)}>
          {locale === "ar" ? "Aa" : "عر"}
        </button>
      </div>
      {failed && (
        <div className="notice" role="alert">
          {tr("offline", locale)} <button className="btn" onClick={load}>{tr("retry", locale)}</button>
        </div>
      )}
      <ul className="persona-list">
        {personas === null && !failed && [0, 1, 2].map((i) => <li key={i}><div className="skeleton" style={{ marginBottom: 8 }} /></li>)}
        {(personas ?? []).map((p, i) => (
          <li key={p.id}>
            <button className="persona" style={{ ["--i" as string]: i }} onClick={() => signIn(p.id)} data-testid={`persona-${p.name}`}>
              <span className="persona-avatar" data-tone={p.role === "cash_agent" || p.role === "advertiser" ? "gold" : p.role === "ops" ? "red" : undefined} aria-hidden>{p.name.slice(0, 1)}</span>
              <span className="row-main">
                <span className="row-title">{p.name}</span>
                <span className="muted small">{ROLE_BLURB[p.role]?.[L] ?? p.role}</span>
              </span>
              <Icon name="chevron" size={18} className="chev flip-rtl" />
            </button>
          </li>
        ))}
      </ul>
      <button className="btn icon-in-btn" onClick={() => setRegistering(true)}><Icon name="wallet" size={18} /> {tr("newWallet", locale)}</button>
      <p className="proto">{tr("prototype", locale)}</p>
      {registering && <Register onClose={() => setRegistering(false)} onDone={(id) => signIn(id)} />}
    </main>
  );
}

function Register({ onClose, onDone }: { onClose: () => void; onDone: (id: string) => void }) {
  const { locale } = useApp();
  const [form, setForm] = useState({ name: "", phone: "", role: "customer", guardianPhone: "" });
  const [error, setError] = useState("");
  const set = (k: string, v: string) => setForm((f) => ({ ...f, [k]: v }));
  const submit = async () => {
    try {
      const r = await api<Json>("/register", { body: { name: form.name, phone: form.phone, role: form.role, guardianPhone: form.guardianPhone || null } });
      onDone(r.id);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : tr("offline", locale));
    }
  };
  return (
    <Sheet title={tr("newWallet", locale)} onClose={onClose} locale={locale}>
      <label className="field"><span>{tr("name", locale)}</span><input value={form.name} maxLength={40} onChange={(e) => set("name", e.target.value)} /></label>
      <label className="field"><span>{tr("phone", locale)}</span><input inputMode="tel" value={form.phone} onChange={(e) => set("phone", e.target.value)} /></label>
      <label className="field">
        <span>{tr("role", locale)}</span>
        <select value={form.role} onChange={(e) => set("role", e.target.value)}>
          <option value="customer">{locale === "ar" ? "حريف" : "7rif"}</option>
          <option value="student">{locale === "ar" ? "تلميذ ولا طالب" : "Telmidh wala taleb"}</option>
          <option value="parent">{locale === "ar" ? "وليّ" : "Wali"}</option>
          <option value="artisan">{locale === "ar" ? "حرفي" : "7arfi"}</option>
          <option value="elder">{locale === "ar" ? "كبير في السنّ" : "Kbir fel sen"}</option>
        </select>
      </label>
      {form.role === "student" && (
        <label className="field"><span>{tr("guardianPhone", locale)}</span><input inputMode="tel" value={form.guardianPhone} onChange={(e) => set("guardianPhone", e.target.value)} /></label>
      )}
      {error && <p className="slip-msg" role="alert">{error}</p>}
      <button className="btn primary" onClick={submit} disabled={!form.name.trim() || form.phone.length < 8}>{tr("create", locale)}</button>
    </Sheet>
  );
}
