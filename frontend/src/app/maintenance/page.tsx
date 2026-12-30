"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch, formatINR } from "@/lib/api";

export default function MaintenancePage() {
  const qc = useQueryClient();
  const [form, setForm] = useState({ title: "", category: "ac", priority: "medium", description: "" });

  const { data: tickets = [] } = useQuery({ queryKey: ["maint-tickets"], queryFn: () => apiFetch<any[]>("/maintenance/tickets") });
  const { data: assets = [] } = useQuery({ queryKey: ["maint-assets"], queryFn: () => apiFetch<any[]>("/maintenance/assets") });

  const createMut = useMutation({
    mutationFn: () => apiFetch("/maintenance/tickets", { method: "POST", body: JSON.stringify(form) }),
    onSuccess: () => {
      setForm({ title: "", category: "ac", priority: "medium", description: "" });
      qc.invalidateQueries({ queryKey: ["maint-tickets"] });
    },
  });

  const resolveMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/maintenance/tickets/${id}?status=resolved`, { method: "PATCH" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["maint-tickets"] }),
  });

  return (
    <AppShell title="Maintenance & Assets" subtitle="Track AC, electrical, plumbing, kitchen equipment & preventive schedules">
      <div className="space-y-5">
        <form onSubmit={(e) => { e.preventDefault(); createMut.mutate(); }} className="surface-card p-4 grid sm:grid-cols-5 gap-3 items-end">
          <input className="input-field sm:col-span-2" placeholder="Issue summary (e.g., Room 201 geyser trip)" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required />
          <select className="input-field" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
            <option value="ac">AC</option>
            <option value="electrical">Electrical</option>
            <option value="plumbing">Plumbing</option>
            <option value="furniture">Furniture</option>
            <option value="internet">Internet</option>
            <option value="kitchen">Kitchen Equipment</option>
          </select>
          <select className="input-field" value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })}>
            <option value="low">Low</option>
            <option value="medium">Medium</option>
            <option value="high">High</option>
            <option value="urgent">Urgent</option>
          </select>
          <button type="submit" className="btn-primary h-9"><Plus className="w-3.5 h-3.5" /> Log ticket</button>
        </form>

        <div className="grid lg:grid-cols-3 gap-4">
          <div className="lg:col-span-2 surface-card overflow-hidden">
            <div className="px-4 py-3 border-b border-[var(--border)] text-sm font-semibold">Tickets ({tickets.length})</div>
            <div className="divide-y divide-[var(--border)]">
              {tickets.map((t) => (
                <div key={t.id} className="p-4 flex items-center justify-between gap-4 text-xs">
                  <div>
                    <div className="font-semibold text-sm">{t.ticket_number} — {t.title}</div>
                    <div className="text-[var(--ink-muted)] mt-0.5 capitalize">{t.category} · {t.room_number} · Priority: {t.priority} · Cost {formatINR(t.repair_cost)}</div>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="px-2 py-0.5 rounded-full bg-[var(--surface-muted)] capitalize">{t.status.replace("_", " ")}</span>
                    {t.status !== "resolved" && (
                      <button onClick={() => resolveMut.mutate(t.id)} className="text-emerald-700 dark:text-emerald-400 font-medium hover:underline">Resolve</button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="surface-card p-4 space-y-2.5">
            <h3 className="text-sm font-semibold">Key property assets</h3>
            {assets.map((a) => (
              <div key={a.id} className="p-3 rounded-lg border border-[var(--border)] text-xs">
                <div className="font-medium">{a.name}</div>
                <div className="text-[var(--ink-muted)] mt-0.5">{a.location} · Next service: {a.next_service_due || "TBD"}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
