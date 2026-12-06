import type { MascotState } from "../store";
import "./mascot.css";

type Props = { state?: MascotState; size?: number; label?: string };

/** Silbankeji: friendly man in a jebba, wearing a red chechia (shashiya) with a black tassel. */
export function Silbankeji({ state = "idle", size = 96, label = "Silbankeji" }: Props) {
  return (
    <svg className="mascot" data-state={state} width={size} height={(size * 140) / 120} viewBox="0 0 120 140" role="img" aria-label={label}>
      <title>{label}</title>
      <g className="m-body">
        <path d="M14 140c2-30 20-42 46-42s44 12 46 42z" fill="var(--sb-primary)" />
        <path d="M44 100l16 22 16-22" fill="var(--sb-surface)" stroke="var(--sb-line)" strokeWidth="1" />
        <path d="M60 122v18" stroke="#0b3f3d" strokeWidth="2" />
        <circle cx="60" cy="130" r="1.6" fill="#e8c36a" />
        <circle cx="60" cy="138" r="1.6" fill="#e8c36a" />
      </g>
      <g className="m-head">
        <rect x="52" y="86" width="16" height="16" rx="6" fill="var(--sb-skin)" />
        <circle cx="33" cy="70" r="5" fill="var(--sb-skin)" />
        <circle cx="87" cy="70" r="5" fill="var(--sb-skin)" />
        <ellipse cx="60" cy="68" rx="27" ry="29" fill="var(--sb-skin)" />
        {/* chechia: tapered felt cap, darker band, black tassel that swings */}
        <path d="M31 56l6-34c14-8 32-8 46 0l6 34c-17-6-41-6-58 0z" fill="var(--sb-accent)" />
        <path d="M31 56c17-6 41-6 58 0l-1 7c-17-6-39-6-56 0z" fill="#7d1a12" />
        <path d="M44 28c10-3 22-3 32 0" fill="none" stroke="#c9392b" strokeWidth="2" strokeLinecap="round" opacity=".7" />
        <g className="m-tassel">
          <path d="M60 17c8-2 16 2 20 10" fill="none" stroke="#1b1612" strokeWidth="2" strokeLinecap="round" />
          <path d="M79 26l4 12M79 26l-1 13M79 26l8 9" stroke="#1b1612" strokeWidth="2.4" strokeLinecap="round" />
          <circle cx="60" cy="17" r="2.6" fill="#1b1612" />
        </g>
        <g className="m-brows" stroke="#2b2118" strokeWidth="2.4" strokeLinecap="round" fill="none">
          <path className="brow-l" d="M42 60q6-3 12 0" />
          <path className="brow-r" d="M66 60q6-3 12 0" />
        </g>
        <g className="m-eyes">
          <ellipse className="eye eye-l" cx="48" cy="69" rx="3.2" ry="3.8" fill="#2b2118" />
          <ellipse className="eye eye-r" cx="72" cy="69" rx="3.2" ry="3.8" fill="#2b2118" />
          <path className="eye-happy" d="M44 70q4-5 8 0M68 70q4-5 8 0" fill="none" stroke="#2b2118" strokeWidth="2.4" strokeLinecap="round" />
        </g>
        <circle className="blush" cx="42" cy="79" r="4.5" fill="#e98c7b" />
        <circle className="blush" cx="78" cy="79" r="4.5" fill="#e98c7b" />
        <path d="M46 83c5-4 9-3 14-1 5-2 9-3 14 1-3 3-8 4-14 2-6 2-11 1-14-2z" fill="#2b2118" />
        <path className="mouth mouth-smile" d="M52 90q8 5 16 0" fill="none" stroke="#7a2a1e" strokeWidth="2.2" strokeLinecap="round" />
        <ellipse className="mouth mouth-open" cx="60" cy="92" rx="5" ry="4" fill="#7a2a1e" />
        <path className="mouth mouth-flat" d="M53 92q7-2 14 0" fill="none" stroke="#7a2a1e" strokeWidth="2.2" strokeLinecap="round" />
      </g>
      <g className="m-rings" fill="none" stroke="var(--sb-primary)" strokeWidth="2" strokeLinecap="round">
        <path d="M2 64q-6 8 0 16" />
        <path d="M-5 58q-12 14 0 28" />
        <path d="M118 64q6 8 0 16" />
        <path d="M125 58q12 14 0 28" />
      </g>
      <g className="m-dots" fill="var(--sb-primary)">
        <circle cx="98" cy="30" r="3" />
        <circle cx="108" cy="22" r="3.6" />
        <circle cx="119" cy="12" r="4.2" />
      </g>
      <g className="m-alert">
        <circle cx="100" cy="26" r="13" fill="var(--sb-accent)" />
        <path d="M100 18v9" stroke="#fff" strokeWidth="3.2" strokeLinecap="round" />
        <circle cx="100" cy="33" r="1.9" fill="#fff" />
      </g>
    </svg>
  );
}
