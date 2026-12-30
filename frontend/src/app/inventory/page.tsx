"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch, formatINR } from "@/lib/api";

export default function InventoryPage() {
  const qc = useQueryClient();
  const [notice, setNotice] = useState("");
  const { data: items = [] } = useQuery({ queryKey: ["inv-items"], queryFn: () => apiFetch<any[]>("/inventory/items") });
  const { data: pos = [] } = useQuery({ queryKey: ["pos-list"], queryFn: () => apiFetch<any[]>("/purchase-orders") });

  const createPoMut = useMutation({
    mutationFn: (item: any) =>
      apiFetch<any>("/purchase-orders", {
        method: "POST",
        body: JSON.stringify({
          supplier_id: item.supplier_id,
          items: [{ item_id: item.id, quantity: item.reorder_quantity }],
          notes: `Reorder generated from low-stock alert (${item.current_stock} ${item.unit} left)`,
        }),
      }),
    onSuccess: (res) => {
      setNotice(`Draft PO ${res.po_number} created for approval (${formatINR(res.total_amount)}).`);
      qc.invalidateQueries({ queryKey: ["pos-list"] });
    },
  });

  const receiveMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/purchase-orders/${id}/receive`, { method: "POST" }),
    onSuccess: () => {
      setNotice("Goods received & inventory stock updated.");
      qc.invalidateQueries({ queryKey: ["inv-items"] });
      qc.invalidateQueries({ queryKey: ["pos-list"] });
    },
  });

  return (
    <AppShell title="Inventory & Purchasing" subtitle="Recipe-linked automatic stock deduction, low-stock reorder suggestions & purchase approvals">
      <div className="space-y-5">
        {notice && <div className="surface-card px-4 py-2 text-xs">{notice}</div>}

        <div className="surface-card overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-[var(--surface-muted)] text-left text-[var(--ink-muted)]">
              <tr>
                <th className="px-4 py-2.5">SKU / Item</th>
                <th className="px-4 py-2.5">Location</th>
                <th className="px-4 py-2.5">Supplier (Lead time)</th>
                <th className="px-4 py-2.5 text-right">On hand</th>
                <th className="px-4 py-2.5 text-right">Reorder at</th>
                <th className="px-4 py-2.5 text-right">Unit cost</th>
                <th className="px-4 py-2.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {items.map((it) => (
                <tr key={it.id} className={it.low_stock ? "bg-amber-50/60 dark:bg-amber-950/20" : ""}>
                  <td className="px-4 py-3">
                    <div className="font-medium flex items-center gap-1.5">
                      {it.low_stock && <AlertTriangle className="w-3.5 h-3.5 text-amber-600" />}
                      {it.name}
                    </div>
                    <div className="text-[var(--ink-muted)]">{it.sku}</div>
                  </td>
                  <td className="px-4 py-3">{it.location}</td>
                  <td className="px-4 py-3">{it.supplier_name} ({it.lead_time_days}d)</td>
                  <td className="px-4 py-3 text-right tabular font-semibold">{it.current_stock} {it.unit}</td>
                  <td className="px-4 py-3 text-right tabular text-[var(--ink-muted)]">{it.reorder_level} {it.unit}</td>
                  <td className="px-4 py-3 text-right tabular">{formatINR(it.unit_cost)}</td>
                  <td className="px-4 py-3 text-right">
                    {it.supplier_id && (
                      <button onClick={() => createPoMut.mutate(it)} className="text-[#C68B2E] font-medium hover:underline">
                        Suggest PO (+{it.reorder_quantity})
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="surface-card overflow-hidden">
          <div className="px-4 py-3 border-b border-[var(--border)] font-semibold text-sm">Purchase orders ({pos.length})</div>
          {pos.length === 0 ? (
            <div className="p-6 text-xs text-[var(--ink-muted)] text-center">No purchase orders created yet.</div>
          ) : (
            <div className="divide-y divide-[var(--border)]">
              {pos.map((p) => (
                <div key={p.id} className="p-4 flex items-center justify-between text-xs">
                  <div>
                    <div className="font-semibold tabular">{p.po_number} · {p.supplier_name}</div>
                    <div className="text-[var(--ink-muted)]">{p.items.map((x: any) => `${x.item_name} ×${x.quantity}`).join(", ")}</div>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="font-semibold tabular">{formatINR(p.total_amount)}</span>
                    <span className="px-2 py-0.5 rounded-full bg-[var(--surface-muted)] capitalize">{p.status.replace("_", " ")}</span>
                    {p.status !== "received" && (
                      <button onClick={() => receiveMut.mutate(p.id)} className="btn-primary text-xs py-1 px-2.5">
                        <CheckCircle className="w-3 h-3" /> Receive
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
