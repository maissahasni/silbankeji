import type { ReactElement, SVGProps } from "react";

export type IconName =
  | "home" | "list" | "gauge" | "grid" | "send" | "qr" | "bolt" | "phone" | "target" | "coins" | "mic" | "volume" | "volumeOff" | "stop" | "settings"
  | "book" | "store" | "key" | "cpu" | "shield" | "check" | "x" | "chevron" | "link" | "user" | "users" | "sparkle"
  | "plug" | "wallet" | "arrowIn" | "arrowOut" | "receipt" | "gift" | "bank" | "cart" | "globe" | "lock" | "eye" | "play" | "refresh" | "pin";

const P: Record<IconName, ReactElement> = {
  home: <path d="M3.5 11.2 12 4l8.5 7.2M6 9.8V20h12V9.8M10 20v-5.2h4V20" />,
  list: <path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01" />,
  gauge: <><path d="M4.5 16.5a8.5 8.5 0 1 1 15 0" /><path d="m12 13 4-4.5" /><circle cx="12" cy="13.5" r="1.4" /></>,
  grid: <><rect x="4" y="4" width="6.5" height="6.5" rx="1.8" /><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.8" /><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.8" /><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.8" /></>,
  send: <path d="M7 17 17 7M9 7h8v8" />,
  qr: <><rect x="4" y="4" width="6" height="6" rx="1.2" /><rect x="14" y="4" width="6" height="6" rx="1.2" /><rect x="4" y="14" width="6" height="6" rx="1.2" /><path d="M14 14h2.5v2.5M20 14v.01M14 20h.01M17 20h3v-3" /></>,
  bolt: <path d="M13 3 5.5 13.5H11L10 21l8-11h-5.5z" />,
  phone: <><rect x="7" y="3" width="10" height="18" rx="2.4" /><path d="M11 18h2" /></>,
  target: <><circle cx="12" cy="12" r="8" /><circle cx="12" cy="12" r="4.2" /><circle cx="12" cy="12" r=".9" /></>,
  coins: <><ellipse cx="9.5" cy="8" rx="5.5" ry="3" /><path d="M4 8v4c0 1.7 2.5 3 5.5 3s5.5-1.3 5.5-3V8" /><path d="M15 11c3 0 5 1.2 5 2.8v3.4c0 1.6-2.4 2.8-5.5 2.8-2 0-3.8-.5-4.8-1.3" /></>,
  volume: <path d="M4 9.5h3.2L12 5.5v13l-4.8-4H4zM15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11" />,
  volumeOff: <path d="M4 9.5h3.2L12 5.5v13l-4.8-4H4zM16 9.5l5 5M21 9.5l-5 5" />,
  stop: <rect x="6.5" y="6.5" width="11" height="11" rx="2.2" />,
  mic: <><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3" /></>,
  settings: <><circle cx="12" cy="12" r="3" /><path d="M12 3v2.2M12 18.8V21M3 12h2.2M18.8 12H21M5.6 5.6l1.6 1.6M16.8 16.8l1.6 1.6M18.4 5.6l-1.6 1.6M7.2 16.8l-1.6 1.6" /></>,
  book: <path d="M5 4.5h9.5a3.5 3.5 0 0 1 3.5 3.5v12H8.5A3.5 3.5 0 0 1 5 16.5zM5 16.5A3.5 3.5 0 0 1 8.5 13H18" />,
  store: <><path d="M4 9.5 5.5 4h13L20 9.5M4 9.5c0 1.4 1.1 2.5 2.5 2.5S9 10.9 9 9.5c0 1.4 1.1 2.5 3 2.5s3-1.1 3-2.5c0 1.4 1.1 2.5 2.5 2.5s2.5-1.1 2.5-2.5M5.5 12v8h13v-8M10 20v-4.5h4V20" /></>,
  key: <><circle cx="8" cy="12" r="3.6" /><path d="M11.6 12H21M17 12v3M20 12v2" /></>,
  cpu: <><rect x="6" y="6" width="12" height="12" rx="2.4" /><rect x="9.5" y="9.5" width="5" height="5" rx="1" /><path d="M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3" /></>,
  shield: <path d="M12 3.5 5 6v5.5c0 4.2 2.8 7.4 7 9 4.2-1.6 7-4.8 7-9V6zM8.8 12l2.2 2.2 4.2-4.4" />,
  check: <path d="m5 12.5 4.5 4.5L19 7.5" />,
  x: <path d="M6 6l12 12M18 6 6 18" />,
  chevron: <path d="m9.5 5.5 6.5 6.5-6.5 6.5" />,
  link: <path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1" />,
  user: <><circle cx="12" cy="8.5" r="3.6" /><path d="M5 20c.6-3.6 3.3-5.5 7-5.5s6.4 1.9 7 5.5" /></>,
  users: <><circle cx="9" cy="9" r="3.2" /><path d="M3.5 19c.5-3.2 2.7-4.8 5.5-4.8s5 1.6 5.5 4.8M16 6.2a3.2 3.2 0 0 1 0 5.6M17.5 14.5c1.8.5 3 1.9 3.4 4.5" /></>,
  sparkle: <path d="M12 3.5c.7 4.2 2.8 6.3 7 7-4.2.7-6.3 2.8-7 7-.7-4.2-2.8-6.3-7-7 4.2-.7 6.3-2.8 7-7zM18.5 15.5c.3 1.6 1 2.3 2.5 2.5-1.5.3-2.2 1-2.5 2.5-.3-1.5-1-2.2-2.5-2.5 1.5-.2 2.2-.9 2.5-2.5z" />,
  plug: <path d="M9 3v5M15 3v5M6.5 8h11v3.2a5.5 5.5 0 0 1-11 0zM12 16.7V21" />,
  wallet: <><path d="M4 7.5A2.5 2.5 0 0 1 6.5 5H18v3" /><rect x="4" y="8" width="16" height="11.5" rx="2.6" /><path d="M16 13.8h.01" /></>,
  arrowIn: <path d="M17 7 7 17M7 9v8h8" />,
  arrowOut: <path d="M7 17 17 7M9 7h8v8" />,
  receipt: <path d="M6 3.5h12v17l-2.2-1.6L13.6 20.5 12 19l-1.6 1.5-2.2-1.6L6 20.5zM9 8.5h6M9 12h6" />,
  gift: <><rect x="4" y="9" width="16" height="4" rx="1" /><path d="M5.5 13v7.5h13V13M12 9v11.5M12 9c-1.5-4-5.5-4-5.5-1.5C6.5 9 9 9 12 9zM12 9c1.5-4 5.5-4 5.5-1.5C17.5 9 15 9 12 9z" /></>,
  bank: <path d="M3.5 9.5 12 4l8.5 5.5M5.5 10v8M9.8 10v8M14.2 10v8M18.5 10v8M4 20h16" />,
  cart: <path d="M3.5 4.5h2.2l2 11h10.5l1.8-7.5H7M10 20h.01M17 20h.01" />,
  globe: <><circle cx="12" cy="12" r="8.5" /><path d="M3.5 12h17M12 3.5c2.6 2.4 3.8 5.2 3.8 8.5s-1.2 6.1-3.8 8.5c-2.6-2.4-3.8-5.2-3.8-8.5S9.4 5.9 12 3.5z" /></>,
  lock: <><rect x="5.5" y="10.5" width="13" height="9.5" rx="2.4" /><path d="M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5" /></>,
  eye: <><path d="M2.8 12C4.6 8.3 8 6 12 6s7.4 2.3 9.2 6c-1.8 3.7-5.2 6-9.2 6s-7.4-2.3-9.2-6z" /><circle cx="12" cy="12" r="2.8" /></>,
  play: <path d="M8 5.5v13l10.5-6.5z" />,
  refresh: <path d="M19.5 12a7.5 7.5 0 1 1-2.4-5.5M19.5 4.5v4h-4" />,
  pin: <><path d="M12 21s6.5-5.7 6.5-11A6.5 6.5 0 0 0 5.5 10C5.5 15.3 12 21 12 21z" /><circle cx="12" cy="10" r="2.3" /></>,
};

export function Icon({ name, size = 22, ...rest }: { name: IconName; size?: number } & Omit<SVGProps<SVGSVGElement>, "name">) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden focusable="false" {...rest}>
      {P[name]}
    </svg>
  );
}

/** Eight-point star (khatem), the basis of Tunisian zellige. Used as a quiet pattern, never as noise. */
export function Khatem({ size = 64, ...rest }: { size?: number } & SVGProps<SVGSVGElement>) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden focusable="false" {...rest}>
      <path d="M32 2 38.6 17.4 54.6 11.4 48.6 27.4 62 32 48.6 36.6 54.6 52.6 38.6 46.6 32 62 25.4 46.6 9.4 52.6 15.4 36.6 2 32 15.4 27.4 9.4 11.4 25.4 17.4z" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" />
      <circle cx="32" cy="32" r="7" fill="none" stroke="currentColor" strokeWidth="1.4" />
    </svg>
  );
}
