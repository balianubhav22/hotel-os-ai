"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { API_URL, apiFetch } from "@/lib/api";

export default function QRCodesPage() {
  const { data: codes = [] } = useQuery({
    queryKey: ["qr-codes"],
    queryFn: () => apiFetch<any[]>("/qr-codes"),
  });

  return (
    <AppShell title="QR Guest Portal Codes" subtitle="Secure zero-PII tokens for rooms, restaurant tables, reception & banquet enquiries">
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
        {codes.map((q) => (
          <div key={q.id} className="surface-card p-4 flex flex-col items-center text-center gap-3">
            <img
              src={`${API_URL}/qr-codes/${q.token}/svg`}
              alt={q.label}
              className="w-40 h-40 rounded-lg border border-[var(--border)] bg-white p-1"
            />
            <div>
              <div className="font-semibold text-sm">{q.label}</div>
              <div className="text-xs text-[var(--ink-muted)] capitalize">{q.qr_type.replace("_", " ")} · {q.scan_count} scans</div>
            </div>
            <Link href={`/portal/${q.token}`} target="_blank" className="btn-secondary w-full text-xs">
              <ExternalLink className="w-3.5 h-3.5" /> Open guest portal
            </Link>
          </div>
        ))}
      </div>
    </AppShell>
  );
}
