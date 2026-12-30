"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, ShieldAlert } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

export default function GuestsPage() {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState({ full_name: "", phone: "", email: "", city: "", state: "Punjab", nationality: "India" });
  const [docGuestId, setDocGuestId] = useState<string | null>(null);
  const [docType, setDocType] = useState("aadhaar");
  const [docNum, setDocNum] = useState("");

  const { data: guests = [] } = useQuery({
    queryKey: ["guests", search],
    queryFn: () => apiFetch<any[]>(`/guests${search ? `?search=${encodeURIComponent(search)}` : ""}`),
  });

  const addMut = useMutation({
    mutationFn: () => apiFetch("/guests", { method: "POST", body: JSON.stringify(form) }),
    onSuccess: () => {
      setShowAdd(false);
      setForm({ full_name: "", phone: "", email: "", city: "", state: "Punjab", nationality: "India" });
      qc.invalidateQueries({ queryKey: ["guests"] });
    },
  });

  const docMut = useMutation({
    mutationFn: () =>
      apiFetch(`/guests/${docGuestId}/documents`, {
        method: "POST",
        body: JSON.stringify({ document_type: docType, document_number: docNum, verified: true }),
      }),
    onSuccess: () => {
      setDocGuestId(null);
      setDocNum("");
      qc.invalidateQueries({ queryKey: ["guests"] });
    },
  });

  return (
    <AppShell
      title="Guest Directory & ID Compliance"
      subtitle="Fernet-encrypted ID storage · Foreign national Form C tracking · RBAC protected"
      actions={
        <button className="btn-primary text-xs" onClick={() => setShowAdd(!showAdd)}>
          <Plus className="w-3.5 h-3.5" /> Register guest
        </button>
      }
    >
      <div className="space-y-4">
        <input className="input-field w-full max-w-sm" placeholder="Search guest by name, phone, or email..." value={search} onChange={(e) => setSearch(e.target.value)} />

        {showAdd && (
          <form onSubmit={(e) => { e.preventDefault(); addMut.mutate(); }} className="surface-card p-4 grid sm:grid-cols-3 lg:grid-cols-6 gap-3 items-end">
            <input className="input-field" placeholder="Full name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} required />
            <input className="input-field" placeholder="Phone" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} required />
            <input className="input-field" placeholder="Email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
            <input className="input-field" placeholder="City" value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} />
            <input className="input-field" placeholder="Nationality" value={form.nationality} onChange={(e) => setForm({ ...form, nationality: e.target.value })} />
            <button type="submit" className="btn-primary">Save guest</button>
          </form>
        )}

        {docGuestId && (
          <form onSubmit={(e) => { e.preventDefault(); docMut.mutate(); }} className="surface-card p-4 flex flex-wrap gap-3 items-center">
            <span className="text-xs font-semibold">Add encrypted guest ID document:</span>
            <select className="input-field" value={docType} onChange={(e) => setDocType(e.target.value)}>
              <option value="aadhaar">Aadhaar</option>
              <option value="passport">Passport</option>
              <option value="driving_license">Driving License</option>
              <option value="voter_id">Voter ID</option>
              <option value="visa">Visa</option>
            </select>
            <input className="input-field" placeholder="ID Number (encrypted at rest)" value={docNum} onChange={(e) => setDocNum(e.target.value)} required />
            <button type="submit" className="btn-primary text-xs">Encrypt & verify</button>
            <button type="button" onClick={() => setDocGuestId(null)} className="btn-secondary text-xs">Cancel</button>
          </form>
        )}

        <div className="surface-card overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-[var(--surface-muted)] text-left text-[var(--ink-muted)]">
              <tr>
                <th className="px-4 py-2.5">Name</th>
                <th className="px-4 py-2.5">Contact</th>
                <th className="px-4 py-2.5">Origin</th>
                <th className="px-4 py-2.5">Form C</th>
                <th className="px-4 py-2.5">ID Documents</th>
                <th className="px-4 py-2.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {guests.map((g) => (
                <tr key={g.id}>
                  <td className="px-4 py-3 font-medium">{g.full_name}</td>
                  <td className="px-4 py-3"><div>{g.phone}</div><div className="text-[var(--ink-muted)]">{g.email}</div></td>
                  <td className="px-4 py-3">{g.city ? `${g.city}, ` : ""}{g.nationality}</td>
                  <td className="px-4 py-3">
                    {g.c_form_required ? (
                      <span className="inline-flex items-center gap-1 text-amber-700 dark:text-amber-400 font-medium">
                        <ShieldAlert className="w-3.5 h-3.5" /> {g.c_form_status}
                      </span>
                    ) : "—"}
                  </td>
                  <td className="px-4 py-3">
                    {g.documents?.length ? g.documents.map((d: any) => (
                      <span key={d.id} className="inline-block mr-1.5 px-2 py-0.5 rounded bg-[var(--surface-muted)] uppercase text-[10px]">
                        {d.document_type}: {d.number_masked}
                      </span>
                    )) : <span className="text-[var(--ink-muted)]">None recorded</span>}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button onClick={() => setDocGuestId(g.id)} className="text-[#C68B2E] font-medium hover:underline">
                      Add ID
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </AppShell>
  );
}
