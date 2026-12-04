"use client";
import Link from "next/link";
import { useState } from "react";
import { Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { PageHeader } from "@/components/ui";

type ChatRow = { id: string; title: string; model: string; updated_at: string };

export default function History() {
  const [q, setQ] = useState("");
  const { data, reload } = useApi<ChatRow[]>(`/api/chats?q=${encodeURIComponent(q)}`, [q]);

  async function remove(id: string) {
    if (!confirm("Sohbet silinsin mi?")) return;
    await api(`/api/chats/${id}`, { method: "DELETE" });
    reload();
  }

  return (
    <div className="mx-auto max-w-3xl p-6">
      <PageHeader title="Sohbet Geçmişi" subtitle="Başlıkta ve mesaj içeriklerinde arama yapar." />
      <input className="input mb-4" placeholder="Önceki konuşmalarda ara…" value={q} onChange={(e) => setQ(e.target.value)} />
      <div className="space-y-1">
        {data?.length === 0 && <p className="text-sm text-muted">Sohbet bulunamadı.</p>}
        {data?.map((c) => (
          <div key={c.id} className="flex items-center justify-between rounded-lg px-3 py-2 hover:bg-panel">
            <Link href={`/?c=${c.id}`} className="min-w-0 flex-1">
              <p className="truncate">{c.title}</p>
              <p className="text-xs text-muted">{new Date(c.updated_at).toLocaleString("tr-TR")}{c.model ? ` · ${c.model}` : ""}</p>
            </Link>
            <button className="btn-danger px-2" onClick={() => remove(c.id)} aria-label="Sil"><Trash2 className="h-4 w-4" /></button>
          </div>
        ))}
      </div>
    </div>
  );
}
