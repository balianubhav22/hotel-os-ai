"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BarChart3,
  BedDouble,
  Bell,
  Bot,
  CalendarDays,
  ChefHat,
  ConciergeBell,
  Globe,
  Hotel,
  LogOut,
  Menu,
  Moon,
  Package,
  PartyPopper,
  QrCode,
  ReceiptIndianRupee,
  Settings,
  Sparkles,
  Sun,
  UserCheck,
  Users,
  UtensilsCrossed,
  Wrench,
  X,
} from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/lib/auth";
import type { Lang } from "@/lib/i18n";

interface NavItem {
  href: string;
  key: string;
  icon: React.ComponentType<{ className?: string }>;
  perm?: string;
}

interface NavGroup {
  labelKey: string;
  items: NavItem[];
}

const NAV_GROUPS: NavGroup[] = [
  {
    labelKey: "overview",
    items: [
      { href: "/dashboard", key: "dashboard", icon: Hotel, perm: "dashboard.view" },
      { href: "/ai", key: "ai_assistant", icon: Bot, perm: "ai.use" },
    ],
  },
  {
    labelKey: "hotel",
    items: [
      { href: "/rooms", key: "rooms", icon: BedDouble, perm: "rooms.view" },
      { href: "/reservations", key: "reservations", icon: CalendarDays, perm: "reservations.view" },
      { href: "/reception", key: "reception", icon: ConciergeBell, perm: "reception.operate" },
      { href: "/guests", key: "guests", icon: Users, perm: "guests.view" },
      { href: "/housekeeping", key: "housekeeping", icon: Sparkles, perm: "housekeeping.view" },
      { href: "/maintenance", key: "maintenance", icon: Wrench, perm: "maintenance.view" },
    ],
  },
  {
    labelKey: "restaurant",
    items: [
      { href: "/pos", key: "pos", icon: UtensilsCrossed, perm: "pos.operate" },
      { href: "/kitchen", key: "kitchen", icon: ChefHat, perm: "kds.operate" },
      { href: "/inventory", key: "inventory", icon: Package, perm: "inventory.view" },
    ],
  },
  {
    labelKey: "business",
    items: [
      { href: "/banquet", key: "banquet", icon: PartyPopper, perm: "banquet.view" },
      { href: "/finance", key: "finance", icon: ReceiptIndianRupee, perm: "finance.view" },
      { href: "/reports", key: "reports", icon: BarChart3, perm: "reports.view" },
      { href: "/staff", key: "staff", icon: UserCheck, perm: "staff.view" },
    ],
  },
  {
    labelKey: "configuration",
    items: [
      { href: "/qr", key: "qr_portal", icon: QrCode, perm: "rooms.view" },
      { href: "/settings", key: "settings", icon: Settings, perm: "settings.manage" },
    ],
  },
];

