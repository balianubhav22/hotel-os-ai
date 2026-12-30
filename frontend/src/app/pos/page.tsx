"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Minus, Plus, Send, ShoppingCart, Trash2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch, formatINR } from "@/lib/api";

export default function POSPage() {
  const qc = useQueryClient();
  const [catId, setCatId] = useState<string>("all");
  const [vegOnly, setVegOnly] = useState(false);
  const [orderType, setOrderType] = useState<"dine_in" | "takeaway" | "delivery" | "room_service">("dine_in");
  const [tableId, setTableId] = useState("");
  const [roomId, setRoomId] = useState("");
  const [postToFolio, setPostToFolio] = useState(true);
  const [guestName, setGuestName] = useState("Walk-in Guest");
  const [instructions, setInstructions] = useState("");
  const [cart, setCart] = useState<{ item: any; qty: number }[]>([]);
  const [notice, setNotice] = useState("");

  const { data: categories = [] } = useQuery({ queryKey: ["menu-cats"], queryFn: () => apiFetch<any[]>("/restaurant/categories") });
  const { data: menu = [] } = useQuery({ queryKey: ["menu-items"], queryFn: () => apiFetch<any[]>("/restaurant/menu") });
  const { data: tables = [] } = useQuery({ queryKey: ["tables"], queryFn: () => apiFetch<any[]>("/restaurant/tables") });
  const { data: rooms = [] } = useQuery({ queryKey: ["rooms"], queryFn: () => apiFetch<any[]>("/rooms") });
  const { data: orders = [] } = useQuery({ queryKey: ["rest-orders"], queryFn: () => apiFetch<any[]>("/restaurant/orders") });

  const addToCart = (item: any) => {
    setCart((prev) => {
      const idx = prev.findIndex((c) => c.item.id === item.id);
      if (idx >= 0) {
        const copy = [...prev];
        copy[idx] = { ...copy[idx], qty: copy[idx].qty + 1 };
        return copy;
      }
      return [...prev, { item, qty: 1 }];
    });
  };

  const updateQty = (id: string, delta: number) => {
    setCart((prev) =>
      prev.map((c) => (c.item.id === id ? { ...c, qty: c.qty + delta } : c)).filter((c) => c.qty > 0)
    );
  };

  const orderMut = useMutation({
    mutationFn: () =>
      apiFetch<any>("/restaurant/orders", {
        method: "POST",
        body: JSON.stringify({
          order_type: orderType,
          table_id: orderType === "dine_in" ? tableId || tables[0]?.id : null,
          room_id: orderType === "room_service" ? roomId || occupiedRooms[0]?.id : null,
          guest_name: guestName,
          instructions,
          post_to_room_folio: orderType === "room_service" && postToFolio,
          items: cart.map((c) => ({ menu_item_id: c.item.id, quantity: c.qty })),
        }),
      }),
    onSuccess: (res) => {
      setNotice(`Order ${res.order_number} sent to Kitchen (${res.ticket_number})${res.posted_to_folio ? " & posted to room folio" : ""}.`);
      setCart([]);
      setInstructions("");
      qc.invalidateQueries({ queryKey: ["rest-orders"] });
    },
    onError: (e: any) => setNotice(e.message),
  });

  const payMut = useMutation({
    mutationFn: ({ id, method }: { id: string; method: string }) =>
      apiFetch(`/restaurant/orders/${id}/pay`, { method: "POST", body: JSON.stringify({ method }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["rest-orders"] }),
  });

  const occupiedRooms = rooms.filter((r) => r.status === "occupied");
  const filteredMenu = menu.filter((i) => (catId === "all" || i.category_id === catId) && (!vegOnly || i.is_veg));
  const subtotal = cart.reduce((s, c) => s + c.item.price * c.qty, 0);
  const gstEst = subtotal * 0.05;

  return (
    <AppShell title="Restaurant POS" subtitle="Saffron Courtyard — Dine-in, takeaway, delivery & room service posted directly to guest folios">
      {notice && <div className="mb-4 surface-card px-4 py-2 text-xs">{notice}</div>}
      <div className="grid lg:grid-cols-12 gap-5">
        {/* Menu Browser */}
        <div className="lg:col-span-8 space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <button onClick={() => setCatId("all")} className={`px-3 py-1.5 rounded-lg text-xs border ${catId === "all" ? "bg-[#121A26] text-white border-[#121A26]" : "border-[var(--border)]"}`}>
              All
            </button>
            {categories.map((c) => (
              <button key={c.id} onClick={() => setCatId(c.id)} className={`px-3 py-1.5 rounded-lg text-xs border ${catId === c.id ? "bg-[#121A26] text-white border-[#121A26]" : "border-[var(--border)]"}`}>
                {c.name}
              </button>
            ))}
            <label className="ml-auto inline-flex items-center gap-1.5 text-xs cursor-pointer">
              <input type="checkbox" checked={vegOnly} onChange={(e) => setVegOnly(e.target.checked)} />
              Veg only
            </label>
          </div>

          <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-3">
            {filteredMenu.map((item) => (
              <button
                key={item.id}
                disabled={!item.is_available}
                onClick={() => addToCart(item)}
                className="surface-card p-3.5 text-left hover:border-[#C68B2E] transition-colors disabled:opacity-45"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="font-medium text-sm leading-snug">{item.name}</div>
                  <span className={`w-2.5 h-2.5 rounded-sm shrink-0 mt-1 border ${item.is_veg ? "border-emerald-600 bg-emerald-500" : "border-rose-600 bg-rose-500"}`} />
                </div>
                <div className="text-[11px] text-[var(--ink-muted)] mt-1 line-clamp-2">{item.description}</div>
                <div className="flex items-center justify-between mt-3">
                  <span className="font-semibold text-sm tabular">{formatINR(item.price)}</span>
                  <span className="text-[11px] text-[var(--ink-muted)]">~{item.prep_time_minutes} min</span>
                </div>
              </button>
            ))}
          </div>

          {/* Recent Bills */}
          <div className="surface-card overflow-hidden">
            <div className="px-4 py-3 border-b border-[var(--border)] text-sm font-semibold">Recent orders</div>
            <div className="divide-y divide-[var(--border)]">
              {orders.slice(0, 6).map((o) => (
                <div key={o.id} className="px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div>
                    <div className="font-medium tabular">{o.order_number} · {o.order_type.replace("_", " ")} {o.room_number ? `(Rm ${o.room_number})` : o.table_number ? `(${o.table_number})` : ""}</div>
                    <div className="text-[var(--ink-muted)]">{o.items.map((it: any) => `${it.item_name} ×${it.quantity}`).join(", ")}</div>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="font-semibold tabular">{formatINR(o.total_amount)}</span>
                    <span className="px-2 py-0.5 rounded-full bg-[var(--surface-muted)] capitalize">{o.payment_status.replace("_", " ")}</span>
                    {o.payment_status === "unpaid" && (
                      <button onClick={() => payMut.mutate({ id: o.id, method: "upi" })} className="text-[#C68B2E] font-medium hover:underline">
                        Mark paid (UPI)
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Cart & KOT Composer */}
        <div className="lg:col-span-4">
          <div className="surface-card p-4 sticky top-20 space-y-4">
            <div className="flex items-center gap-2 font-semibold text-sm">
              <ShoppingCart className="w-4 h-4 text-[#C68B2E]" /> Current ticket
            </div>

            <div className="grid grid-cols-2 gap-1.5 text-xs">
              {(["dine_in", "takeaway", "delivery", "room_service"] as const).map((ot) => (
                <button
                  key={ot}
                  onClick={() => setOrderType(ot)}
                  className={`py-1.5 rounded-md border capitalize ${orderType === ot ? "bg-[#121A26] text-white border-[#121A26]" : "border-[var(--border)]"}`}
                >
                  {ot.replace("_", " ")}
                </button>
              ))}
            </div>

            {orderType === "dine_in" && (
              <select className="input-field w-full" value={tableId || tables[0]?.id || ""} onChange={(e) => setTableId(e.target.value)}>
                {tables.map((tb) => (
                  <option key={tb.id} value={tb.id}>Table {tb.table_number} ({tb.section}, {tb.status})</option>
                ))}
              </select>
            )}

            {orderType === "room_service" && (
              <div className="space-y-2">
                <select className="input-field w-full" value={roomId || occupiedRooms[0]?.id || ""} onChange={(e) => setRoomId(e.target.value)}>
                  {occupiedRooms.length === 0 ? <option value="">No occupied rooms</option> : occupiedRooms.map((r) => (
                    <option key={r.id} value={r.id}>Room {r.room_number} ({r.room_type_name})</option>
                  ))}
                </select>
                <label className="flex items-center gap-2 text-xs cursor-pointer">
                  <input type="checkbox" checked={postToFolio} onChange={(e) => setPostToFolio(e.target.checked)} />
                  Post charge directly to Guest Room Folio
                </label>
              </div>
            )}

            <input className="input-field w-full" placeholder="Guest name" value={guestName} onChange={(e) => setGuestName(e.target.value)} />

            <div className="border-t border-b border-[var(--border)] py-3 space-y-2 max-h-64 overflow-y-auto">
              {cart.length === 0 ? (
                <div className="text-xs text-[var(--ink-muted)] text-center py-6">Tap menu items to add to order.</div>
              ) : (
                cart.map((c) => (
                  <div key={c.item.id} className="flex items-center justify-between gap-2 text-xs">
                    <div className="min-w-0 flex-1">
                      <div className="font-medium truncate">{c.item.name}</div>
                      <div className="text-[var(--ink-muted)] tabular">{formatINR(c.item.price)} each</div>
                    </div>
                    <div className="flex items-center gap-1">
                      <button onClick={() => updateQty(c.item.id, -1)} className="p-1 rounded border border-[var(--border)]"><Minus className="w-3 h-3" /></button>
                      <span className="w-5 text-center tabular font-medium">{c.qty}</span>
                      <button onClick={() => updateQty(c.item.id, 1)} className="p-1 rounded border border-[var(--border)]"><Plus className="w-3 h-3" /></button>
                      <button onClick={() => updateQty(c.item.id, -c.qty)} className="p-1 text-rose-600"><Trash2 className="w-3 h-3" /></button>
                    </div>
                  </div>
                ))
              )}
            </div>

            <textarea className="input-field w-full text-xs" rows={2} placeholder="Kitchen notes (e.g., less spicy, Jain)" value={instructions} onChange={(e) => setInstructions(e.target.value)} />

            <div className="space-y-1 text-xs">
              <div className="flex justify-between"><span>Subtotal</span><span className="tabular">{formatINR(subtotal)}</span></div>
              <div className="flex justify-between text-[var(--ink-muted)]"><span>Est. Restaurant GST (5%)</span><span className="tabular">{formatINR(gstEst)}</span></div>
              <div className="flex justify-between text-sm font-semibold pt-1 border-t border-[var(--border)]">
                <span>Total</span><span className="tabular">{formatINR(subtotal + gstEst)}</span>
              </div>
            </div>

            <button
              disabled={cart.length === 0 || orderMut.isPending}
              onClick={() => orderMut.mutate()}
              className="btn-primary w-full py-2.5"
            >
              <Send className="w-4 h-4" /> Send KOT to Kitchen
            </button>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
