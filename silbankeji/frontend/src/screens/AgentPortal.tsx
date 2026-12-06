import { useState } from "react";
import { api, type Json } from "../api";
import { Icon, Khatem } from "../components/icons";
import { Slip } from "../components/Slip";
import { dt, tr } from "../i18n";
import { useApp } from "../store";

export function AgentPortal() {
  const { profile, locale } = useApp();
  const [query, setQuery] = useState("");
  const [found, setFound] = useState<Json[]>([]);
  const [customer, setCustomer] = useState("");
  const [amount, setAmount] = useState("");
  const [slip, setSlip] = useState<Json | null>(null);
  const [error, setError] = useState("");
  const search = async () => {
    const r = await api<Json>(`/agent/customers?q=${encodeURIComponent(query)}`);
    setFound(r.customers);
  };
  const propose = async (tool: "cash_in" | "cash_out") => {
    const millimes = Math.round(parseFloat(amount.replace(",", ".")) * 1000);
    const r = await api<Json>(`/tools/${tool}`, { body: { args: { customer, amount_millimes: millimes } } });
    if (r.proposal) {
      setSlip(r.proposal);
      setError("");
    } else setError(r.message || r.errorCode);
  };
  return (
    <div className="screen">
      <section className="balance">
        <Khatem className="khatem" size={130} />
        <div className="balance-top"><Icon name="wallet" size={18} /><span>{tr("balance", locale)} · {locale === "ar" ? "الكايس" : "caisse"}</span></div>
        <div className="num balance-amount" data-testid="till">{profile ? dt(profile.tillMillimes ?? 0) : ""}</div>
        <div className="balance-foot"><span>{tr("prototype", locale)}</span></div>
      </section>
      <section className="panel">
        <h2 className="h-sm">{tr("customer", locale)}</h2>
        <div className="inline-row">
          <input value={query} onChange={(e) => setQuery(e.target.value)} aria-label={tr("customer", locale)} data-testid="agent-search" />
          <button className="btn" onClick={search}>{tr("find", locale)}</button>
        </div>
        <ul className="activity">
          {found.map((c) => (
            <li key={c.phone}>
              <button className={`row ${customer === c.name ? "picked" : ""}`} onClick={() => setCustomer(c.name)}>
                <span className="row-title">{c.name}</span>
                <span className="muted small">{c.phone}</span>
              </button>
            </li>
          ))}
        </ul>
        <label className="field"><span>{tr("amount", locale)}</span><input inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} data-testid="agent-amount" /></label>
        <div className="slip-actions">
          <button className="btn" disabled={!customer || !amount} onClick={() => propose("cash_out")}>{tr("cashOut", locale)}</button>
          <button className="btn primary" disabled={!customer || !amount} onClick={() => propose("cash_in")} data-testid="agent-cash-in">{tr("cashIn", locale)}</button>
        </div>
        {error && <p className="slip-msg" role="alert">{error}</p>}
      </section>
      {slip && <Slip proposal={slip} onResolved={() => setSlip(null)} />}
    </div>
  );
}
