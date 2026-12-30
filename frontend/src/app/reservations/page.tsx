"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarPlus, Search } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch, formatINR } from "@/lib/api";

function todayISO(offset = 0) {
  const d = new Date();
  d.setDate(d.getDate() + offset);
  return d.toISOString().slice(0, 10);
}

export default function ReservationsPage() {
  const qc = useQueryClient();
  const [checkIn, setCheckIn] = useState(todayISO(1));
  const [checkOut, setCheckOut] = useState(todayISO(3));
  const [guests, setGuests] = useState(2);
  const [availRooms, setAvailRooms] = useState<any[] | null>(null);
  const [selectedRoom, setSelectedRoom] = useState("");
  const [guestName, setGuestName] = useState("");
  const [guestPhone, setGuestPhone] = useState("");
  const [guestState, setGuestState] = useState("Punjab");
  const [source, setSource] = useState("walk_in");
  const [asHold, setAsHold] = useState(false);
  const [feedback, setFeedback] = useState("");

  const { data: reservations = [] } = useQuery({
    queryKey: ["reservations"],
    queryFn: () => apiFetch<any[]>("/reservations"),
  });

  const searchAvail = async () => {
    setFeedback("");
    try {
      const res = await apiFetch<any>(`/reservations/availability?check_in=${checkIn}&check_out=${checkOut}&guests=${guests}`);
      setAvailRooms(res.available_rooms);
      setSelectedRoom(res.available_rooms[0]?.id || "");
    } catch (e: any) {
      setFeedback(e.message);
    }
  };

  const bookMut = useMutation({
    mutationFn: () =>
      apiFetch<any>("/reservations", {
        method: "POST",
        body: JSON.stringify({
          guest_name: guestName,
          guest_phone: guestPhone,
          guest_state: guestState,
          room_ids: [selectedRoom],
          check_in_date: checkIn,
          check_out_date: checkOut,
          num_adults: guests,
          source,
          as_hold: asHold,
          idempotency_key: `ui-${selectedRoom}-${guestPhone}-${checkIn}-${checkOut}`,
        }),
      }),
    onSuccess: (res) => {
      setFeedback(`Booking ${res.reservation_number} saved (${res.status}) · Total ${formatINR(res.grand_total)}`);
      setGuestName("");
      setGuestPhone("");
      setAvailRooms(null);
      qc.invalidateQueries({ queryKey: ["reservations"] });
      qc.invalidateQueries({ queryKey: ["rooms"] });
    },
    onError: (e: any) => setFeedback(e.message),
  });

  const cancelMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/reservations/${id}/cancel?reason=staff_cancelled`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["reservations"] }),
  });

  const confirmMut = useMutation({
    mutationFn: (id: string) => apiFetch<any>(`/reservations/${id}/confirm`, { method: "POST" }),
    onSuccess: (res) => {
      setFeedback(`Hold ${res.reservation_number} confirmed!`);
      qc.invalidateQueries({ queryKey: ["reservations"] });
      qc.invalidateQueries({ queryKey: ["rooms"] });
    },
    onError: (e: any) => setFeedback(e.message),
  });

  return (
    <AppShell title="Reservations & Availability" subtitle="Overlap-proof bookings with idempotency keys & temporary holds">
      <div className="space-y-5">
        {/* Check Availability & Create Booking */}
        <section className="surface-card p-5 space-y-4">
          <h2 className="text-sm font-semibold">New reservation</h2>
          <div className="grid sm:grid-cols-4 gap-3 items-end">
            <div>
              <label className="text-xs text-[var(--ink-muted)]">Check-in</label>
              <input type="date" className="input-field w-full mt-1" value={checkIn} onChange={(e) => setCheckIn(e.target.value)} />
            </div>
            <div>
              <label className="text-xs text-[var(--ink-muted)]">Check-out</label>
              <input type="date" className="input-field w-full mt-1" value={checkOut} onChange={(e) => setCheckOut(e.target.value)} />
            </div>
            <div>
              <label className="text-xs text-[var(--ink-muted)]">Guests</label>
              <input type="number" min={1} max={6} className="input-field w-full mt-1" value={guests} onChange={(e) => setGuests(Number(e.target.value))} />
            </div>
            <button onClick={searchAvail} className="btn-primary h-9">
              <Search className="w-3.5 h-3.5" /> Check availability
            </button>
          </div>

          {feedback && (
            <div className="text-xs px-3 py-2 rounded-lg bg-[var(--surface-muted)] text-[var(--ink)]">{feedback}</div>
          )}

          {availRooms !== null && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                bookMut.mutate();
              }}
              className="border-t border-[var(--border)] pt-4 space-y-3"
            >
              {availRooms.length === 0 ? (
                <p className="text-xs text-rose-600">No rooms available for these dates.</p>
              ) : (
                <>
                  <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
                    <div>
                      <label className="text-xs text-[var(--ink-muted)]">Select room</label>
                      <select className="input-field w-full mt-1" value={selectedRoom} onChange={(e) => setSelectedRoom(e.target.value)} required>
                        {availRooms.map((r) => (
                          <option key={r.id} value={r.id}>
                            Rm {r.room_number} · {r.room_type_name} ({formatINR(r.total_with_gst)} incl. GST)
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="text-xs text-[var(--ink-muted)]">Guest full name</label>
                      <input className="input-field w-full mt-1" value={guestName} onChange={(e) => setGuestName(e.target.value)} required placeholder="Rajiv Kumar" />
                    </div>
                    <div>
                      <label className="text-xs text-[var(--ink-muted)]">Phone</label>
                      <input className="input-field w-full mt-1" value={guestPhone} onChange={(e) => setGuestPhone(e.target.value)} required placeholder="+91-9876543210" />
                    </div>
                    <div>
                      <label className="text-xs text-[var(--ink-muted)]">State (GST supply)</label>
                      <input className="input-field w-full mt-1" value={guestState} onChange={(e) => setGuestState(e.target.value)} />
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-center gap-4 text-xs">
                      <select className="input-field" value={source} onChange={(e) => setSource(e.target.value)}>
                        <option value="walk_in">Walk-in</option>
                        <option value="phone">Phone</option>
                        <option value="advance">Advance</option>
                        <option value="online">Online</option>
                      </select>
                      <label className="inline-flex items-center gap-2 cursor-pointer">
                        <input type="checkbox" checked={asHold} onChange={(e) => setAsHold(e.target.checked)} />
                        Temporary hold (expires in 30m)
                      </label>
                    </div>
                    <button type="submit" disabled={bookMut.isPending} className="btn-primary">
                      <CalendarPlus className="w-4 h-4" /> Confirm reservation
                    </button>
                  </div>
                </>
              )}
            </form>
          )}
        </section>

        {/* Reservations Ledger */}
        <section className="surface-card overflow-hidden">
          <div className="px-4 py-3 border-b border-[var(--border)] font-semibold text-sm">
            All reservations ({reservations.length})
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-[var(--surface-muted)] text-[var(--ink-muted)] text-left">
                <tr>
                  <th className="px-4 py-2.5">Ref #</th>
                  <th className="px-4 py-2.5">Guest</th>
                  <th className="px-4 py-2.5">Room(s)</th>
                  <th className="px-4 py-2.5">Dates</th>
                  <th className="px-4 py-2.5">Source</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5 text-right">Total</th>
                  <th className="px-4 py-2.5 text-right">Balance</th>
                  <th className="px-4 py-2.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {reservations.map((r) => (
                  <tr key={r.id} className="hover:bg-[var(--surface-muted)]/50">
                    <td className="px-4 py-3 font-medium tabular">{r.reservation_number}</td>
                    <td className="px-4 py-3">
                      <div className="font-medium">{r.guest_name}</div>
                      <div className="text-[var(--ink-muted)]">{r.guest_phone}</div>
                    </td>
                    <td className="px-4 py-3 tabular">{r.rooms.map((rm: any) => rm.room_number).join(", ")}</td>
                    <td className="px-4 py-3 tabular">{r.check_in_date} → {r.check_out_date}</td>
                    <td className="px-4 py-3 capitalize">{r.source.replace("_", " ")}</td>
                    <td className="px-4 py-3">
                      <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-[var(--surface-muted)] capitalize">
                        {r.status.replace("_", " ")}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right tabular font-medium">{formatINR(r.grand_total)}</td>
                    <td className="px-4 py-3 text-right tabular text-amber-700 dark:text-amber-400">{formatINR(r.balance_due)}</td>
                    <td className="px-4 py-3 text-right space-x-3 whitespace-nowrap">
                      {r.status === "hold" && (
                        <button onClick={() => confirmMut.mutate(r.id)} className="text-emerald-700 dark:text-emerald-400 font-medium hover:underline">
                          Confirm hold
                        </button>
                      )}
                      {(r.status === "confirmed" || r.status === "hold") && (
                        <button onClick={() => cancelMut.mutate(r.id)} className="text-rose-600 hover:underline">
                          Cancel
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </AppShell>
  );
}
