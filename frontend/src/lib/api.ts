export const API_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";
export const WS_URL =
  process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/api/v1/ws";

const TOKEN_KEY = "hotel_os_token";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string) {
  if (typeof window !== "undefined") {
    localStorage.setItem(TOKEN_KEY, token);
  }
}

export function clearToken() {
  if (typeof window !== "undefined") {
    localStorage.removeItem(TOKEN_KEY);
  }
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function apiFetch<T = any>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string>),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  const res = await fetch(`${API_URL}${path}`, {
    ...options,
    headers,
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      detail = data.detail || detail;
    } catch {
      /* ignore parse errors */
    }
    if (res.status === 401 && typeof window !== "undefined" && !path.includes("/auth/login")) {
      clearToken();
    }
    throw new ApiError(res.status, detail);
  }
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) {
    return res.json();
  }
  return (await res.text()) as unknown as T;
}

export function formatINR(value: number | string | null | undefined): string {
  const num = Number(value || 0);
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: num % 1 === 0 ? 0 : 2,
  }).format(num);
}

export const ROOM_STATUS_META: Record<
  string,
  { label: string; bg: string; text: string; dot: string }
> = {
  available: {
    label: "Available",
    bg: "bg-emerald-50 border-emerald-200 dark:bg-emerald-950/50 dark:border-emerald-800",
    text: "text-emerald-800 dark:text-emerald-300",
    dot: "bg-emerald-600",
  },
  occupied: {
    label: "Occupied",
    bg: "bg-blue-50 border-blue-200 dark:bg-blue-950/50 dark:border-blue-800",
    text: "text-blue-800 dark:text-blue-300",
    dot: "bg-blue-600",
  },
  reserved: {
    label: "Reserved",
    bg: "bg-amber-50 border-amber-200 dark:bg-amber-950/50 dark:border-amber-800",
    text: "text-amber-800 dark:text-amber-300",
    dot: "bg-amber-600",
  },
  cleaning: {
    label: "Cleaning",
    bg: "bg-sky-50 border-sky-200 dark:bg-sky-950/50 dark:border-sky-800",
    text: "text-sky-800 dark:text-sky-300",
    dot: "bg-sky-600",
  },
  dirty: {
    label: "Dirty",
    bg: "bg-rose-50 border-rose-200 dark:bg-rose-950/50 dark:border-rose-800",
    text: "text-rose-800 dark:text-rose-300",
    dot: "bg-rose-600",
  },
  maintenance: {
    label: "Maintenance",
    bg: "bg-orange-50 border-orange-200 dark:bg-orange-950/50 dark:border-orange-800",
    text: "text-orange-800 dark:text-orange-300",
    dot: "bg-orange-600",
  },
  out_of_service: {
    label: "Out of service",
    bg: "bg-slate-100 border-slate-300 dark:bg-slate-800 dark:border-slate-700",
    text: "text-slate-700 dark:text-slate-300",
    dot: "bg-slate-500",
  },
};
