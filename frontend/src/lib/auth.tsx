"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { apiFetch, clearToken, getToken, setToken, WS_URL } from "./api";
import { Lang, TRANSLATIONS } from "./i18n";

export interface AuthUser {
  id: string;
  employee_code: string;
  full_name: string;
  email: string;
  username: string;
  department: string;
  roles: string[];
  permissions: string[];
}

interface AppContextValue {
  user: AuthUser | null;
  loading: boolean;
  login: (username: string, password: string) => Promise<AuthUser>;
  logout: () => Promise<void>;
  hasPerm: (perm: string) => boolean;
  theme: "light" | "dark";
  toggleTheme: () => void;
  lang: Lang;
  setLang: (l: Lang) => void;
  t: (key: string) => string;
  wsConnected: boolean;
  lastWsEvent: { event: string; data: any; ts: number } | null;
}

const AppContext = createContext<AppContextValue | null>(null);

export function AppProviders({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: { queries: { staleTime: 5000, retry: 1 } },
      })
  );
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [lang, setLangState] = useState<Lang>("en");
  const [wsConnected, setWsConnected] = useState(false);
  const [lastWsEvent, setLastWsEvent] = useState<{ event: string; data: any; ts: number } | null>(null);

  useEffect(() => {
    const savedTheme = localStorage.getItem("hotel_os_theme");
    if (savedTheme === "dark") {
      setTheme("dark");
      document.documentElement.classList.add("dark");
    }
    const savedLang = localStorage.getItem("hotel_os_lang") as Lang | null;
    if (savedLang && ["en", "hi", "pa"].includes(savedLang)) {
      setLangState(savedLang);
    }
  }, []);

  useEffect(() => {
    const tok = getToken();
    if (!tok) {
      setLoading(false);
      return;
    }
    apiFetch<AuthUser>("/auth/me")
      .then((u) => setUser(u))
      .catch(() => {
        clearToken();
        setUser(null);
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!user) return;
    let ws: WebSocket | null = null;
    let closed = false;
    try {
      ws = new WebSocket(`${WS_URL}/global`);
      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => setWsConnected(false);
      ws.onmessage = (ev) => {
        try {
          const parsed = JSON.parse(ev.data);
          if (parsed?.event && parsed.event !== "connected" && parsed.event !== "pong") {
            setLastWsEvent({ event: parsed.event, data: parsed.data, ts: Date.now() });
            queryClient.invalidateQueries();
          }
        } catch {
          /* ignore */
        }
      };
    } catch {
      setWsConnected(false);
    }
    return () => {
      closed = true;
      if (ws && !closed) ws.close();
      else ws?.close();
    };
  }, [user, queryClient]);

  const login = async (username: string, password: string) => {
    const res = await apiFetch<{ access_token: string; user: AuthUser }>("/auth/login/json", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
    setToken(res.access_token);
    setUser(res.user);
    return res.user;
  };

  const logout = async () => {
    try {
      await apiFetch("/auth/logout", { method: "POST" });
    } catch {
      /* ignore */
    }
    clearToken();
    setUser(null);
    queryClient.clear();
  };

  const hasPerm = (perm: string) => {
    if (!user) return false;
    return user.permissions.includes("*") || user.permissions.includes(perm);
  };

  const toggleTheme = () => {
    const next = theme === "light" ? "dark" : "light";
    setTheme(next);
    localStorage.setItem("hotel_os_theme", next);
    document.documentElement.classList.toggle("dark", next === "dark");
  };

  const setLang = (l: Lang) => {
    setLangState(l);
    localStorage.setItem("hotel_os_lang", l);
  };

  const t = (key: string) => TRANSLATIONS[lang]?.[key] || TRANSLATIONS.en[key] || key;

  return (
    <QueryClientProvider client={queryClient}>
      <AppContext.Provider
        value={{
          user,
          loading,
          login,
          logout,
          hasPerm,
          theme,
          toggleTheme,
          lang,
          setLang,
          t,
          wsConnected,
          lastWsEvent,
        }}
      >
        {children}
      </AppContext.Provider>
    </QueryClientProvider>
  );
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside AppProviders");
  return ctx;
}
