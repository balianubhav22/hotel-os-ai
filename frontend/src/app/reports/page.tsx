"use client";

import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { API_URL, apiFetch, formatINR, getToken } from "@/lib/api";

export default function ReportsPage() {
  const [days, setDays] = useState(30);
  const { data } = useQuery({
    queryKey: ["reports-overview", days],
    queryFn: () => apiFetch<any>(`/reports/overview?days=${days}`),
  });

  const downloadCsv = async () => {
    const token = getToken();
    const res = await fetch(`${API_URL}/reports/export-payments-csv`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "hotel_os_payments.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <AppShell
      title="Reports & Analytics"
      subtitle={data ? `Actual DB reporting window: ${data.date_range}` : "Loading analytics..."}
      actions={
        <div className="flex items-center gap-2">
          <select className="input-field text-xs py-1.5" value={days} onChange={(e) => setDays(Number(e.target.value))}>
            <option value={7}>Last 7 days</option>
            <option value={30}>Last 30 days</option>
            <option value={90}>Last 90 days</option>
          </select>
          <button onClick={downloadCsv} className="btn-secondary text-xs py-1.5">
            <Download className="w-3.5 h-3.5" /> Export CSV
          </button>
        </div>
      }
    >
      {data && (
        <div className="space-y-5">
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="surface-card p-4">
              <div className="text-xs text-[var(--ink-muted)]">Occupancy</div>
              <div className="text-2xl font-semibold tabular mt-1">{data.hotel.occupancy_pct}%</div>
              <div className="text-xs text-[var(--ink-muted)] mt-1 tabular">ADR {formatINR(data.hotel.adr)} · RevPAR {formatINR(data.hotel.revpar)}</div>
            </div>
            <div className="surface-card p-4">
              <div className="text-xs text-[var(--ink-muted)]">Restaurant sales</div>
              <div className="text-2xl font-semibold tabular mt-1">{formatINR(data.restaurant.total_sales)}</div>
              <div className="text-xs text-[var(--ink-muted)] mt-1 tabular">{data.restaurant.order_count} orders · AOV {formatINR(data.restaurant.avg_order_value)}</div>
            </div>
            <div className="surface-card p-4">
              <div className="text-xs text-[var(--ink-muted)]">Banquet confirmed</div>
              <div className="text-2xl font-semibold tabular mt-1">{formatINR(data.banquet.confirmed_revenue)}</div>
            </div>
            <div className="surface-card p-4">
              <div className="text-xs text-[var(--ink-muted)]">Net cashflow</div>
              <div className="text-2xl font-semibold tabular mt-1">{formatINR(data.finance.net_cashflow)}</div>
              <div className="text-xs text-[var(--ink-muted)] mt-1 tabular">Collected {formatINR(data.finance.collected_revenue)} − Exp {formatINR(data.finance.expenses)}</div>
            </div>
          </div>

          <div className="grid lg:grid-cols-2 gap-4">
            <div className="surface-card p-4">
              <h3 className="text-sm font-semibold mb-3">Best-selling menu items</h3>
              <div className="divide-y divide-[var(--border)] text-xs">
                {data.restaurant.top_items.map((it: any) => (
                  <div key={it.name} className="py-2 flex justify-between">
                    <span>{it.name} <span className="text-[var(--ink-muted)]">×{it.qty}</span></span>
                    <span className="tabular font-medium">{formatINR(it.revenue)}</span>
                  </div>
                ))}
              </div>
            </div>
            <div className="surface-card p-4 space-y-2 text-xs">
              <h3 className="text-sm font-semibold mb-2">GST Tax Summary (Issued Invoices)</h3>
              <div className="flex justify-between py-2 border-b border-[var(--border)]"><span>CGST collected</span><span className="tabular font-semibold">{formatINR(data.finance.cgst_collected)}</span></div>
              <div className="flex justify-between py-2 border-b border-[var(--border)]"><span>SGST collected</span><span className="tabular font-semibold">{formatINR(data.finance.sgst_collected)}</span></div>
              <div className="flex justify-between py-2"><span>IGST collected</span><span className="tabular font-semibold">{formatINR(data.finance.igst_collected)}</span></div>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
