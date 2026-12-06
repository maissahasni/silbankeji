import { useEffect, useState } from "react";
import { api, type Json } from "../api";
import { dt } from "../i18n";
import { useApp } from "../store";

const NAMES: Record<string, [string, string]> = {
  registered: ["Msajlin", "مسجّلين"], first_transaction: ["3mal 3amaliya", "عمل عملية"], repeat_3_plus: ["3awed 3+ marrat", "عاود 3+ مرّات"], active_30d: ["Nachit 30 youm", "ناشط 30 يوم"],
  canteen: ["Cantine", "كنتين"], grocery: ["7anout", "حانوت"], pottery: ["Fakhkhar", "فخار"], other: ["Okhra", "أخرى"],
  tunis: ["Tounes", "تونس"], sfax: ["Sfax", "صفاقس"], sousse: ["Sousse", "سوسة"], sidi_bouzid: ["Sidi Bouzid", "سيدي بوزيد"], student: ["Talaba", "طلبة"], family: ["A3ila", "عايلة"],
};

function Bars({ rows, label }: { rows: { key: string; value: number }[]; label: string }) {
  const { locale } = useApp();
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <ul className="bars" aria-label={label}>
      {rows.map((r) => (
        <li key={r.key}>
          <span>{NAMES[r.key]?.[locale === "ar" ? 1 : 0] ?? r.key}</span>
          <span className="bar-track"><span className="bar-fill" style={{ width: `${(r.value / max) * 100}%` }} /></span>
          <span className="num small">{r.value}</span>
        </li>
      ))}
    </ul>
  );
}

export function Dashboards() {
  const { profile, locale } = useApp();
  const [ads, setAds] = useState<Json | null>(null);
  const [ops, setOps] = useState<Json | null>(null);
  useEffect(() => {
    api<Json>("/dashboards/advertiser").then(setAds).catch(() => undefined);
    if (profile?.role === "ops") api<Json>("/dashboards/ops").then(setOps).catch(() => undefined);
  }, [profile?.role]);
  const L = locale === "ar" ? 1 : 0;
  return (
    <div className="screen" data-testid="dashboards">
      {ads && (
        <section className="panel">
          <h2 className="h-sm">{["El welcome · el mo3linin", "الويلكم · المعلنين"][L]}</h2>
          <div className="split">
            <div><span className="muted small">{["Welcome elli tat3a", "ويلكم اللي تعطى"][L]}</span><div className="num big">{ads.welcomeDeposits}</div></div>
            <div><span className="muted small">{["Mazel fel budget", "مازال في البودجي"][L]}</span><div className="num big">{dt(ads.budgetLeftMillimes)}</div></div>
          </div>
          <h3 className="h-xs">{["Men win", "من وين"][L]}</h3>
          <Bars rows={ads.byRegion.map((r: Json) => ({ key: r.key, value: r.count }))} label="regions" />
          <h3 className="h-xs">{["El 7wanet fi 30 youm", "الحوانت في 30 يوم"][L]}</h3>
          <Bars rows={ads.merchantCategories30d.map((r: Json) => ({ key: r.key, value: r.count }))} label="merchants" />
          <p className="muted small">impressions: <span className="num">{ads.impressions.value}</span> ({["simulé", "تجريبي"][L]}). {ads.note}</p>
        </section>
      )}
      {ops && (
        <>
          <section className="panel">
            <h2 className="h-sm">{["Entonnoir", "القمع"][L]}</h2>
            <Bars rows={ops.funnel.map((f: Json) => ({ key: f.step, value: f.count }))} label="funnel" />
            <div className="split">
              <div><span className="muted small">7 ayyem</span><div className="num big">{ops.retention.active7d}</div></div>
              <div><span className="muted small">30 youm</span><div className="num big">{ops.retention.active30d}</div></div>
            </div>
          </section>
          <section className="panel">
            <h2 className="h-sm">Cash vs wallet</h2>
            <div className="split">
              <div><span className="muted small">Cash</span><div className="num">{dt(ops.cashVsWallet.cashMillimes)}</div></div>
              <div><span className="muted small">Wallet</span><div className="num">{dt(ops.cashVsWallet.walletMillimes)}</div></div>
            </div>
            <p className="muted small">wallet share: <span className="num">{Math.round(ops.cashVsWallet.walletShare * 100)}%</span></p>
          </section>
          <section className="panel">
            <h2 className="h-sm">{["El salaf w el amen", "السلف والأمان"][L]}</h2>
            <p className="small">loans: <span className="num">{ops.credit.loansIssued}</span> · installments: <span className="num">{ops.credit.installmentsPaid}/{ops.credit.installmentsTotal}</span></p>
            <p className="small">risk alerts: <span className="num">{ops.safety.riskAlerts}</span> · gaming flagged: <span className="num">{ops.safety.gamingFlagged}</span></p>
            <p className="muted small">{ops.note}</p>
          </section>
        </>
      )}
    </div>
  );
}
