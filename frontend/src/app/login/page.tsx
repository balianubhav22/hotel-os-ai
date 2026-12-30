"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { ArrowRight, Lock, QrCode, ShieldCheck, User } from "lucide-react";
import { useApp } from "@/lib/auth";

const DEV_ROLES = [
  { label: "Owner", u: "owner", p: "HotelOS@2026" },
  { label: "Reception", u: "reception", p: "Recep@2026" },
  { label: "Chef (KDS)", u: "chef", p: "Chef@2026" },
  { label: "Housekeeping", u: "hk", p: "House@2026" },
  { label: "Accountant", u: "accountant", p: "Acct@2026" },
];

export default function LoginPage() {
  const { login } = useApp();
  const router = useRouter();
  const [username, setUsername] = useState("owner");
  const [password, setPassword] = useState("HotelOS@2026");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const user = await login(username, password);
      if (user.permissions.includes("*") || user.permissions.includes("dashboard.view")) {
        router.replace("/dashboard");
      } else if (user.permissions.includes("kds.operate")) {
        router.replace("/kitchen");
      } else if (user.permissions.includes("housekeeping.view")) {
        router.replace("/housekeeping");
      } else {
        router.replace("/maintenance");
      }
    } catch (err: any) {
      setError(err.message || "Sign in failed. Confirm backend is running on port 8000.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen grid lg:grid-cols-12 bg-[var(--bg)]">
      {/* Left Brand Panel */}
      <div className="hidden lg:flex lg:col-span-6 bg-[#121A26] text-white p-12 flex-col justify-between relative overflow-hidden">
        <div
          className="absolute inset-0 opacity-20"
          style={{
            backgroundImage:
              "radial-gradient(circle at 20% 20%, #C68B2E 0%, transparent 45%), radial-gradient(circle at 80% 80%, #1D5EA8 0%, transparent 45%)",
          }}
        />
        <div className="relative z-10 flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-[#C68B2E] text-[#101620] font-bold flex items-center justify-center text-lg">
            H
          </div>
          <div>
            <div className="font-semibold text-lg tracking-tight">Hotel OS AI</div>
            <div className="text-xs text-slate-300">Single-property hospitality operating system</div>
          </div>
        </div>

        <div className="relative z-10 max-w-md space-y-5">
          <h2 className="text-3xl font-semibold leading-tight tracking-tight">
            One unified console for front desk, kitchen, banquet, GST accounts, and AI staff.
          </h2>
          <p className="text-sm text-slate-300 leading-relaxed">
            Built for Indian boutique properties up to 20 rooms with live INR billing, CGST/SGST/IGST slabs,
            overlap-proof bookings, English · हिंदी · ਪੰਜਾਬੀ guest portal, and tool-grounded AI agents.
          </p>
          <div className="grid grid-cols-3 gap-3 pt-2 text-xs text-slate-200">
            <div className="border border-white/15 rounded-lg p-3 bg-white/5">
              <div className="font-semibold text-[#D9A14A]">18 Rooms</div>
              <div className="text-slate-400 mt-0.5">Live PMS matrix</div>
            </div>
            <div className="border border-white/15 rounded-lg p-3 bg-white/5">
              <div className="font-semibold text-[#D9A14A]">9 AI Agents</div>
              <div className="text-slate-400 mt-0.5">Zero raw SQL</div>
            </div>
            <div className="border border-white/15 rounded-lg p-3 bg-white/5">
              <div className="font-semibold text-[#D9A14A]">11 Roles</div>
              <div className="text-slate-400 mt-0.5">Strict RBAC</div>
            </div>
          </div>
        </div>

        <div className="relative z-10 flex items-center justify-between text-xs text-slate-400">
          <span>Default property: Hotel Surya Heritage, Amritsar</span>
          <Link href="/portal/room-204" className="text-[#D9A14A] hover:underline inline-flex items-center gap-1">
            <QrCode className="w-3.5 h-3.5" /> Open Room 204 QR Portal
          </Link>
        </div>
      </div>

      {/* Right Sign-In Form */}
      <div className="lg:col-span-6 flex items-center justify-center p-6 lg:p-12">
        <div className="w-full max-w-md space-y-6">
          <div className="space-y-1">
            <h1 className="text-2xl font-semibold tracking-tight">Sign in to Hotel OS AI</h1>
            <p className="text-sm text-[var(--ink-muted)]">
              Enter your staff username and password to access your role-specific workspace.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="surface-card p-6 space-y-4">
            {error && (
              <div className="text-xs rounded-lg border border-rose-200 bg-rose-50 text-rose-800 px-3 py-2 dark:bg-rose-950/40 dark:border-rose-800 dark:text-rose-200">
                {error}
              </div>
            )}

            <div className="space-y-1.5">
              <label className="text-xs font-medium text-[var(--ink-muted)]">Username or email</label>
              <div className="relative">
                <User className="w-4 h-4 text-[var(--ink-muted)] absolute left-3 top-2.5" />
                <input
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="input-field w-full pl-9"
                  placeholder="owner"
                  required
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-medium text-[var(--ink-muted)]">Password</label>
              <div className="relative">
                <Lock className="w-4 h-4 text-[var(--ink-muted)] absolute left-3 top-2.5" />
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="input-field w-full pl-9"
                  placeholder="••••••••"
                  required
                />
              </div>
            </div>

            <button type="submit" disabled={busy} className="btn-primary w-full py-2.5">
              <span>{busy ? "Signing in..." : "Sign in"}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>

          <div className="surface-card p-4 space-y-2.5">
            <div className="flex items-center gap-1.5 text-xs font-medium text-[var(--ink-muted)]">
              <ShieldCheck className="w-3.5 h-3.5 text-[#C68B2E]" />
              Local development seed accounts (rotate before production)
            </div>
            <div className="flex flex-wrap gap-1.5">
              {DEV_ROLES.map((r) => (
                <button
                  key={r.u}
                  type="button"
                  onClick={() => {
                    setUsername(r.u);
                    setPassword(r.p);
                  }}
                  className="text-xs px-2.5 py-1 rounded-md border border-[var(--border)] hover:bg-[var(--surface-muted)] transition-colors"
                >
                  {r.label}
                </button>
              ))}
            </div>
          </div>

          <div className="text-center lg:hidden">
            <Link href="/portal/room-204" className="text-xs text-[#C68B2E] hover:underline inline-flex items-center gap-1">
              <QrCode className="w-3.5 h-3.5" /> Preview Room 204 QR Guest Portal
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
