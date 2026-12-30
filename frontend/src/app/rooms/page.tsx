"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch, formatINR, ROOM_STATUS_META } from "@/lib/api";

export default function RoomsPage() {
  const qc = useQueryClient();
  const [floorFilter, setFloorFilter] = useState<string>("all");
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState({ room_number: "", room_type_id: "", floor: 1, base_rate: 3500, weekend_rate: 4200, max_occupancy: 2 });
  const [msg, setMsg] = useState("");

  const { data: rooms = [] } = useQuery({ queryKey: ["rooms"], queryFn: () => apiFetch<any[]>("/rooms") });
  const { data: types = [] } = useQuery({ queryKey: ["room-types"], queryFn: () => apiFetch<any[]>("/room-types") });

  const statusMut = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      apiFetch(`/rooms/${id}/status`, { method: "PATCH", body: JSON.stringify({ status }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["rooms"] }),
  });

  const addMut = useMutation({
    mutationFn: () =>
      apiFetch("/rooms", {
        method: "POST",
        body: JSON.stringify({ ...form, room_type_id: form.room_type_id || types[0]?.id }),
      }),
    onSuccess: () => {
      setShowAdd(false);
      setForm({ room_number: "", room_type_id: "", floor: 1, base_rate: 3500, weekend_rate: 4200, max_occupancy: 2 });
      setMsg("Room created.");
      qc.invalidateQueries({ queryKey: ["rooms"] });
    },
    onError: (e: any) => setMsg(e.message),
  });

  const floors = Array.from(new Set(rooms.map((r) => r.floor))).sort();
  const shownFloors = floorFilter === "all" ? floors : floors.filter((f) => String(f) === floorFilter);

  return (
    <AppShell
      title="Rooms & Configuration"
      subtitle={`${rooms.length} configured rooms across ${floors.length} floors`}
      actions={
        <button className="btn-primary text-xs" onClick={() => setShowAdd(!showAdd)}>
          <Plus className="w-3.5 h-3.5" /> Add room
        </button>
      }
    >
      <div className="space-y-5">
        {msg && <div className="surface-card px-4 py-2 text-xs text-emerald-700 dark:text-emerald-300">{msg}</div>}

        {showAdd && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              addMut.mutate();
            }}
            className="surface-card p-4 grid sm:grid-cols-3 lg:grid-cols-6 gap-3 items-end"
          >
            <div>
              <label className="text-xs text-[var(--ink-muted)]">Room #</label>
              <input className="input-field w-full mt-1" value={form.room_number} onChange={(e) => setForm({ ...form, room_number: e.target.value })} placeholder="401" required />
            </div>
            <div>
              <label className="text-xs text-[var(--ink-muted)]">Category</label>
              <select className="input-field w-full mt-1" value={form.room_type_id || types[0]?.id || ""} onChange={(e) => setForm({ ...form, room_type_id: e.target.value })}>
                {types.map((rt) => <option key={rt.id} value={rt.id}>{rt.name}</option>)}
              </select>
            </div>
            <div>
              <label className="text-xs text-[var(--ink-muted)]">Floor</label>
              <input type="number" className="input-field w-full mt-1" value={form.floor} onChange={(e) => setForm({ ...form, floor: Number(e.target.value) })} />
            </div>
            <div>
              <label className="text-xs text-[var(--ink-muted)]">Base rate (₹)</label>
              <input type="number" className="input-field w-full mt-1" value={form.base_rate} onChange={(e) => setForm({ ...form, base_rate: Number(e.target.value) })} />
            </div>
            <div>
              <label className="text-xs text-[var(--ink-muted)]">Weekend rate (₹)</label>
              <input type="number" className="input-field w-full mt-1" value={form.weekend_rate} onChange={(e) => setForm({ ...form, weekend_rate: Number(e.target.value) })} />
            </div>
            <button type="submit" className="btn-primary h-9">Save room</button>
          </form>
        )}

        <div className="flex flex-wrap gap-2">
          <button onClick={() => setFloorFilter("all")} className={`px-3 py-1.5 rounded-lg text-xs border ${floorFilter === "all" ? "bg-[#121A26] text-white border-[#121A26]" : "border-[var(--border)]"}`}>
            All floors
          </button>
          {floors.map((f) => (
            <button key={f} onClick={() => setFloorFilter(String(f))} className={`px-3 py-1.5 rounded-lg text-xs border ${floorFilter === String(f) ? "bg-[#121A26] text-white border-[#121A26]" : "border-[var(--border)]"}`}>
              Floor {f}
            </button>
          ))}
        </div>

        {shownFloors.map((f) => (
          <div key={f} className="space-y-2.5">
            <h2 className="text-sm font-semibold">Floor {f}</h2>
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {rooms.filter((r) => r.floor === f).map((rm) => {
                const meta = ROOM_STATUS_META[rm.status] || ROOM_STATUS_META.available;
                return (
                  <div key={rm.id} className={`border rounded-xl p-4 space-y-3 ${meta.bg}`}>
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className={`text-lg font-semibold tabular ${meta.text}`}>Room {rm.room_number}</div>
                        <div className="text-xs text-[var(--ink-muted)]">{rm.room_type_name} · {rm.bed_type} · Max {rm.max_occupancy}</div>
                      </div>
                      <span className="text-xs font-semibold tabular">{formatINR(rm.base_rate)}/night</span>
                    </div>
                    <div className="flex flex-wrap gap-1">
                      {(rm.amenities || []).slice(0, 4).map((a: string) => (
                        <span key={a} className="text-[10px] px-2 py-0.5 rounded bg-white/70 dark:bg-black/25 text-[var(--ink)]">{a}</span>
                      ))}
                    </div>
                    <div className="flex items-center justify-between pt-1">
                      <span className={`inline-flex items-center gap-1.5 text-xs font-medium ${meta.text}`}>
                        <span className={`w-2 h-2 rounded-full ${meta.dot}`} /> {meta.label}
                      </span>
                      <select
                        value={rm.status}
                        onChange={(e) => statusMut.mutate({ id: rm.id, status: e.target.value })}
                        className="text-xs rounded-md border border-[var(--border)] bg-[var(--surface)] px-2 py-1 outline-none"
                      >
                        {Object.entries(ROOM_STATUS_META).map(([k, v]) => (
                          <option key={k} value={k}>{v.label}</option>
                        ))}
                      </select>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        ))}
      </div>
    </AppShell>
  );
}
