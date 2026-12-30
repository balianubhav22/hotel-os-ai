"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileText, Plus } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { API_URL, apiFetch, formatINR } from "@/lib/api";

export default function FinancePage() {
  const qc = useQueryClient();
  const [expForm, setExpForm] = useState({ category: "Utilities", vendor: "", description: "", amount: "", payment_method: "upi" });
  const [cashCounted, setCashCounted] = useState("");
  const [msg, setMsg] = useState("");

  const { data: invoices = [] } = useQuery({ queryKey: ["invoices"], queryFn: () => apiFetch<any[]>("/finance/invoices") });
  const { data: payments = [] } = useQuery({ queryKey: ["payments"], queryFn: () => apiFetch<any[]>("/finance/payments") });
  const { data: expenses = [] } = useQuery({ queryKey: ["expenses"], queryFn: () => apiFetch<any[]>("/finance/expenses") });
  const { data: taxes = [] } = useQuery({ queryKey: ["taxes"], queryFn: () => apiFetch<any[]>("/hotel/taxes") });

  const expMut = useMutation({
    mutationFn: () => apiFetch("/finance/expenses", { method: "POST", body: JSON.stringify({ ...expForm, amount: Number(expForm.amount) }) }),
    onSuccess: () => {
      setExpForm({ category: "Utilities", vendor: "", description: "", amount: "", payment_method: "upi" });
      setMsg("Expense recorded.");
      qc.invalidateQueries({ queryKey: ["expenses"] });
    },
  });

  const settleMut = useMutation({
    mutationFn: () => apiFetch<any>("/finance/settlement", { method: "POST", body: JSON.stringify({ opening_cash: 0, closing_cash_counted: Number(cashCounted || 0) }) }),
    onSuccess: (res) => setMsg(`Daily cash reconciliation saved for ${res.date}. Variance: ${formatINR(res.variance)}`),
  });

  return (
    <AppShell title="Finance, GST & Reconciliation" subtitle="Tax invoices (CGST/SGST/IGST), payments ledger, expenses & daily cash closing">
      <div className="space-y-5">
        {msg && <div className="surface-card px-4 py-2 text-xs">{msg}</div>}

        {/* GST Slabs */}
        <div className="surface-card p-4">
          <h3 className="text-sm font-semibold mb-3">Active GST slabs (configurable — zero hardcoded billing)</h3>
          <div className="grid sm:grid-cols-2 lg:grid-cols-5 gap-2.5 text-xs">
            {taxes.map((t) => (
              <div key={t.id} className="p-3 rounded-lg bg-[var(--surface-muted)]">
                <div className="font-semibold">{t.name}</div>
                <div className="text-[var(--ink-muted)] mt-0.5 tabular">HSN/SAC {t.hsn_sac}</div>
                <div className="mt-1 tabular">CGST {t.cgst_rate}% · SGST {t.sgst_rate}% · IGST {t.igst_rate}%</div>
              </div>
            ))}
          </div>
        </div>

        {/* Invoices & Payments */}
        <div className="grid lg:grid-cols-2 gap-4">
          <div className="surface-card overflow-hidden">
            <div className="px-4 py-3 border-b border-[var(--border)] text-sm font-semibold">GST Invoices ({invoices.length})</div>
            {invoices.length === 0 ? (
              <div className="p-6 text-xs text-[var(--ink-muted)] text-center">Invoices appear automatically upon guest checkout.</div>
            ) : (
              <div className="divide-y divide-[var(--border)]">
                {invoices.map((i) => (
                  <div key={i.id} className="px-4 py-3 flex items-center justify-between text-xs">
                    <div>
                      <div className="font-semibold tabular">{i.invoice_number} · {i.customer_name}</div>
                      <div className="text-[var(--ink-muted)] tabular">Tax {formatINR(i.total_tax)} · {i.status}</div>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="font-semibold tabular">{formatINR(i.grand_total)}</span>
                      <a href={`${API_URL}/finance/invoices/${i.id}/print`} target="_blank" rel="noreferrer" className="text-[#C68B2E] inline-flex items-center gap-1 hover:underline">
                        <FileText className="w-3.5 h-3.5" /> Print
                      </a>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="surface-card overflow-hidden">
            <div className="px-4 py-3 border-b border-[var(--border)] text-sm font-semibold">Verified Payments ({payments.length})</div>
            <div className="divide-y divide-[var(--border)] max-h-72 overflow-y-auto">
              {payments.map((p) => (
                <div key={p.id} className="px-4 py-3 flex items-center justify-between text-xs">
                  <div>
                    <div className="font-semibold tabular">{p.payment_number} · <span className="uppercase">{p.method}</span></div>
                    <div className="text-[var(--ink-muted)]">{p.notes || p.reference_type}</div>
                  </div>
                  <span className="font-semibold tabular text-emerald-700 dark:text-emerald-400">{formatINR(p.amount)}</span>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Log Expense & Daily Cash Reconciliation */}
        <div className="grid lg:grid-cols-3 gap-4">
          <div className="lg:col-span-2 surface-card p-4 space-y-3">
            <h3 className="text-sm font-semibold">Record expense</h3>
            <form onSubmit={(e) => { e.preventDefault(); expMut.mutate(); }} className="grid sm:grid-cols-5 gap-2.5">
              <select className="input-field" value={expForm.category} onChange={(e) => setExpForm({ ...expForm, category: e.target.value })}>
                <option>Utilities</option><option>Groceries</option><option>Laundry</option><option>Salaries</option><option>Maintenance</option><option>Marketing</option>
              </select>
              <input className="input-field" placeholder="Vendor" value={expForm.vendor} onChange={(e) => setExpForm({ ...expForm, vendor: e.target.value })} />
              <input className="input-field" placeholder="Description" value={expForm.description} onChange={(e) => setExpForm({ ...expForm, description: e.target.value })} required />
              <input type="number" step="0.01" className="input-field" placeholder="Amount ₹" value={expForm.amount} onChange={(e) => setExpForm({ ...expForm, amount: e.target.value })} required />
              <button type="submit" className="btn-primary text-xs"><Plus className="w-3.5 h-3.5" /> Add</button>
            </form>
            <div className="divide-y divide-[var(--border)] pt-2">
              {expenses.map((e) => (
                <div key={e.id} className="py-2 flex justify-between text-xs">
                  <span><span className="font-medium">{e.category}</span> — {e.description} <span className="text-[var(--ink-muted)]">({e.expense_date})</span></span>
                  <span className="tabular font-medium text-rose-700 dark:text-rose-400">{formatINR(e.amount)}</span>
                </div>
              ))}
            </div>
          </div>

          <form onSubmit={(e) => { e.preventDefault(); settleMut.mutate(); }} className="surface-card p-4 space-y-3 h-fit">
            <h3 className="text-sm font-semibold">Daily cash reconciliation</h3>
            <p className="text-xs text-[var(--ink-muted)]">Enter physical cash drawer count to compare against verified cash receipts.</p>
            <input type="number" step="0.01" className="input-field w-full" placeholder="Closing cash counted (₹)" value={cashCounted} onChange={(e) => setCashCounted(e.target.value)} required />
            <button type="submit" className="btn-primary w-full text-xs">Close today's register</button>
          </form>
        </div>
      </div>
    </AppShell>
  );
}
