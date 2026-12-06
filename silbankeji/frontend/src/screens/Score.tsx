import { useEffect, useState } from "react";
import { api, type Json } from "../api";
import { CardView } from "../components/Cards";
import { Icon } from "../components/icons";
import { Ladder } from "../components/ui";
import { tr } from "../i18n";
import { useApp } from "../store";

export function Score() {
  const { locale, version, pushReactions } = useApp();
  const [data, setData] = useState<Json | null>(null);
  const [tip, setTip] = useState("");
  useEffect(() => {
    api<Json>("/me/score").then(setData);
    api<Json>("/tools/get_score", { body: { args: {} } }).then((r) => setTip(r.message));
    api<Json>("/reactions").then((r) => pushReactions(r.reactions ?? []));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [version]);
  if (!data) return <div className="screen"><div className="skeleton" style={{ minHeight: 220 }} /><div className="skeleton" /></div>;
  const L = locale === "ar" ? 1 : 0;
  return (
    <div className="screen">
      <section className="panel">
        <CardView card={data.score} />
        <Ladder value={data.score.score} labels={["0", ["40 · salaf", "40 · سلف"][L], ["70 · salaf akbar", "70 · سلف أكبر"][L]]} />
        {tip && (
          <p className="tip">
            <Icon name="sparkle" size={18} />
            <span><strong>{tr("tip", locale)}:</strong> {tip}</span>
          </p>
        )}
        <details className="why">
          <summary className="muted small">{["Chnowa ta7t el score", "شنوّة تحت السكور"][L]}</summary>
          <p className="codes">{data.score.reasonCodes.join(" · ")}</p>
        </details>
      </section>
      <section className="panel">
        <h2 className="h-sm">{tr("credit", locale)}</h2>
        <CardView card={data.credit} />
      </section>
    </div>
  );
}