export function AppShell({
  title,
  subtitle,
  actions,
  children,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, loading, logout, hasPerm, theme, toggleTheme, lang, setLang, t, wsConnected } = useApp();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);

  const { data: notifs = [], refetch: refetchNotifs } = useQuery({
    queryKey: ["notifications"],
    queryFn: () => apiFetch<any[]>("/dashboard/notifications"),
    enabled: !!user,
    refetchInterval: 20000,
  });

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center text-sm text-[var(--ink-muted)]">
        Loading Hotel OS AI...
      </div>
    );
  }

  if (!user) {
    router.replace("/login");
    return null;
  }

  const unread = notifs.filter((n) => !n.is_read).length;

  const markAllRead = async () => {
    await apiFetch("/dashboard/notifications/read-all", { method: "POST" });
    refetchNotifs();
  };

  return (
    <div className="min-h-screen flex bg-[var(--bg)] text-[var(--ink)]">
      {/* Mobile backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/40 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Persistent Hotelier Sidebar */}
      <aside
        className={`fixed lg:sticky top-0 left-0 z-40 h-screen w-60 shrink-0 bg-[#121A26] text-slate-200 flex flex-col transition-transform duration-200 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        }`}
      >
        <div className="h-16 px-4 flex items-center justify-between border-b border-white/10">
          <Link href="/dashboard" className="flex items-center gap-2.5">
            <span className="w-8 h-8 rounded-lg bg-[#C68B2E] text-[#101620] font-bold flex items-center justify-center text-sm">
              H
            </span>
            <div className="leading-tight">
              <div className="font-semibold text-white text-sm tracking-tight">Hotel OS AI</div>
              <div className="text-[11px] text-slate-400">Surya Heritage · INR</div>
            </div>
          </Link>
          <button
            className="lg:hidden text-slate-400 hover:text-white"
            onClick={() => setSidebarOpen(false)}
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto py-3 px-2.5 space-y-4">
          {NAV_GROUPS.map((group) => {
            const visible = group.items.filter((it) => !it.perm || hasPerm(it.perm));
            if (visible.length === 0) return null;
            return (
              <div key={group.labelKey}>
                <div className="px-2.5 mb-1.5 text-[11px] font-medium text-slate-400">
                  {t(group.labelKey)}
                </div>
                <div className="space-y-0.5">
                  {visible.map((item) => {
                    const active = pathname === item.href || pathname.startsWith(item.href + "/");
                    const Icon = item.icon;
                    return (
                      <Link
                        key={item.href}
                        href={item.href}
                        onClick={() => setSidebarOpen(false)}
                        className={`flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-[13px] transition-colors ${
                          active
                            ? "bg-white/10 text-white font-medium border-l-2 border-[#C68B2E]"
                            : "text-slate-300 hover:bg-white/5 hover:text-white"
                        }`}
                      >
                        <Icon className={`w-4 h-4 shrink-0 ${active ? "text-[#D9A14A]" : "text-slate-400"}`} />
                        <span className="truncate">{t(item.key)}</span>
                      </Link>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </nav>

        <div className="p-3 border-t border-white/10 space-y-2">
          <div className="flex items-center justify-between px-2 py-1 text-xs">
            <div className="truncate">
              <div className="text-white font-medium truncate">{user.full_name}</div>
              <div className="text-slate-400 text-[11px] truncate">{user.roles.join(", ")}</div>
            </div>
          </div>
          <button
            onClick={async () => {
              await logout();
              router.replace("/login");
            }}
            className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-xs text-slate-300 hover:bg-white/10 hover:text-white"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span>{t("sign_out")}</span>
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-16 sticky top-0 z-20 bg-[var(--surface)] border-b border-[var(--border)] px-4 lg:px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setSidebarOpen(true)}
              className="lg:hidden p-1.5 rounded-lg border border-[var(--border)]"
            >
              <Menu className="w-4 h-4" />
            </button>
            <div className="min-w-0">
              <h1 className="text-base lg:text-lg font-semibold truncate leading-tight">{title}</h1>
              {subtitle && (
                <p className="text-xs text-[var(--ink-muted)] truncate">{subtitle}</p>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {actions}

            <div
              className="hidden sm:flex items-center gap-1.5 text-[11px] px-2 py-1 rounded-full border border-[var(--border)] text-[var(--ink-muted)]"
              title="Real-time WebSocket status"
            >
              <span className={`w-1.5 h-1.5 rounded-full ${wsConnected ? "bg-emerald-500" : "bg-amber-500"}`} />
              {wsConnected ? "Live" : "Polling"}
            </div>

            <div className="hidden md:flex items-center gap-1 border border-[var(--border)] rounded-lg px-2 py-1">
              <Globe className="w-3.5 h-3.5 text-[var(--ink-muted)]" />
              <select
                value={lang}
                onChange={(e) => setLang(e.target.value as Lang)}
                className="bg-transparent text-xs outline-none cursor-pointer"
                aria-label="Select language"
              >
                <option value="en">EN</option>
                <option value="hi">हिंदी</option>
                <option value="pa">ਪੰਜਾਬੀ</option>
              </select>
            </div>

            <button
              onClick={toggleTheme}
              className="p-2 rounded-lg border border-[var(--border)] hover:bg-[var(--surface-muted)]"
              title="Toggle light/dark theme"
            >
              {theme === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>

            <div className="relative">
              <button
                onClick={() => setNotifOpen(!notifOpen)}
                className="p-2 rounded-lg border border-[var(--border)] hover:bg-[var(--surface-muted)] relative"
                title={t("notifications")}
              >
                <Bell className="w-4 h-4" />
                {unread > 0 && (
                  <span className="absolute -top-1 -right-1 bg-rose-600 text-white text-[10px] rounded-full w-4 h-4 flex items-center justify-center tabular">
                    {unread > 9 ? "9+" : unread}
                  </span>
                )}
              </button>
              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 surface-card shadow-lg z-50 overflow-hidden">
                  <div className="px-3 py-2 border-b border-[var(--border)] flex items-center justify-between">
                    <span className="text-xs font-semibold">{t("notifications")}</span>
                    <button onClick={markAllRead} className="text-[11px] text-[#C68B2E] hover:underline">
                      Mark all read
                    </button>
                  </div>
                  <div className="max-h-80 overflow-y-auto divide-y divide-[var(--border)]">
                    {notifs.length === 0 ? (
                      <div className="p-4 text-xs text-[var(--ink-muted)] text-center">No notifications yet.</div>
                    ) : (
                      notifs.slice(0, 12).map((n) => (
                        <div key={n.id} className={`p-3 text-xs ${n.is_read ? "opacity-65" : ""}`}>
                          <div className="font-medium">{n.title}</div>
                          <div className="text-[var(--ink-muted)] mt-0.5">{n.message}</div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6 max-w-[1440px] w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
