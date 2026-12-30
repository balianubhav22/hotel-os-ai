"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, LogOut, ReceiptIndianRupee } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { API_URL, apiFetch, formatINR } from "@/lib/api";

export default function ReceptionPage() {
  const qc = useQueryClient();
  const [activeId, setActiveId] = useState<string | null>(null);
  const [payAmt, setPayAmt] = useState("");
  const [payMethod, setPayMethod] = useState("upi");
  const [svcDesc, setSvcDesc] = useState("");
  const [svcAmt, setSvcAmt] = useState("");
  const [notice, setNotice] = useState("");

  const { data: reservations = [] } = useQuery({
    queryKey: ["reservations"],
    queryFn: () => apiFetch<any[]>("/reservations"),
  });

  const { data: folio, refetch: refetchFolio } = useQuery({
    queryKey: ["folio", activeId],
    queryFn: () => apiFetch<any>(`/reservations/${activeId}/folio`),
    enabled: !!activeId,
  });

  const checkInMut = useMutation({
    mutationFn: (id: string) =>
      apiFetch(`/reservations/${id}/check-in`, {
        method: "POST",
        body: JSON.stringify({ id_verified: true, deposit_amount: 0 }),
      }),
    onSuccess: () => {
      setNotice("Guest checked in and room set to Occupied.");
      qc.invalidateQueries();
    },
    onError: (e: any) => setNotice(e.message),
  });

  const confirmHoldMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/reservations/${id}/confirm`, { method: "POST" }),
    onSuccess: () => {
      setNotice("Booking hold promoted to Confirmed.");
      qc.invalidateQueries();
    },
    onError: (e: any) => setNotice(e.message),
  });

  const checkOutMut = useMutation({
    mutationFn: (id: string) =>
      apiFetch<any>(`/reservations/${id}/check-out`, {
        method: "POST",
        body: JSON.stringify({ late_check_out: false, allow_balance_due: false }),
      }),
    onSuccess: (res) => {
      setNotice(`Checked out! Invoice ${res.invoice_number} issued & housekeeping task assigned.`);
      qc.invalidateQueries();
      refetchFolio();
      window.open(`${API_URL}/finance/invoices/${res.invoice_id}/print`, "_blank");
    },
    onError: (e: any) => setNotice(e.message),
  });

  const payMut = useMutation({
    mutationFn: () =>
      apiFetch(`/reservations/${activeId}/folio/payments`, {
        method: "POST",
        body: JSON.stringify({ amount: Number(payAmt), method: payMethod }),
      }),
    onSuccess: () => {
      setPayAmt("");
      setNotice("Payment recorded on folio.");
      refetchFolio();
      qc.invalidateQueries({ queryKey: ["reservations"] });
    },
    onError: (e: any) => setNotice(e.message),
  });

  const chargeMut = useMutation({
    mutationFn: () =>
      apiFetch(`/reservations/${activeId}/folio/charges`, {
        method: "POST",
        body: JSON.stringify({ charge_type: "service", description: svcDesc, amount: Number(svcAmt) }),
      }),
    onSuccess: () => {
      setSvcDesc("");
      setSvcAmt("");
      setNotice("Charge posted to guest folio.");
      refetchFolio();
    },
    onError: (e: any) => setNotice(e.message),
  });

  const activeList = reservations.filter((r) => ["confirmed", "hold", "checked_in"].includes(r.status));

  return (
    <AppShell title="Reception & Unified Guest Folio" subtitle="Check-in, check-out, room charges, deposits & consolidated billing">
      {notice && <div className="mb-4 surface-card px-4 py-2.5 text-xs text-[var(--ink)]">{notice}</div>}

      <div className="grid lg:grid-cols-12 gap-5">
        {/* Left: Arrivals & In-house Guests */}
        <div className="lg:col-span-5 space-y-2.5">
          <h2 className="text-sm font-semibold">Arrivals & in-house guests ({activeList.length})</h2>
          {activeList.map((r) => (
            <div
              key={r.id}
              onClick={() => setActiveId(r.id)}
              className={`surface-card p-4 cursor-pointer transition-colors ${
                activeId === r.id ? "ring-2 ring-[#C68B2E]" : "hover:bg-[var(--surface-muted)]/50"
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="font-semibold text-sm">{r.guest_name}</div>
                  <div className="text-xs text-[var(--ink-muted)] mt-0.5 tabular">
                    {r.reservation_number} · Room {r.rooms.map((rm: any) => rm.room_number).join(", ")}
                  </div>
                  <div className="text-[11px] text-[var(--ink-muted)] mt-0.5 tabular">
                    {r.check_in_date} → {r.check_out_date} {r.is_foreign_national ? "· Form C required" : ""}
                  </div>
                </div>
                <div className="text-right">
                  <span className="text-[11px] px-2 py-0.5 rounded-full bg-[var(--surface-muted)] capitalize font-medium">
                    {r.status.replace("_", " ")}
                  </span>
                  <div className="text-xs font-semibold tabular mt-1.5 text-amber-700 dark:text-amber-400">
                    Due {formatINR(r.balance_due)}
                  </div>
                </div>
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                {r.status === "hold" && (
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      confirmHoldMut.mutate(r.id);
                    }}
                    className="btn-secondary text-xs py-1.5 px-3"
                  >
                    Confirm hold
                  </button>
                )}
                {(r.status === "confirmed" || r.status === "hold") && (
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      checkInMut.mutate(r.id);
                    }}
                    className="btn-primary text-xs py-1.5 px-3"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" /> Check in
                  </button>
                )}
                {r.status === "checked_in" && (
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      checkOutMut.mutate(r.id);
                    }}
                    className="btn-secondary text-xs py-1.5 px-3"
                  >
                    <LogOut className="w-3.5 h-3.5" /> Check out & invoice
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>

        {/* Right: Unified Guest Folio Detail */}
        <div className="lg:col-span-7">
          {!activeId || !folio ? (
            <div className="surface-card p-10 text-center text-sm text-[var(--ink-muted)]">
              <ReceiptIndianRupee className="w-8 h-8 mx-auto mb-2 opacity-40" />
              Select a reservation on the left to open its consolidated guest folio.
            </div>
          ) : (
            <div className="surface-card p-5 space-y-5">
              <div className="flex items-start justify-between">
                <div>
                  <h3 className="text-base font-semibold">Folio {folio.folio_number}</h3>
                  <p className="text-xs text-[var(--ink-muted)] capitalize">Status: {folio.status}</p>
                </div>
                <div className="text-right">
                  <div className="text-xs text-[var(--ink-muted)]">Balance due</div>
                  <div className="text-2xl font-semibold tabular text-amber-700 dark:text-amber-400">
                    {formatINR(folio.balance_due)}
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-4 gap-2 text-xs">
                <div className="p-2.5 rounded-lg bg-[var(--surface-muted)]">
                  <div className="text-[var(--ink-muted)]">Charges</div>
                  <div className="font-semibold tabular mt-0.5">{formatINR(folio.total_charges)}</div>
                </div>
                <div className="p-2.5 rounded-lg bg-[var(--surface-muted)]">
                  <div className="text-[var(--ink-muted)]">GST</div>
                  <div className="font-semibold tabular mt-0.5">{formatINR(folio.total_tax)}</div>
                </div>
                <div className="p-2.5 rounded-lg bg-[var(--surface-muted)]">
                  <div className="text-[var(--ink-muted)]">Discounts</div>
                  <div className="font-semibold tabular mt-0.5">{formatINR(folio.total_discounts)}</div>
                </div>
                <div className="p-2.5 rounded-lg bg-[var(--surface-muted)]">
                  <div className="text-[var(--ink-muted)]">Paid</div>
                  <div className="font-semibold tabular mt-0.5 text-emerald-700 dark:text-emerald-400">{formatINR(folio.total_payments)}</div>
                </div>
              </div>

              <div>
                <h4 className="text-xs font-semibold mb-2">Consolidated charges (Room + Restaurant + Services)</h4>
                <div className="border border-[var(--border)] rounded-lg overflow-hidden">
                  <table className="w-full text-xs">
                    <thead className="bg-[var(--surface-muted)] text-left text-[var(--ink-muted)]">
                      <tr>
                        <th className="px-3 py-2">Description</th>
                        <th className="px-3 py-2">Type</th>
                        <th className="px-3 py-2 text-right">Amount</th>
                        <th className="px-3 py-2 text-right">GST</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border)]">
                      {folio.charges.map((c: any) => (
                        <tr key={c.id}>
                          <td className="px-3 py-2">{c.description}</td>
                          <td className="px-3 py-2 capitalize text-[var(--ink-muted)]">{c.charge_type.replace("_", " ")}</td>
                          <td className="px-3 py-2 text-right tabular">{formatINR(c.amount)}</td>
                          <td className="px-3 py-2 text-right tabular">{formatINR(c.tax_amount)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {folio.status === "open" && (
                <div className="grid sm:grid-cols-2 gap-4 pt-2 border-t border-[var(--border)]">
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      payMut.mutate();
                    }}
                    className="space-y-2"
                  >
                    <h4 className="text-xs font-semibold">Record payment</h4>
                    <div className="flex gap-2">
                      <input type="number" step="0.01" className="input-field w-full" placeholder={String(folio.balance_due)} value={payAmt} onChange={(e) => setPayAmt(e.target.value)} required />
                      <select className="input-field" value={payMethod} onChange={(e) => setPayMethod(e.target.value)}>
                        <option value="upi">UPI</option>
                        <option value="cash">Cash</option>
                        <option value="card">Card</option>
                        <option value="bank_transfer">Bank</option>
                      </select>
                    </div>
                    <button type="submit" className="btn-primary w-full text-xs">Collect payment</button>
                  </form>

                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      chargeMut.mutate();
                    }}
                    className="space-y-2"
                  >
                    <h4 className="text-xs font-semibold">Post extra service charge</h4>
                    <div className="flex gap-2">
                      <input className="input-field flex-1" placeholder="Airport pickup / Laundry" value={svcDesc} onChange={(e) => setSvcDesc(e.target.value)} required />
                      <input type="number" step="0.01" className="input-field w-24" placeholder="₹" value={svcAmt} onChange={(e) => setSvcAmt(e.target.value)} required />
                    </div>
                    <button type="submit" className="btn-secondary w-full text-xs">Add to folio</button>
                  </form>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
