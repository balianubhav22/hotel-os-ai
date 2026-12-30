"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

export default function StaffPage() {
  const qc = useQueryClient();
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState({ full_name: "", email: "", username: "", password: "", role_name: "Receptionist", department: "Front Office" });
  const [msg, setMsg] = useState("");

  const { data: employees = [] } = useQuery({ queryKey: ["employees"], queryFn: () => apiFetch<any[]>("/staff/employees") });
  const { data: roles = [] } = useQuery({ queryKey: ["roles"], queryFn: () => apiFetch<any[]>("/staff/roles") });

  const addMut = useMutation({
    mutationFn: () => apiFetch("/staff/employees", { method: "POST", body: JSON.stringify(form) }),
    onSuccess: () => {
      setShowAdd(false);
      setMsg("Staff account created.");
      qc.invalidateQueries({ queryKey: ["employees"] });
    },
    onError: (e: any) => setMsg(e.message),
  });

  const attMut = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) => apiFetch(`/staff/attendance/${id}?status=${status}`, { method: "POST" }),
    onSuccess: () => setMsg("Attendance updated for today."),
  });

  return (
    <AppShell
      title="Staff & Role Permissions"
      subtitle="11-role RBAC isolating sensitive financial records and guest identity documents"
      actions={
        <button className="btn-primary text-xs" onClick={() => setShowAdd(!showAdd)}>
          <Plus className="w-3.5 h-3.5" /> Add employee
        </button>
      }
    >
      <div className="space-y-5">
        {msg && <div className="surface-card px-4 py-2 text-xs">{msg}</div>}

        {showAdd && (
          <form onSubmit={(e) => { e.preventDefault(); addMut.mutate(); }} className="surface-card p-4 grid sm:grid-cols-3 lg:grid-cols-6 gap-2.5">
            <input className="input-field" placeholder="Full name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} required />
            <input className="input-field" placeholder="Email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required />
            <input className="input-field" placeholder="Username" value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} required />
            <input type="password" className="input-field" placeholder="Password (6+)" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required />
            <select className="input-field" value={form.role_name} onChange={(e) => setForm({ ...form, role_name: e.target.value })}>
              {roles.map((r) => <option key={r.id} value={r.name}>{r.name}</option>)}
            </select>
            <button type="submit" className="btn-primary text-xs">Create</button>
          </form>
        )}

        <div className="surface-card overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-[var(--surface-muted)] text-left text-[var(--ink-muted)]">
              <tr>
                <th className="px-4 py-2.5">Code</th>
                <th className="px-4 py-2.5">Employee</th>
                <th className="px-4 py-2.5">Department</th>
                <th className="px-4 py-2.5">Role(s)</th>
                <th className="px-4 py-2.5 text-right">Today's attendance</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {employees.map((e) => (
                <tr key={e.id}>
                  <td className="px-4 py-3 tabular font-medium">{e.employee_code}</td>
                  <td className="px-4 py-3"><div className="font-medium">{e.full_name}</div><div className="text-[var(--ink-muted)]">{e.email}</div></td>
                  <td className="px-4 py-3">{e.department}</td>
                  <td className="px-4 py-3">{e.roles.join(", ")}</td>
                  <td className="px-4 py-3 text-right space-x-2">
                    <button onClick={() => attMut.mutate({ id: e.id, status: "present" })} className="text-emerald-700 dark:text-emerald-400 hover:underline">Present</button>
                    <button onClick={() => attMut.mutate({ id: e.id, status: "leave" })} className="text-amber-700 dark:text-amber-400 hover:underline">Leave</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-3">
          {roles.map((r) => (
            <div key={r.id} className="surface-card p-3.5 text-xs">
              <div className="font-semibold">{r.name}</div>
              <div className="text-[var(--ink-muted)] mt-1">{r.permissions.length} permissions assigned</div>
            </div>
          ))}
        </div>
      </div>
    </AppShell>
  );
}
