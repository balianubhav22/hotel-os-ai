"use client";

import React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckSquare, Square } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

export default function HousekeepingPage() {
  const qc = useQueryClient();
  const { data: tasks = [] } = useQuery({
    queryKey: ["hk-tasks"],
    queryFn: () => apiFetch<any[]>("/housekeeping/tasks"),
    refetchInterval: 10000,
  });

  const actionMut = useMutation({
    mutationFn: ({ id, action, checklist }: { id: string; action: string; checklist?: any[] }) =>
      apiFetch(`/housekeeping/tasks/${id}/action`, {
        method: "POST",
        body: JSON.stringify({ action, checklist }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["hk-tasks"] });
      qc.invalidateQueries({ queryKey: ["rooms"] });
    },
  });

  return (
    <AppShell title="Housekeeping Board" subtitle="Mobile-friendly turnover workflow: auto-created on checkout → checklist → inspection → available">
      <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
        {tasks.map((task) => (
          <div key={task.id} className="surface-card p-4 space-y-3">
            <div className="flex items-start justify-between">
              <div>
                <div className="font-semibold text-base tabular">Room {task.room_number}</div>
                <div className="text-xs text-[var(--ink-muted)] capitalize">
                  {task.task_type.replace("_", " ")} · Assigned: {task.assigned_to_name}
                </div>
              </div>
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-[var(--surface-muted)] capitalize font-medium">
                {task.status.replace("_", " ")}
              </span>
            </div>

            <ul className="space-y-1.5 text-xs">
              {(task.checklist || []).map((c: any, idx: number) => (
                <li
                  key={idx}
                  onClick={() => {
                    if (task.status === "completed") return;
                    const updated = task.checklist.map((item: any, i: number) =>
                      i === idx ? { ...item, done: !item.done } : item
                    );
                    actionMut.mutate({ id: task.id, action: task.status === "pending" ? "start" : "complete", checklist: updated });
                  }}
                  className="flex items-start gap-2 cursor-pointer"
                >
                  {c.done ? <CheckSquare className="w-4 h-4 text-emerald-600 shrink-0" /> : <Square className="w-4 h-4 text-[var(--ink-muted)] shrink-0" />}
                  <span className={c.done ? "line-through text-[var(--ink-muted)]" : ""}>{c.item}</span>
                </li>
              ))}
            </ul>

            <div className="flex gap-2 pt-1">
              {task.status === "pending" && (
                <button onClick={() => actionMut.mutate({ id: task.id, action: "start" })} className="btn-primary text-xs flex-1">
                  Start cleaning
                </button>
              )}
              {task.status === "in_progress" && (
                <button onClick={() => actionMut.mutate({ id: task.id, action: "complete" })} className="btn-primary text-xs flex-1">
                  Submit for inspection
                </button>
              )}
              {task.status === "inspection" && (
                <>
                  <button onClick={() => actionMut.mutate({ id: task.id, action: "approve" })} className="btn-primary text-xs flex-1">
                    Approve (Mark Available)
                  </button>
                  <button onClick={() => actionMut.mutate({ id: task.id, action: "reject" })} className="btn-secondary text-xs">
                    Re-clean
                  </button>
                </>
              )}
            </div>
          </div>
        ))}
      </div>
    </AppShell>
  );
}
