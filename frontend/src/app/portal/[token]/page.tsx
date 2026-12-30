"use client";

import React, { use, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Bot, Send, Sparkles, Star, UtensilsCrossed } from "lucide-react";
import { API_URL, formatINR } from "@/lib/api";

export default function GuestPortalPage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = use(params);
  const [lang, setLang] = useState<"en" | "hi" | "pa">("en");
  const [tab, setTab] = useState<"services" | "menu" | "ai" | "feedback">("services");
  const [cart, setCart] = useState<Record<string, number>>({});
  const [msg, setMsg] = useState("");
  const [chatInput, setChatInput] = useState("");
  const [chatLog, setChatLog] = useState<{ role: string; text: string }[]>([]);
  const [rating, setRating] = useState(5);
  const [comment, setComment] = useState("");

  const { data, isLoading, error } = useQuery({
    queryKey: ["portal", token],
    queryFn: async () => {
      const r = await fetch(`${API_URL}/portal/${token}`, { cache: "no-store" });
      if (!r.ok) throw new Error("Invalid or inactive QR code");
      return r.json();
    },
  });

  const reqMut = useMutation({
    mutationFn: async (request_type: string) => {
      const r = await fetch(`${API_URL}/portal/${token}/request`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ request_type, details: `Requested via ${data?.qr?.label} in ${lang}` }),
      });
      return r.json();
    },
    onSuccess: () => setMsg("Request received! Our staff has been notified."),
  });

  const orderMut = useMutation({
    mutationFn: async () => {
      const items = Object.entries(cart)
        .filter(([, q]) => q > 0)
        .map(([menu_item_id, quantity]) => ({ menu_item_id, quantity }));
      const r = await fetch(`${API_URL}/portal/${token}/order`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ items, guest_name: data?.qr?.label || "QR Guest" }),
      });
      if (!r.ok) throw new Error("Could not place order");
      return r.json();
    },
    onSuccess: (res) => {
      setCart({});
      setMsg(`Order ${res.order_number} placed (${formatINR(res.total_amount)}) — sent directly to kitchen!`);
    },
  });

  const chatMut = useMutation({
    mutationFn: async (message: string) => {
      const r = await fetch(`${API_URL}/portal/${token}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message, language: lang }),
      });
      return r.json();
    },
    onSuccess: (res) => setChatLog((prev) => [...prev, { role: "ai", text: res.reply }]),
  });

  const fbMut = useMutation({
    mutationFn: async () => {
      const r = await fetch(`${API_URL}/portal/${token}/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ rating, comment }),
      });
      return r.json();
    },
    onSuccess: () => {
      setComment("");
      setMsg("Thank you for your feedback!");
    },
  });

  if (isLoading) return <div className="min-h-screen flex items-center justify-center text-sm">Loading Guest Portal...</div>;
  if (error || !data) return <div className="min-h-screen flex items-center justify-center text-sm text-rose-600 p-6">QR code not found or expired.</div>;

  const cartTotal = data.menu.reduce((sum: number, i: any) => sum + (cart[i.id] || 0) * i.price, 0);

  return (
    <div className="min-h-screen bg-[#F6F7FA] text-[#172030] pb-16">
      <div className="max-w-lg mx-auto">
        <header className="bg-[#121A26] text-white p-5 rounded-b-2xl shadow-sm space-y-3">
          <div className="flex items-start justify-between">
            <div>
              <div className="text-xs text-[#D9A14A] font-medium">{data.qr.label}</div>
              <h1 className="text-lg font-semibold leading-tight">{data.hotel.name}</h1>
              <div className="text-[11px] text-slate-300 mt-0.5">
                Check-in {data.hotel.check_in_time} · Check-out {data.hotel.check_out_time}
              </div>
            </div>
            <select
              value={lang}
              onChange={(e) => setLang(e.target.value as any)}
              className="bg-white/10 text-white text-xs rounded-md px-2 py-1 border border-white/20 outline-none"
            >
              <option value="en" className="text-black">EN</option>
              <option value="hi" className="text-black">हिंदी</option>
              <option value="pa" className="text-black">ਪੰਜਾਬੀ</option>
            </select>
          </div>
          <div className="grid grid-cols-4 gap-1 bg-white/10 p-1 rounded-xl text-[11px]">
            {([
              ["services", "Services"],
              ["menu", "Menu"],
              ["ai", "AI"],
              ["feedback", "Feedback"],
            ] as const).map(([key, label]) => (
              <button
                key={key}
                onClick={() => setTab(key)}
                className={`py-1.5 rounded-lg font-medium ${tab === key ? "bg-[#C68B2E] text-[#101620]" : "text-slate-200"}`}
              >
                {label}
              </button>
            ))}
          </div>
        </header>

        <div className="p-4 space-y-4">
          {msg && <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs rounded-lg p-3">{msg}</div>}

          {tab === "services" && (
            <div className="grid grid-cols-2 gap-3">
              {[
                { key: "towels", label: lang === "hi" ? "अतिरिक्त तौलिए" : lang === "pa" ? "ਵਾਧੂ ਤੌਲੀਏ" : "Extra Towels" },
                { key: "housekeeping", label: lang === "hi" ? "कमरे की सफाई" : lang === "pa" ? "ਕਮਰੇ ਦੀ ਸਫ਼ਾਈ" : "Room Cleaning" },
                { key: "water", label: lang === "hi" ? "पीने का पानी" : lang === "pa" ? "ਪੀਣ ਵਾਲਾ ਪਾਣੀ" : "Drinking Water" },
                { key: "assistance", label: lang === "hi" ? "रिसेप्शन मदद" : lang === "pa" ? "ਰਿਸੈਪਸ਼ਨ ਮਦਦ" : "Front Desk Help" },
              ].map((s) => (
                <button
                  key={s.key}
                  onClick={() => reqMut.mutate(s.key)}
                  className="bg-white border border-[#E2E6ED] rounded-xl p-4 text-left hover:border-[#C68B2E] transition-colors space-y-1.5"
                >
                  <Sparkles className="w-5 h-5 text-[#C68B2E]" />
                  <div className="font-semibold text-sm">{s.label}</div>
                  <div className="text-[11px] text-slate-500">Tap to request</div>
                </button>
              ))}
            </div>
          )}

          {tab === "menu" && (
            <div className="space-y-3">
              {data.menu.map((item: any) => {
                const displayName = lang === "hi" && item.name_hi ? item.name_hi : lang === "pa" && item.name_pa ? item.name_pa : item.name;
                return (
                  <div key={item.id} className="bg-white border border-[#E2E6ED] rounded-xl p-3.5 flex items-center justify-between gap-3">
                    <div>
                      <div className="font-medium text-sm">{displayName}</div>
                      <div className="text-xs text-slate-500">{formatINR(item.price)} · {item.is_veg ? "Veg" : "Non-Veg"}</div>
                    </div>
                    <div className="flex items-center gap-2">
                      <button onClick={() => setCart((c) => ({ ...c, [item.id]: Math.max(0, (c[item.id] || 0) - 1) }))} className="w-7 h-7 rounded-lg border text-sm">−</button>
                      <span className="w-4 text-center text-xs font-semibold tabular">{cart[item.id] || 0}</span>
                      <button onClick={() => setCart((c) => ({ ...c, [item.id]: (c[item.id] || 0) + 1 }))} className="w-7 h-7 rounded-lg bg-[#121A26] text-white text-sm">+</button>
                    </div>
                  </div>
                );
              })}
              {cartTotal > 0 && (
                <button onClick={() => orderMut.mutate()} className="w-full py-3 rounded-xl bg-[#C68B2E] text-[#101620] font-semibold text-sm flex items-center justify-center gap-2 sticky bottom-4 shadow-md">
                  <UtensilsCrossed className="w-4 h-4" /> Place order ({formatINR(cartTotal)})
                </button>
              )}
            </div>
          )}

          {tab === "ai" && (
            <div className="bg-white border border-[#E2E6ED] rounded-xl p-4 space-y-3">
              <div className="flex items-center gap-2 text-sm font-semibold">
                <Bot className="w-4 h-4 text-[#C68B2E]" /> AI Receptionist
              </div>
              <div className="space-y-2 max-h-72 overflow-y-auto">
                {chatLog.length === 0 && (
                  <p className="text-xs text-slate-500">Ask about check-in timings, restaurant hours, directions to Golden Temple, or room availability.</p>
                )}
                {chatLog.map((c, idx) => (
                  <div key={idx} className={`text-xs p-2.5 rounded-lg whitespace-pre-wrap ${c.role === "user" ? "bg-[#121A26] text-white ml-8" : "bg-slate-100 mr-8"}`}>
                    {c.text}
                  </div>
                ))}
              </div>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!chatInput.trim()) return;
                  const txt = chatInput;
                  setChatLog((prev) => [...prev, { role: "user", text: txt }]);
                  setChatInput("");
                  chatMut.mutate(txt);
                }}
                className="flex gap-2"
              >
                <input className="flex-1 border rounded-lg px-3 py-2 text-xs outline-none" value={chatInput} onChange={(e) => setChatInput(e.target.value)} placeholder="Type your question..." />
                <button type="submit" className="bg-[#121A26] text-white px-3 rounded-lg"><Send className="w-4 h-4" /></button>
              </form>
            </div>
          )}

          {tab === "feedback" && (
            <form onSubmit={(e) => { e.preventDefault(); fbMut.mutate(); }} className="bg-white border border-[#E2E6ED] rounded-xl p-4 space-y-3">
              <div className="font-semibold text-sm">Rate your stay</div>
              <div className="flex gap-2">
                {[1, 2, 3, 4, 5].map((n) => (
                  <button type="button" key={n} onClick={() => setRating(n)}>
                    <Star className={`w-6 h-6 ${n <= rating ? "fill-amber-500 text-amber-500" : "text-slate-300"}`} />
                  </button>
                ))}
              </div>
              <textarea className="w-full border rounded-lg p-2.5 text-xs" rows={3} placeholder="Share a compliment or suggestion..." value={comment} onChange={(e) => setComment(e.target.value)} />
              <button type="submit" className="w-full bg-[#121A26] text-white py-2.5 rounded-lg text-xs font-medium">Submit feedback</button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
