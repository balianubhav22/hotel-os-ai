"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertTriangle,
  Bot,
  ChefHat,
  PartyPopper,
  Sparkles,
  Wrench,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch, formatINR, ROOM_STATUS_META } from "@/lib/api";
import { useApp } from "@/lib/auth";

export default function DashboardPage() {
  const { t } = useApp();
  const [period, setPeriod] = useState<"today" | "week" | "month">("week");

  const { data, isLoading, error } = useQuery({
    queryKey: ["dashboard-summary", period],
    queryFn: () => apiFetch<any>(`/dashboard/summary?period=${period}`),
  });

  return (
    <AppShell
      title={t("dashboard")}
      subtitle={data ? `Live property overview · ${data.date_range}` : "Loading live database metrics..."}
      actions={
        <div className="flex items-center gap-1 border border-[var(--border)] rounded-lg p-0.5 bg-[var(--surface)]">
          {(["today", "week", "month"] as const).map((p) => (
            <button
              key={p}
              onClick={() => setPeriod(p)}
              className={`px-2.5 py-1 text-xs rounded-md capitalize transition-colors ${
                period === p
                  ? "bg-[#121A26] text-white dark:bg-[#D9A14A] dark:text-[#101620] font-medium"
                  : "text-[var(--ink-muted)] hover:text-[var(--ink)]"
              }`}
            >
              {p}
            </button>
          ))}
        </div>
      }
    >
      {error && (
        <div className="surface-card p-4 border-rose-300 text-sm text-rose-700">
          Failed to load dashboard data: {(error as Error).message}
        </div>
      )}

      {isLoading || !data ? (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="surface-card h-24 animate-pulse" />
          ))}
        </div>
      ) : (
        <div className="space-y-5">
          {/* Primary Operational Strip */}
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
            <div className="surface-card p-3.5">
              <div className="text-xs text-[var(--ink-muted)]">Occupancy</div>
              <div className="text-xl font-semibold tabular mt-1">{data.kpis.occupancy_pct}%</div>
              <div className="text-[11px] text-[var(--ink-muted)] mt-0.5 tabular">
                {data.rooms.occupied}/{data.rooms.total} occupied
              </div>
            </div>
            <div className="surface-card p-3.5">
              <div className="text-xs text-[var(--ink-muted)]">Collected revenue</div>
              <div className="text-xl font-semibold tabular mt-1">{formatINR(data.kpis.revenue_collected)}</div>
              <div className="text-[11px] text-[var(--ink-muted)] mt-0.5">Verified payments</div>
            </div>
            <div className="surface-card p-3.5">
              <div className="text-xs text-[var(--ink-muted)]">Restaurant sales</div>
              <div className="text-xl font-semibold tabular mt-1">{formatINR(data.kpis.restaurant_sales)}</div>
              <div className="text-[11px] text-[var(--ink-muted)] mt-0.5 tabular">
                {data.kpis.restaurant_orders} orders · {data.kpis.active_kds_orders} in kitchen
              </div>
            </div>
            <div className="surface-card p-3.5">
              <div className="text-xs text-[var(--ink-muted)]">Banquet pipeline</div>
              <div className="text-xl font-semibold tabular mt-1">{formatINR(data.kpis.banquet_pipeline_value)}</div>
              <div className="text-[11px] text-[var(--ink-muted)] mt-0.5 tabular">
                {data.kpis.banquet_bookings} booked · {data.kpis.banquet_enquiries_open} leads
              </div>
            </div>
            <div className="surface-card p-3.5">
              <div className="text-xs text-[var(--ink-muted)]">Outstanding folios</div>
              <div className="text-xl font-semibold tabular mt-1 text-amber-700 dark:text-amber-400">
                {formatINR(data.kpis.outstanding_payments)}
              </div>
              <div className="text-[11px] text-[var(--ink-muted)] mt-0.5">Open room dues</div>
            </div>
            <div className="surface-card p-3.5">
              <div className="text-xs text-[var(--ink-muted)]">Expenses</div>
              <div className="text-xl font-semibold tabular mt-1">{formatINR(data.kpis.expenses)}</div>
              <div className="text-[11px] text-[var(--ink-muted)] mt-0.5">Selected period</div>
            </div>
          </div>

          {/* Live Room Status Matrix (Signature Property View) */}
          <section className="surface-card p-4 lg:p-5">
            <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
              <div>
                <h2 className="text-sm font-semibold">{t("live_room_matrix")}</h2>
                <p className="text-xs text-[var(--ink-muted)] mt-0.5 tabular">
                  {data.rooms.available} available · {data.rooms.occupied} occupied · {data.rooms.reserved} reserved · {data.rooms.dirty + data.rooms.cleaning} turnover · {data.rooms.maintenance} maintenance
                </p>
              </div>
              <Link href="/rooms" className="text-xs font-medium text-[#C68B2E] hover:underline">
                Manage rooms
              </Link>
            </div>
            <div className="grid grid-cols-3 sm:grid-cols-6 lg:grid-cols-9 gap-2">
              {data.room_grid.map((rm: any) => {
                const meta = ROOM_STATUS_META[rm.status] || ROOM_STATUS_META.available;
                return (
                  <Link
                    key={rm.id}
                    href="/rooms"
                    className={`border rounded-lg p-2.5 transition-colors hover:opacity-90 ${meta.bg}`}
                  >
                    <div className="flex items-center justify-between">
                      <span className={`font-semibold text-sm tabular ${meta.text}`}>{rm.room_number}</span>
                      <span className={`w-2 h-2 rounded-full ${meta.dot}`} />
                    </div>
                    <div className="text-[11px] text-[var(--ink-muted)] truncate mt-0.5">{meta.label}</div>
                    <div className="text-[10px] text-[var(--ink-muted)] truncate tabular">{formatINR(rm.base_rate)}</div>
                  </Link>
                );
              })}
            </div>
          </section>

          {/* Charts + AI Insights */}
          <div className="grid lg:grid-cols-12 gap-4">
            <div className="lg:col-span-5 surface-card p-4">
              <h3 className="text-sm font-semibold mb-1">Revenue vs expenses (7 days)</h3>
              <p className="text-xs text-[var(--ink-muted)] mb-3">Verified INR collections & recorded expenses</p>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.chart_series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e6ed" opacity={0.4} />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} width={48} />
                    <Tooltip formatter={(v: any) => formatINR(v)} />
                    <Bar dataKey="revenue" name="Collected" fill="#1D5EA8" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="restaurant" name="Restaurant" fill="#C68B2E" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="expenses" name="Expenses" fill="#B43C2E" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="lg:col-span-4 surface-card p-4">
              <h3 className="text-sm font-semibold mb-1">Occupancy trend (%)</h3>
              <p className="text-xs text-[var(--ink-muted)] mb-3">Derived from active DB reservations</p>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={data.chart_series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e6ed" opacity={0.4} />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} width={36} />
                    <Tooltip formatter={(v: any) => `${v}%`} />
                    <Area
                      type="monotone"
                      dataKey="occupancy"
                      name="Occupancy"
                      stroke="#0F7A5A"
                      fill="#0F7A5A"
                      fillOpacity={0.18}
                      strokeWidth={2}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="lg:col-span-3 surface-card p-4 flex flex-col justify-between gap-3">
              <div>
                <div className="flex items-center gap-2 mb-3">
                  <Bot className="w-4 h-4 text-[#C68B2E]" />
                  <h3 className="text-sm font-semibold">Live operational insights</h3>
                </div>
                <ul className="space-y-2.5 text-xs leading-relaxed text-[var(--ink-muted)]">
                  {data.ai_insights.map((line: string, idx: number) => (
                    <li key={idx} className="p-2.5 rounded-lg bg-[var(--surface-muted)] text-[var(--ink)]">
                      {line}
                    </li>
                  ))}
                </ul>
              </div>
              <Link href="/ai" className="btn-primary w-full text-xs">
                <Bot className="w-3.5 h-3.5" /> {t("ask_ai")}
              </Link>
            </div>
          </div>

          {/* Action Queues & Live Feeds */}
          <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="surface-card p-4 space-y-2.5">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold">{t("todays_arrivals")}</h3>
                <span className="text-xs tabular text-[var(--ink-muted)]">{data.kpis.arrivals_today}</span>
              </div>
              {data.arrivals_list.length === 0 ? (
                <p className="text-xs text-[var(--ink-muted)]">No arrivals scheduled today.</p>
              ) : (
                data.arrivals_list.map((a: any) => (
                  <Link key={a.id} href="/reception" className="block p-2 rounded-lg border border-[var(--border)] hover:bg-[var(--surface-muted)] text-xs">
                    <div className="font-medium flex justify-between">
                      <span>{a.guest_name}</span>
                      <span className="tabular text-[#C68B2E]">Rm {a.rooms.join(", ")}</span>
                    </div>
                    <div className="text-[var(--ink-muted)] mt-0.5">{a.reservation_number} · {a.status}</div>
                  </Link>
                ))
              )}
            </div>

            <div className="surface-card p-4 space-y-2.5">
              <h3 className="text-sm font-semibold">Department queues</h3>
              <div className="space-y-2 text-xs">
                <Link href="/housekeeping" className="flex items-center justify-between p-2 rounded-lg bg-[var(--surface-muted)] hover:opacity-90">
                  <span className="flex items-center gap-2"><Sparkles className="w-3.5 h-3.5 text-sky-600" /> Housekeeping tasks</span>
                  <span className="font-semibold tabular">{data.kpis.pending_housekeeping}</span>
                </Link>
                <Link href="/kitchen" className="flex items-center justify-between p-2 rounded-lg bg-[var(--surface-muted)] hover:opacity-90">
                  <span className="flex items-center gap-2"><ChefHat className="w-3.5 h-3.5 text-amber-600" /> Active KOT tickets</span>
                  <span className="font-semibold tabular">{data.kpis.active_kds_orders}</span>
                </Link>
                <Link href="/maintenance" className="flex items-center justify-between p-2 rounded-lg bg-[var(--surface-muted)] hover:opacity-90">
                  <span className="flex items-center gap-2"><Wrench className="w-3.5 h-3.5 text-orange-600" /> Open maintenance</span>
                  <span className="font-semibold tabular">{data.kpis.open_maintenance}</span>
                </Link>
                <Link href="/inventory" className="flex items-center justify-between p-2 rounded-lg bg-[var(--surface-muted)] hover:opacity-90">
                  <span className="flex items-center gap-2"><AlertTriangle className="w-3.5 h-3.5 text-rose-600" /> Low-stock alerts</span>
                  <span className="font-semibold tabular text-rose-600">{data.kpis.low_stock_alerts}</span>
                </Link>
              </div>
            </div>

            <div className="surface-card p-4 space-y-2.5">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold">Upcoming events</h3>
                <PartyPopper className="w-3.5 h-3.5 text-[#C68B2E]" />
              </div>
              {data.upcoming_events.length === 0 ? (
                <p className="text-xs text-[var(--ink-muted)]">No upcoming events.</p>
              ) : (
                data.upcoming_events.map((e: any) => (
                  <Link key={e.id} href="/banquet" className="block p-2 rounded-lg border border-[var(--border)] hover:bg-[var(--surface-muted)] text-xs">
                    <div className="font-medium truncate">{e.event_type} — {e.client_name}</div>
                    <div className="text-[var(--ink-muted)] flex justify-between mt-0.5 tabular">
                      <span>{e.event_date} ({e.time_slot})</span>
                      <span>{formatINR(e.grand_total)}</span>
                    </div>
                  </Link>
                ))
              )}
            </div>

            <div className="surface-card p-4 space-y-2.5">
              <h3 className="text-sm font-semibold">Recent payments</h3>
              {data.recent_transactions.length === 0 ? (
                <p className="text-xs text-[var(--ink-muted)]">No payments recorded yet.</p>
              ) : (
                data.recent_transactions.slice(0, 4).map((p: any) => (
                  <div key={p.id} className="flex items-center justify-between text-xs border-b last:border-b-0 border-[var(--border)] pb-2 last:pb-0">
                    <div>
                      <div className="font-medium">{p.payment_number}</div>
                      <div className="text-[11px] text-[var(--ink-muted)] uppercase">{p.method} · {p.reference_type}</div>
                    </div>
                    <span className="font-semibold tabular text-emerald-700 dark:text-emerald-400">
                      {formatINR(p.amount)}
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
