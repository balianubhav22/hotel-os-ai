"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileText, Plus } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { API_URL, apiFetch, formatINR } from "@/lib/api";

function futureISO(days = 15) {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

export default function BanquetPage() {
  const qc = useQueryClient();
  const [notice, setNotice] = useState("");
  const [showBook, setShowBook] = useState(false);
  const [form, setForm] = useState({
    client_name: "",
    client_phone: "",
    event_type: "Wedding Reception",
    event_date: futureISO(15),
    time_slot: "evening",
    guest_count: 100,
    package_id: "",
    include_decoration: true,
    include_dj: false,
    advance_paid: 25000,
  });

  const { data: halls = [] } = useQuery({ queryKey: ["banquet-halls"], queryFn: () => apiFetch<any[]>("/banquet/halls") });
  const { data: packages = [] } = useQuery({ queryKey: ["banquet-pkgs"], queryFn: () => apiFetch<any[]>("/banquet/packages") });
  const { data: bookings = [] } = useQuery({ queryKey: ["banquet-bookings"], queryFn: () => apiFetch<any[]>("/banquet/bookings") });
  const { data: enquiries = [] } = useQuery({ queryKey: ["banquet-enquiries"], queryFn: () => apiFetch<any[]>("/banquet/enquiries") });

  const bookMut = useMutation({
    mutationFn: () =>
      apiFetch<any>("/banquet/bookings", {
        method: "POST",
        body: JSON.stringify({
          ...form,
          hall_id: halls[0]?.id,
          package_id: form.package_id || packages[0]?.id,
        }),
      }),
    onSuccess: (res) => {
      setShowBook(false);
      setNotice(`Event booked (${res.booking_number}) · Grand total ${formatINR(res.grand_total)} incl. 18% GST.`);
      qc.invalidateQueries({ queryKey: ["banquet-bookings"] });
    },
    onError: (e: any) => setNotice(e.message),
  });

  return (
    <AppShell
      title="Banquet & Events"
      subtitle={halls[0] ? `${halls[0].name} · ${halls[0].capacity_seated} seated / ${halls[0].capacity_floating} floating` : "Darbar Hall management"}
      actions={
        <button className="btn-primary text-xs" onClick={() => setShowBook(!showBook)}>
          <Plus className="w-3.5 h-3.5" /> New event booking
        </button>
      }
    >
      <div className="space-y-5">
        {notice && <div className="surface-card px-4 py-2 text-xs">{notice}</div>}

        {showBook && (
          <form onSubmit={(e) => { e.preventDefault(); bookMut.mutate(); }} className="surface-card p-5 grid sm:grid-cols-2 lg:grid-cols-4 gap-3 items-end">
            <div>
              <label className="text-xs text-[var(--ink-muted)]">Client name</label>
              <input className="input-field w-full mt-1" value={form.client_name} onChange={(e) => setForm({ ...form, client_name: e.target.value })} required />
            </div>
            <div>
              <label className="text-xs text-[var(--ink-muted)]">Phone</label>
              <input className="input-field w-full mt-1" value={form.client_phone} onChange={(e) => setForm({ ...form, client_phone: e.target.value })} required />
            </div>
            <div>
              <label className="text-xs text-[var(--ink-muted)]">Event type</label>
              <input className="input-field w-full mt-1" value={form.event_type} onChange={(e) => setForm({ ...form, event_type: e.target.value })} />
            </div>
            <div>
              <label className="text-xs text-[var(--ink-muted)]">Date</label>
              <input type="date" className="input-field w-full mt-1" value={form.event_date} onChange={(e) => setForm({ ...form, event_date: e.target.value })} />
            </div>
            <div>
              <label className="text-xs text-[var(--ink-muted)]">Time slot</label>
              <select className="input-field w-full mt-1" value={form.time_slot} onChange={(e) => setForm({ ...form, time_slot: e.target.value })}>
                <option value="morning">Morning</option>
                <option value="evening">Evening</option>
                <option value="full_day">Full Day</option>
              </select>
            </div>
            <div>
              <label className="text-xs text-[var(--ink-muted)]">Guests</label>
              <input type="number" min={10} className="input-field w-full mt-1" value={form.guest_count} onChange={(e) => setForm({ ...form, guest_count: Number(e.target.value) })} />
            </div>
            <div>
              <label className="text-xs text-[var(--ink-muted)]">Package</label>
              <select className="input-field w-full mt-1" value={form.package_id || packages[0]?.id || ""} onChange={(e) => setForm({ ...form, package_id: e.target.value })}>
                {packages.map((p) => <option key={p.id} value={p.id}>{p.name} ({formatINR(p.price_per_person)}/pax)</option>)}
              </select>
            </div>
            <div>
              <label className="text-xs text-[var(--ink-muted)]">Advance paid (₹)</label>
              <input type="number" className="input-field w-full mt-1" value={form.advance_paid} onChange={(e) => setForm({ ...form, advance_paid: Number(e.target.value) })} />
            </div>
            <div className="sm:col-span-2 flex items-center gap-5 text-xs">
              <label className="inline-flex items-center gap-2"><input type="checkbox" checked={form.include_decoration} onChange={(e) => setForm({ ...form, include_decoration: e.target.checked })} /> Decoration add-on</label>
              <label className="inline-flex items-center gap-2"><input type="checkbox" checked={form.include_dj} onChange={(e) => setForm({ ...form, include_dj: e.target.checked })} /> DJ add-on</label>
            </div>
            <button type="submit" className="btn-primary lg:col-span-2">Confirm & generate quotation</button>
          </form>
        )}

        <div className="grid md:grid-cols-3 gap-3">
          {packages.map((p) => (
            <div key={p.id} className="surface-card p-4 space-y-1.5">
              <div className="flex justify-between items-start">
                <div className="font-semibold text-sm">{p.name}</div>
                <div className="font-semibold text-sm tabular text-[#C68B2E]">{formatINR(p.price_per_person)}/pax</div>
              </div>
              <div className="text-xs text-[var(--ink-muted)]">{p.description}</div>
              <div className="text-[11px] text-[var(--ink-muted)] pt-1">{p.menu_summary}</div>
            </div>
          ))}
        </div>

        <div className="surface-card overflow-x-auto">
          <div className="px-4 py-3 border-b border-[var(--border)] text-sm font-semibold">Confirmed bookings ({bookings.length})</div>
          <table className="w-full text-xs">
            <thead className="bg-[var(--surface-muted)] text-left text-[var(--ink-muted)]">
              <tr>
                <th className="px-4 py-2.5">Ref #</th>
                <th className="px-4 py-2.5">Client / Event</th>
                <th className="px-4 py-2.5">Date & Slot</th>
                <th className="px-4 py-2.5 text-right">Guests</th>
                <th className="px-4 py-2.5 text-right">Grand Total</th>
                <th className="px-4 py-2.5 text-right">Balance</th>
                <th className="px-4 py-2.5 text-right">Quotation</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {bookings.map((b) => (
                <tr key={b.id}>
                  <td className="px-4 py-3 font-medium tabular">{b.booking_number}</td>
                  <td className="px-4 py-3"><div className="font-medium">{b.event_type} — {b.client_name}</div><div className="text-[var(--ink-muted)]">{b.client_phone}</div></td>
                  <td className="px-4 py-3 capitalize tabular">{b.event_date} · {b.time_slot.replace("_", " ")}</td>
                  <td className="px-4 py-3 text-right tabular">{b.guest_count}</td>
                  <td className="px-4 py-3 text-right tabular font-medium">{formatINR(b.grand_total)}</td>
                  <td className="px-4 py-3 text-right tabular text-amber-700 dark:text-amber-400">{formatINR(b.balance_due)}</td>
                  <td className="px-4 py-3 text-right">
                    <a href={`${API_URL}/banquet/bookings/${b.id}/quotation-html`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-[#C68B2E] font-medium hover:underline">
                      <FileText className="w-3.5 h-3.5" /> PDF / Print
                    </a>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="surface-card p-4 space-y-2">
          <h3 className="text-sm font-semibold">Open enquiries ({enquiries.length})</h3>
          {enquiries.map((e) => (
            <div key={e.id} className="flex flex-wrap items-center justify-between gap-2 text-xs p-2.5 rounded-lg border border-[var(--border)]">
              <div><span className="font-semibold">{e.enquiry_number}</span> · {e.event_type} — {e.contact_name} ({e.contact_phone})</div>
              <div className="text-[var(--ink-muted)] tabular">{e.preferred_date} · {e.expected_guests} guests · {e.status}</div>
            </div>
          ))}
        </div>
      </div>
    </AppShell>
  );
}
