"use client";

import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Save } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

export default function SettingsPage() {
  const qc = useQueryClient();
  const [msg, setMsg] = useState("");
  const [profile, setProfile] = useState<any>(null);

  const { data: hotelData } = useQuery({ queryKey: ["hotel-profile"], queryFn: () => apiFetch<any>("/hotel/profile") });
  const { data: integrations = [] } = useQuery({ queryKey: ["integrations"], queryFn: () => apiFetch<any[]>("/integrations") });
  const { data: autoData } = useQuery({ queryKey: ["automations"], queryFn: () => apiFetch<any>("/automation/workflows") });
  const { data: sysHealth } = useQuery({ queryKey: ["sys-health"], queryFn: () => apiFetch<any>("/system/health") });

  useEffect(() => {
    if (hotelData?.profile && !profile) setProfile(hotelData.profile);
  }, [hotelData, profile]);

  const saveProfMut = useMutation({
    mutationFn: () => apiFetch("/hotel/profile", { method: "PUT", body: JSON.stringify(profile) }),
    onSuccess: () => {
      setMsg("Hotel profile saved.");
      qc.invalidateQueries({ queryKey: ["hotel-profile"] });
    },
  });

  const toggleWfMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/automation/workflows/${id}/toggle`, { method: "PATCH" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["automations"] }),
  });

  return (
    <AppShell title="Settings, Integrations & Automation" subtitle="Configure property profile, runtime adapters & event-driven workflows">
      <div className="space-y-5">
        {msg && <div className="surface-card px-4 py-2 text-xs text-emerald-700 dark:text-emerald-300">{msg}</div>}

        {sysHealth && (
          <div className="surface-card p-4 grid sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
            <div><span className="text-[var(--ink-muted)]">Database engine:</span> <strong className="uppercase">{sysHealth.database_engine}</strong></div>
            <div><span className="text-[var(--ink-muted)]">Redis queue:</span> <strong>{sysHealth.redis_status}</strong></div>
            <div><span className="text-[var(--ink-muted)]">Timezone / Currency:</span> <strong>{sysHealth.timezone} · {sysHealth.currency}</strong></div>
            <div><span className="text-[var(--ink-muted)]">LLM Env Configured:</span> <strong>{sysHealth.llm_env_configured ? "Yes (Live)" : "No (Local Tool Engine)"}</strong></div>
          </div>
        )}

        {profile && (
          <form onSubmit={(e) => { e.preventDefault(); saveProfMut.mutate(); }} className="surface-card p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold">Hotel profile</h2>
              <button type="submit" className="btn-primary text-xs"><Save className="w-3.5 h-3.5" /> Save profile</button>
            </div>
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
              <div><label className="text-[var(--ink-muted)]">Property name</label><input className="input-field w-full mt-1" value={profile.name} onChange={(e) => setProfile({ ...profile, name: e.target.value })} /></div>
              <div><label className="text-[var(--ink-muted)]">Phone</label><input className="input-field w-full mt-1" value={profile.phone} onChange={(e) => setProfile({ ...profile, phone: e.target.value })} /></div>
              <div><label className="text-[var(--ink-muted)]">Email</label><input className="input-field w-full mt-1" value={profile.email} onChange={(e) => setProfile({ ...profile, email: e.target.value })} /></div>
              <div><label className="text-[var(--ink-muted)]">City</label><input className="input-field w-full mt-1" value={profile.city} onChange={(e) => setProfile({ ...profile, city: e.target.value })} /></div>
              <div><label className="text-[var(--ink-muted)]">State (GST Home State)</label><input className="input-field w-full mt-1" value={profile.state} onChange={(e) => setProfile({ ...profile, state: e.target.value })} /></div>
              <div><label className="text-[var(--ink-muted)]">GSTIN</label><input className="input-field w-full mt-1" value={profile.gstin} onChange={(e) => setProfile({ ...profile, gstin: e.target.value })} /></div>
            </div>
          </form>
        )}

        <div className="surface-card p-5 space-y-3">
          <h2 className="text-sm font-semibold">External integrations (honest adapter status)</h2>
          <div className="grid md:grid-cols-2 gap-3 text-xs">
            {integrations.map((i) => (
              <div key={i.provider_key} className="p-3.5 rounded-lg border border-[var(--border)] space-y-1">
                <div className="flex items-center justify-between">
                  <span className="font-semibold">{i.display_name}</span>
                  <span className="px-2 py-0.5 rounded-full bg-[var(--surface-muted)] capitalize">{i.mode.replace("_", " ")}</span>
                </div>
                <div className="text-[var(--ink-muted)]">{i.last_status_message}</div>
              </div>
            ))}
          </div>
        </div>

        {autoData && (
          <div className="surface-card p-5 space-y-3">
            <h2 className="text-sm font-semibold">Event-driven automation workflows</h2>
            <div className="divide-y divide-[var(--border)] text-xs">
              {autoData.workflows.map((w: any) => (
                <div key={w.id} className="py-2.5 flex items-center justify-between gap-4">
                  <div>
                    <div className="font-semibold">{w.name} <span className="text-[var(--ink-muted)] font-normal">({w.trigger_event})</span></div>
                    <div className="text-[var(--ink-muted)]">{w.description}</div>
                  </div>
                  <button onClick={() => toggleWfMut.mutate(w.id)} className="btn-secondary text-xs py-1 px-2.5">
                    {w.is_active ? "Active" : "Paused"}
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
