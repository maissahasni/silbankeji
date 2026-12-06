import { useEffect, useState } from "react";
import { api, type Json } from "../api";
import { ActivityList, SummaryView } from "../components/Cards";
import { Sheet } from "../components/ui";
import { dt, tr } from "../i18n";
import { useApp } from "../store";

export function Activity() {
  const { locale, version } = useApp();
  const [items, setItems] = useState<Json[]>([]);
  const [summary, setSummary] = useState<Json | null>(null);
  const [receipt, setReceipt] = useState<Json | null>(null);
  useEffect(() => {
    api<Json>("/me/activity?limit=40").then((r) => setItems(r.items));
    api<Json>("/me/summary").then(setSummary);
  }, [version]);
  const open = async (item: Json) => setReceipt(await api<Json>(`/me/receipt/${item.id}`));
  return (
    <div className="screen">
      {summary && summary.transactionCount > 0 && (
        <section className="panel">
          <h2 className="h-sm">{tr("month", locale)}</h2>
          <SummaryView data={summary} />
        </section>
      )}
      <ActivityList items={items} onOpen={open} />
      {receipt && (
        <Sheet title={tr("receipt", locale)} onClose={() => setReceipt(null)} locale={locale}>
          <dl className="slip-lines">
            <div className="slip-line"><dt>Ref</dt><dd className="mono">{receipt.reference}</dd></div>
            <div className="slip-line"><dt>{locale === "ar" ? "من" : "Men"}</dt><dd>{receipt.from || "—"}</dd></div>
            <div className="slip-line"><dt>{locale === "ar" ? "ل" : "L"}</dt><dd>{receipt.to || "—"}</dd></div>
            <div className="slip-line"><dt>{tr("fee", locale)}</dt><dd className="num">{dt(receipt.feeMillimes)}</dd></div>
            {receipt.memo && <div className="slip-line"><dt>Note</dt><dd className="untrusted">{receipt.memo}</dd></div>}
          </dl>
          <div className="slip-total"><span>{tr("total", locale)}</span><strong className="num">{receipt.direction === "in" ? "+" : "-"}{dt(receipt.totalMillimes)}</strong></div>
          <p className="muted small">{new Date(receipt.createdAt).toLocaleString("fr-TN")} · {tr("prototype", locale)}</p>
        </Sheet>
      )}
    </div>
  );
}
