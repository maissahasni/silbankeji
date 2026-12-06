import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import QRCode from "qrcode";
import { tr, type Locale } from "../i18n";
import { Icon } from "./icons";

export function Sheet({ title, onClose, children, locale }: { title: string; onClose: () => void; children: ReactNode; locale: Locale }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    ref.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      previous?.focus();
    };
  }, [onClose]);
  return (
    <div className="sheet-backdrop" onClick={onClose}>
      <div className="sheet" role="dialog" aria-modal="true" aria-label={title} tabIndex={-1} ref={ref} onClick={(e) => e.stopPropagation()}>
        <div className="sheet-head">
          <h2>{title}</h2>
          <button className="ghost" onClick={onClose} aria-label={tr("close", locale)}>
            <Icon name="x" size={20} />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function Qr({ value, size = 168, label }: { value: string; size?: number; label: string }) {
  const [src, setSrc] = useState("");
  useEffect(() => {
    let alive = true;
    QRCode.toDataURL(value, { margin: 1, width: size * 2, color: { dark: "#1f1a14", light: "#ffffff" } }).then((url) => alive && setSrc(url));
    return () => {
      alive = false;
    };
  }, [value, size]);
  return src ? <img className="qr" src={src} width={size} height={size} alt={label} /> : <div className="qr" style={{ width: size, height: size }} />;
}

export function Ring({ value, max = 100, label, size }: { value: number; max?: number; label: string; size?: number }) {
  const r = 52;
  const c = 2 * Math.PI * r;
  const [shown, setShown] = useState(0);
  useEffect(() => {
    const id = requestAnimationFrame(() => setShown(value));
    return () => cancelAnimationFrame(id);
  }, [value]);
  const offset = c * (1 - Math.min(1, shown / max));
  const tone = value >= 70 ? "var(--sb-ok)" : value >= 40 ? "var(--sb-primary)" : "var(--sb-accent)";
  return (
    <svg className="score-ring" style={size ? { width: size, height: size } : undefined} viewBox="0 0 128 128" role="img" aria-label={`${label} ${value}/${max}`}>
      <circle cx="64" cy="64" r={r} fill="none" stroke="var(--sb-line)" strokeWidth="10" />
      <circle
        cx="64"
        cy="64"
        r={r}
        fill="none"
        stroke={tone}
        strokeWidth="10"
        strokeLinecap="round"
        strokeDasharray={c}
        strokeDashoffset={offset}
        transform="rotate(-90 64 64)"
        style={{ transition: "stroke-dashoffset 900ms cubic-bezier(.2,.8,.2,1)" }}
      />
      <text x="64" y="70" textAnchor="middle" className="score-ring-num">
        {value}
      </text>
      <text x="64" y="90" textAnchor="middle" className="score-ring-sub">
        / {max}
      </text>
    </svg>
  );
}

/** Where the score sits on the ladder: under 40 no credit, 40 to 69 small credit, 70 and up more. */
export function Ladder({ value, labels }: { value: number; labels: [string, string, string] }) {
  const [at, setAt] = useState(0);
  useEffect(() => {
    const id = requestAnimationFrame(() => setAt(Math.max(0, Math.min(100, value))));
    return () => cancelAnimationFrame(id);
  }, [value]);
  return (
    <div className="ladder" aria-hidden>
      <div className="ladder-track">
        <span className="ladder-mark" style={{ insetInlineStart: `${at}%` }} />
      </div>
      <div className="ladder-labels">
        <span style={{ insetInlineStart: "0%", transform: "none" }}>{labels[0]}</span>
        <span style={{ insetInlineStart: "40%" }}>{labels[1]}</span>
        <span style={{ insetInlineStart: "70%" }}>{labels[2]}</span>
      </div>
    </div>
  );
}

/** A tiny trend line for the balance card. Pure SVG, no library. */
export function Sparkline({ points }: { points: number[] }) {
  if (points.length < 2) return null;
  const min = Math.min(...points);
  const max = Math.max(...points);
  const span = Math.max(1, max - min);
  const w = 300;
  const h = 34;
  const step = w / (points.length - 1);
  const xy = points.map((p, i) => [i * step, h - 4 - ((p - min) / span) * (h - 8)] as const);
  const line = xy.map(([x, y], i) => `${i === 0 ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)}`).join(" ");
  return (
    <svg className="mini-spark" viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" aria-hidden>
      <defs>
        <linearGradient id="sb-spark-grad" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor="#fff" stopOpacity=".35" />
          <stop offset="1" stopColor="#fff" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path className="fill" d={`${line} L${w} ${h} L0 ${h} Z`} />
      <path className="line" d={line} pathLength={400} />
    </svg>
  );
}

const CONFETTI = ["#0f5c59", "#b42318", "#b7822a", "#1b7d79", "#e8c36a", "#f0c2a0"];
/** A short burst when money has really moved. Hidden when the person prefers reduced motion. */
export function Confetti() {
  const pieces = useRef(
    Array.from({ length: 26 }, (_, i) => ({
      c: CONFETTI[i % CONFETTI.length],
      x: `${Math.round((Math.random() - 0.5) * 300)}px`,
      y: `${Math.round(-60 - Math.random() * 130)}px`,
      r: `${Math.round(Math.random() * 720 - 360)}deg`,
      d: `${Math.round(Math.random() * 160)}ms`,
    })),
  ).current;
  return (
    <div className="confetti" aria-hidden>
      {pieces.map((p, i) => (
        <i key={i} style={{ "--c": p.c, "--x": p.x, "--y": p.y, "--r": p.r, "--d": p.d } as CSSProperties} />
      ))}
    </div>
  );
}

export function Meter({ label, value, max, note }: { label: string; value: number; max: number; note?: string }) {
  return (
    <div className="meter">
      <div className="meter-row">
        <span>{label}</span>
        <span className="num">
          {value}/{max}
        </span>
      </div>
      <div className="meter-track" aria-hidden>
        <div className="meter-fill" style={{ width: `${Math.min(100, (value / max) * 100)}%` }} />
      </div>
      {note && <div className="note sr-only">{note}</div>}
    </div>
  );
}
