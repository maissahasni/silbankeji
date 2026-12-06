import { useCallback, useEffect, useState } from "react";
import { prototypeLabel } from "./brand";
import { Icon, type IconName } from "./components/icons";
import { tr } from "./i18n";
import { Silbankeji } from "./mascot/Silbankeji";
import { AgentPortal } from "./screens/AgentPortal";
import { Activity } from "./screens/Activity";
import { Chat } from "./screens/Chat";
import { Dashboards } from "./screens/Dashboards";
import { Home } from "./screens/Home";
import { More } from "./screens/More";
import { Picker } from "./screens/Picker";
import { Score } from "./screens/Score";
import { AppProvider, useApp } from "./store";

type Tab = "home" | "activity" | "chat" | "score" | "more";

function Shell() {
  const { profile, locale, mascot, reaction, dismissReaction } = useApp();
  const [tab, setTab] = useState<Tab>("home");
  const [seed, setSeed] = useState<string | undefined>();
  const [moreKey, setMoreKey] = useState(0);
  const ask = useCallback((text: string) => {
    setSeed(text);
    setTab("chat");
  }, []);
  useEffect(() => {
    if (!profile) setTab("home");
  }, [profile]);
  // Friendly reactions fade away on their own. Risk and gaming warnings stay until the person closes them.
  useEffect(() => {
    if (!reaction || reaction.signal === "risk" || reaction.signal === "gaming") return;
    const id = window.setTimeout(dismissReaction, 14000);
    return () => window.clearTimeout(id);
  }, [reaction]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!profile) return <Picker />;
  const dashboardRole = profile.role === "advertiser" || profile.role === "ops";
  const tabs: { id: Tab; label: string; icon: IconName }[] = dashboardRole
    ? [
        { id: "home", label: tr("dashboards", locale), icon: "grid" },
        { id: "more", label: tr("more", locale), icon: "settings" },
      ]
    : [
        { id: "home", label: tr("home", locale), icon: "home" },
        { id: "activity", label: tr("activity", locale), icon: "list" },
        { id: "chat", label: "Silbankeji", icon: "sparkle" },
        { id: "score", label: tr("score", locale), icon: "gauge" },
        { id: "more", label: tr("more", locale), icon: "settings" },
      ];

  return (
    <div className="app">
      <header className="topbar">
        <Silbankeji state={mascot} size={40} />
        <span className="brand">Silbankeji</span>
        <span className="chip">{prototypeLabel}</span>
        {profile.mode === "sandbox" && <span className="chip chip-practice">{tr("practice", locale)}</span>}
      </header>
      {reaction && tab !== "home" && (
        <div className={`reaction ${reaction.signal}`} role="status">
          <p>{reaction.message}</p>
          <button className="ghost small" onClick={dismissReaction}>{tr("close", locale)}</button>
        </div>
      )}
      <main className="content">
        {tab === "home" && (dashboardRole ? <Dashboards /> : profile.role === "cash_agent" ? <AgentPortal /> : <Home ask={ask} goScore={() => setTab("score")} />)}
        {tab === "activity" && <Activity />}
        {tab === "chat" && <Chat seed={seed} onSeedUsed={() => setSeed(undefined)} />}
        {tab === "score" && <Score />}
        {tab === "more" && <More key={moreKey} />}
      </main>
      <nav className="tabbar" aria-label="Navigation">
        {tabs.map((t) => (
          <button key={t.id} className={`tab ${tab === t.id ? "on" : ""} ${t.id === "chat" ? "tab-agent" : ""}`} aria-current={tab === t.id ? "page" : undefined} onClick={() => { if (t.id === tab && t.id === "more") setMoreKey((k) => k + 1); setTab(t.id); }} data-testid={`tab-${t.id}`}>
            {t.id === "chat" ? <Silbankeji state={tab === "chat" ? "happy" : "idle"} size={38} /> : <Icon name={t.icon} size={22} />}
            <span>{t.label}</span>
          </button>
        ))}
      </nav>
    </div>
  );
}

export function App() {
  return (
    <AppProvider>
      <Shell />
    </AppProvider>
  );
}
