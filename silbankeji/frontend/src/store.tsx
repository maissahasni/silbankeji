import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, getPersona, onAuthLost, setPersona, type Json } from "./api";
import type { Locale } from "./i18n";

export type Profile = {
  id: string;
  name: string;
  role: string;
  status: string;
  isMinor: boolean;
  locale: Locale;
  mode: "live" | "sandbox";
  balanceMillimes: number;
  nudgesMuted: boolean;
  premium: boolean;
  score: number;
  creditEligible: boolean;
  merchant: { tradeName: string; publicCode: string; qrPayload: string } | null;
  keychain: { code: string; status: string } | null;
  pending: Json[];
  activation: string;
  tillMillimes: number | null;
};

export type Reaction = { id: string; signal: string; avatarState: string; message: string; trigger: string };
export type MascotState = "idle" | "listening" | "thinking" | "speaking" | "happy" | "concerned" | "alert";

type Ctx = {
  profile: Profile | null;
  locale: Locale;
  setLocale: (l: Locale) => void;
  refresh: () => Promise<void>;
  signIn: (id: string) => void;
  signOut: () => void;
  reaction: Reaction | null;
  pushReactions: (items: Reaction[]) => void;
  dismissReaction: () => void;
  mascot: MascotState;
  setMascot: (s: MascotState) => void;
  version: number;
};

const AppContext = createContext<Ctx | null>(null);

export function AppProvider({ children }: { children: ReactNode }) {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [locale, setLocaleState] = useState<Locale>((localStorage.getItem("sb.locale") as Locale) || "arabizi");
  const [reaction, setReaction] = useState<Reaction | null>(null);
  const [mascot, setMascot] = useState<MascotState>("idle");
  const [version, setVersion] = useState(0);
  const queue = useRef<Reaction[]>([]);

  const refresh = useCallback(async () => {
    if (!getPersona()) return;
    try {
      const me = await api<Profile>("/me");
      setProfile(me);
      setVersion((v) => v + 1);
    } catch {
      /* 401 handled by onAuthLost */
    }
  }, []);

  const signOut = useCallback(() => {
    setPersona(null);
    setProfile(null);
    setReaction(null);
  }, []);

  const signIn = useCallback(
    (id: string) => {
      setPersona(id);
      void refresh().then(() => {
        void api<Json>("/events", { body: { kind: "app_open", value: 0 } })
          .then((r) => pushReactions(r.reactions ?? []))
          .catch(() => undefined);
      });
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [refresh],
  );

  useEffect(() => {
    onAuthLost(signOut);
    if (getPersona()) void refresh();
  }, [refresh, signOut]);

  useEffect(() => {
    if (profile && profile.locale !== locale) {
      void api("/me", { method: "PATCH", body: { locale } }).catch(() => undefined);
    }
  }, [locale, profile]);

  const setLocale = (l: Locale) => {
    localStorage.setItem("sb.locale", l);
    setLocaleState(l);
  };

  const next = () => {
    const item = queue.current.shift() ?? null;
    setReaction(item);
    if (item) setMascot(item.avatarState as MascotState);
    else setMascot("idle");
  };
  const pushReactions = (items: Reaction[]) => {
    if (!items.length) return;
    queue.current.push(...items);
    if (!reaction) next();
  };

  useEffect(() => {
    document.documentElement.dir = locale === "ar" ? "rtl" : "ltr";
    document.documentElement.lang = locale === "ar" ? "ar-TN" : "fr-TN";
  }, [locale]);

  const value = useMemo<Ctx>(
    () => ({ profile, locale, setLocale, refresh, signIn, signOut, reaction, pushReactions, dismissReaction: next, mascot, setMascot, version }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [profile, locale, reaction, mascot, version],
  );
  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp(): Ctx {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("AppProvider missing");
  return ctx;
}
