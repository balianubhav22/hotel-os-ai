"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useApp } from "@/lib/auth";

export default function HomePage() {
  const { user, loading } = useApp();
  const router = useRouter();

  useEffect(() => {
    if (!loading) {
      if (!user) {
        router.replace("/login");
      } else if (user.permissions.includes("*") || user.permissions.includes("dashboard.view")) {
        router.replace("/dashboard");
      } else if (user.permissions.includes("kds.operate")) {
        router.replace("/kitchen");
      } else if (user.permissions.includes("housekeeping.view")) {
        router.replace("/housekeeping");
      } else {
        router.replace("/maintenance");
      }
    }
  }, [user, loading, router]);

  return (
    <div className="min-h-screen flex items-center justify-center text-sm text-[var(--ink-muted)]">
      Opening Hotel OS AI...
    </div>
  );
}
