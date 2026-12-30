"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, Send, ShieldAlert } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/lib/auth";

interface ChatMsg {
  role: "user" | "assistant";
  agent?: string;
  mode?: string;
  content: string;
  tools?: string[];
  escalated?: boolean;
}

const PROMPTS = [
  "What is our revenue and occupancy this month?",
  "Which restaurant items sell the most?",
  "What inventory should we purchase?",
  "Check room availability for 2 guests tomorrow",
  "Show Darbar Hall banquet packages",
  "Show dirty rooms in housekeeping",
];

function renderInlineMarkdown(text: string) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return (
        <strong key={i} className="font-semibold">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code key={i} className="px-1 py-0.5 rounded bg-black/10 dark:bg-white/10 text-[11px]">
          {part.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={i}>{part}</React.Fragment>;
  });
}

export default function AIWorkforcePage() {
  const { lang } = useApp();
  const qc = useQueryClient();
  const [selectedAgent, setSelectedAgent] = useState("orchestrator");
  const [convId, setConvId] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const [messages, setMessages] = useState<ChatMsg[]>([
    {
      role: "assistant",
      agent: "orchestrator",
      mode: "local_tool_engine",
      content:
        "Welcome to the Hotel OS AI Workforce. Every answer uses authorized read/write tools against your live hotel database — zero fabricated figures, zero raw SQL. Ask me in English, हिंदी, or ਪੰਜਾਬੀ.",
    },
  ]);

  const { data: agents = [] } = useQuery({ queryKey: ["ai-agents"], queryFn: () => apiFetch<any[]>("/ai/agents") });
  const { data: toolLogs = [] } = useQuery({ queryKey: ["ai-tools"], queryFn: () => apiFetch<any[]>("/ai/tool-executions") });
  const { data: escalations = [] } = useQuery({ queryKey: ["ai-esc"], queryFn: () => apiFetch<any[]>("/ai/escalations") });

  const chatMut = useMutation({
    mutationFn: (text: string) =>
      apiFetch<any>("/ai/chat", {
        method: "POST",
        body: JSON.stringify({
          message: text,
          agent_slug: selectedAgent,
          conversation_id: convId,
          language: lang,
        }),
      }),
    onSuccess: (res) => {
      setConvId(res.conversation_id);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          agent: res.agent_slug,
          mode: res.mode,
          content: res.reply,
          tools: (res.tool_calls || []).map((t: any) => t.tool),
          escalated: res.escalated,
        },
      ]);
      qc.invalidateQueries({ queryKey: ["ai-tools"] });
      qc.invalidateQueries({ queryKey: ["ai-esc"] });
    },
  });

  const resolveEscMut = useMutation({
    mutationFn: (id: string) =>
      apiFetch(`/ai/escalations/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: "resolved", resolution_notes: "Handled by staff" }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["ai-esc"] }),
  });

  const send = (text: string) => {
    if (!text.trim()) return;
    setMessages((prev) => [...prev, { role: "user", content: text }]);
    setInput("");
    chatMut.mutate(text);
  };

  return (
    <AppShell title="Central AI Workforce" subtitle="9 specialized agents routed through validated, logged business tools">
      <div className="grid lg:grid-cols-12 gap-4">
        {/* Agent Roster */}
        <div className="lg:col-span-3 space-y-2">
          <div className="text-xs font-semibold text-[var(--ink-muted)] px-1">Specialist agents</div>
          {agents.map((a) => (
            <button
              key={a.slug}
              onClick={() => setSelectedAgent(a.slug)}
              className={`w-full text-left p-3 rounded-xl border text-xs transition-colors ${
                selectedAgent === a.slug
                  ? "bg-[#121A26] text-white border-[#121A26] dark:bg-[#D9A14A] dark:text-[#101620] dark:border-[#D9A14A]"
                  : "surface-card hover:bg-[var(--surface-muted)]"
              }`}
            >
              <div className="font-semibold">{a.name}</div>
              <div className={`mt-0.5 line-clamp-2 ${selectedAgent === a.slug ? "opacity-80" : "text-[var(--ink-muted)]"}`}>
                {a.role_summary}
              </div>
            </button>
          ))}
        </div>

        {/* Chat Console */}
        <div className="lg:col-span-6 surface-card flex flex-col h-[calc(100vh-140px)] min-h-[540px]">
          <div className="px-4 py-3 border-b border-[var(--border)] flex items-center justify-between text-xs">
            <div className="flex items-center gap-2 font-semibold">
              <Bot className="w-4 h-4 text-[#C68B2E]" />
              Routed via: <span className="capitalize">{selectedAgent}</span>
            </div>
            <span className="px-2 py-0.5 rounded-full bg-[var(--surface-muted)] text-[10px]">
              Verified tool engine (add LLM key in Settings for live LLM)
            </span>
          </div>

          <div className="flex-1 overflow-y-auto p-4 space-y-3">
            {messages.map((m, idx) => (
              <div key={idx} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
                <div
                  className={`max-w-[88%] rounded-xl px-3.5 py-2.5 text-xs leading-relaxed whitespace-pre-wrap ${
                    m.role === "user"
                      ? "bg-[#121A26] text-white"
                      : m.escalated
                      ? "bg-amber-50 border border-amber-300 text-amber-950 dark:bg-amber-950/40 dark:text-amber-100"
                      : "bg-[var(--surface-muted)] text-[var(--ink)]"
                  }`}
                >
                  {m.agent && m.role === "assistant" && (
                    <div className="text-[10px] font-semibold uppercase text-[#C68B2E] mb-1">
                      {m.agent} · {m.mode} {m.tools?.length ? `· tools: ${m.tools.join(", ")}` : ""}
                    </div>
                  )}
                  {renderInlineMarkdown(m.content)}
                </div>
              </div>
            ))}
            {chatMut.isPending && (
              <div className="text-xs text-[var(--ink-muted)] italic">Calling authorized hotel tools...</div>
            )}
          </div>

          <div className="px-3 pt-2 flex flex-wrap gap-1.5 border-t border-[var(--border)]">
            {PROMPTS.map((p) => (
              <button key={p} onClick={() => send(p)} className="text-[10px] px-2 py-1 rounded-full border border-[var(--border)] hover:bg-[var(--surface-muted)]">
                {p}
              </button>
            ))}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              send(input);
            }}
            className="p-3 flex gap-2"
          >
            <input
              className="input-field flex-1"
              placeholder="Ask anything in EN / हिंदी / ਪੰਜਾਬੀ..."
              value={input}
              onChange={(e) => setInput(e.target.value)}
            />
            <button type="submit" disabled={chatMut.isPending} className="btn-primary px-4">
              <Send className="w-4 h-4" />
            </button>
          </form>
        </div>

        {/* Audit Trail & Human Escalations */}
        <div className="lg:col-span-3 space-y-4">
          <div className="surface-card p-3.5 space-y-2">
            <div className="flex items-center gap-1.5 text-xs font-semibold">
              <ShieldAlert className="w-3.5 h-3.5 text-amber-600" /> Human escalations ({escalations.filter((e) => e.status === "open").length})
            </div>
            {escalations.length === 0 ? (
              <div className="text-[11px] text-[var(--ink-muted)]">No open escalations.</div>
            ) : (
              escalations.slice(0, 5).map((e) => (
                <div key={e.id} className="p-2 rounded-lg border border-[var(--border)] text-[11px] space-y-1">
                  <div className="font-medium capitalize">{e.agent_slug} · {e.status}</div>
                  <div className="text-[var(--ink-muted)] line-clamp-2">{e.reason}</div>
                  {e.status === "open" && (
                    <button onClick={() => resolveEscMut.mutate(e.id)} className="text-[#C68B2E] font-medium hover:underline">
                      Mark resolved
                    </button>
                  )}
                </div>
              ))
            )}
          </div>

          <div className="surface-card p-3.5 space-y-2">
            <div className="text-xs font-semibold">Recent tool executions</div>
            <div className="space-y-1.5 max-h-72 overflow-y-auto">
              {toolLogs.slice(0, 12).map((t) => (
                <div key={t.id} className="p-2 rounded-md bg-[var(--surface-muted)] text-[11px]">
                  <div className="font-medium">{t.tool_name}</div>
                  <div className="text-[var(--ink-muted)]">{t.agent_slug} · {t.status}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
