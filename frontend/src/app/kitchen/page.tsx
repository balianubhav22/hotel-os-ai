"use client";

import React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChefHat, Clock } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

const NEXT_STATUS: Record<string, string> = {
  new: "accepted",
  accepted: "preparing",
  preparing: "ready",
  ready: "served",
};

const COL_STYLES: Record<string, string> = {
  new: "border-rose-300 bg-rose-50/70 dark:bg-rose-950/30 dark:border-rose-800",
  accepted: "border-amber-300 bg-amber-50/70 dark:bg-amber-950/30 dark:border-amber-800",
  preparing: "border-blue-300 bg-blue-50/70 dark:bg-blue-950/30 dark:border-blue-800",
  ready: "border-emerald-300 bg-emerald-50/70 dark:bg-emerald-950/30 dark:border-emerald-800",
};

export default function KitchenDisplayPage() {
  const qc = useQueryClient();
  const { data: orders = [] } = useQuery({
    queryKey: ["kds-orders"],
    queryFn: () => apiFetch<any[]>("/restaurant/orders?kds_active=true"),
    refetchInterval: 5000,
  });

  const advanceMut = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      apiFetch(`/restaurant/orders/${id}/status`, { method: "PATCH", body: JSON.stringify({ status }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["kds-orders"] }),
  });

  return (
    <AppShell title="Kitchen Display System (KDS)" subtitle="Real-time WebSocket queue synchronized with Restaurant POS & QR Table orders">
      {orders.length === 0 ? (
        <div className="surface-card p-14 text-center text-[var(--ink-muted)]">
          <ChefHat className="w-10 h-10 mx-auto mb-2 opacity-35" />
          <div className="font-medium text-sm">Kitchen queue is clear</div>
          <p className="text-xs mt-1">New POS or Room QR orders appear here instantly.</p>
        </div>
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {orders.map((o) => {
            const next = NEXT_STATUS[o.status];
            return (
              <div key={o.id} className={`border rounded-xl p-4 flex flex-col justify-between gap-4 ${COL_STYLES[o.status] || "surface-card"}`}>
                <div className="space-y-3">
                  <div className="flex items-start justify-between">
                    <div>
                      <div className="font-bold text-base tabular">{o.ticket_number || o.order_number}</div>
                      <div className="text-xs font-medium capitalize">
                        {o.order_type.replace("_", " ")} {o.room_number ? `· Room ${o.room_number}` : o.table_number ? `· ${o.table_number}` : ""}
                      </div>
                    </div>
                    <span className="text-[11px] px-2 py-0.5 rounded-full bg-white/80 dark:bg-black/30 font-semibold capitalize">
                      {o.status}
                    </span>
                  </div>

                  <ul className="space-y-1.5 text-sm border-t border-black/10 dark:border-white/10 pt-2">
                    {o.items.map((it: any) => (
                      <li key={it.id} className="flex justify-between gap-2">
                        <span className="font-medium">{it.item_name}</span>
                        <span className="font-bold tabular">×{it.quantity}</span>
                      </li>
                    ))}
                  </ul>

                  {o.instructions && (
                    <div className="text-xs p-2 rounded-md bg-white/70 dark:bg-black/25 italic">
                      Note: {o.instructions}
                    </div>
                  )}

                  <div className="flex items-center gap-1 text-[11px] text-[var(--ink-muted)]">
                    <Clock className="w-3 h-3" /> {new Date(o.created_at).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}
                  </div>
                </div>

                {next && (
                  <button
                    onClick={() => advanceMut.mutate({ id: o.id, status: next })}
                    className="btn-primary w-full capitalize text-xs py-2.5"
                  >
                    Mark as {next}
                  </button>
                )}
              </div>
            );
          })}
        </div>
      )}
    </AppShell>
  );
}
