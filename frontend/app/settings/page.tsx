"use client";
import { useState } from "react";
import { LogOut, Pencil, RefreshCw, Trash2 } from "lucide-react";
import { api, post } from "@/lib/api";
import { useApi, useProviders } from "@/lib/hooks";
import { Labels, PageHeader, StatusDot } from "@/components/ui";
import CloudSettings from "@/components/CloudSettings";

type Mem = { id: string; content: string; category: string; created_at: string };

export default function Settings() {
  const { providers, reload, loading } = useProviders();
  const { data: memory, reload: reloadMem } = useApi<Mem[]>("/api/memory");
  const [newMem, setNewMem] = useState("");
  const [editing, setEditing] = useState<Mem | null>(null);

  async function toggle(id: string, enabled: boolean) {
    await post(`/api/providers/${id}`, { enabled });
    reload();
  }

  return (
    <div className="mx-auto max-w-4xl space-y-10 p-6">
      <PageHeader title="Ayarlar" right={<button className="btn-ghost" onClick={async () => { await post("/api/auth/logout"); location.href = "/login"; }}><LogOut className="h-4 w-4" /> Çıkış</button>} />

      <section>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="font-semibold">Modüller (AI Provider Manager)</h2>
          <button className="btn-ghost" onClick={reload} disabled={loading}><RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} /> Yenile</button>
        </div>
        <p className="mb-3 text-xs text-muted">Her modül bağımsızdır; biri çalışmazsa diğerleri etkilenmez. Ücretli sağlayıcı yoktur ve kendiliğinden ücretli servise geçiş yapılmaz.</p>
        <div className="space-y-2">
          {providers.filter((p) => !p.id.startsWith("cloud-")).map((p) => (
            <div key={p.id} className="card flex flex-wrap items-start gap-3 py-3">
              <StatusDot ok={p.available} />
              <div className="min-w-0 flex-1">
                <p className="font-medium">{p.name}</p>
                <p className="text-xs text-muted">{p.detail}</p>
                {!p.available && p.enabled && p.setup_hint && <p className="mt-1 text-xs">{p.setup_hint}</p>}
                <div className="mt-2"><Labels labels={p.labels} /></div>
              </div>
              {p.id !== "files" && (
                <label className="flex cursor-pointer items-center gap-2 text-xs text-muted">
                  <input type="checkbox" className="accent-accent" checked={p.enabled} onChange={(e) => toggle(p.id, e.target.checked)} /> Açık
                </label>
              )}
            </div>
          ))}
        </div>
      </section>

      <CloudSettings onChange={reload} />

      <section>
        <h2 className="mb-1 font-semibold">Hafıza</h2>
        <p className="mb-3 text-xs text-muted">Selçuk AI yalnızca burada gördüğün bilgileri hatırlar. Her kayıt her sohbetin bağlamına eklenir; düzenleyebilir veya silebilirsin.</p>
        <div className="mb-3 flex gap-2">
          <input className="input" placeholder="Hatırlanacak bilgi (ör. 'Yanıtları kısa ve net ver')" value={newMem} onChange={(e) => setNewMem(e.target.value)} />
          <button className="btn-primary" disabled={!newMem.trim()} onClick={async () => { await post("/api/memory", { content: newMem }); setNewMem(""); reloadMem(); }}>Ekle</button>
        </div>
        <div className="space-y-1">
          {memory?.length === 0 && <p className="text-sm text-muted">Hafıza boş.</p>}
          {memory?.map((m) => (
            <div key={m.id} className="flex items-center gap-2 rounded-lg px-3 py-2 hover:bg-panel">
              {editing?.id === m.id ? (
                <>
                  <input className="input" value={editing.content} onChange={(e) => setEditing({ ...editing, content: e.target.value })} />
                  <button className="btn-primary" onClick={async () => { await api(`/api/memory/${m.id}`, { method: "PUT", body: JSON.stringify({ content: editing.content, category: m.category }) }); setEditing(null); reloadMem(); }}>Kaydet</button>
                </>
              ) : (
                <>
                  <p className="flex-1 text-sm">{m.content}</p>
                  <button className="btn-ghost px-2" onClick={() => setEditing(m)} aria-label="Düzenle"><Pencil className="h-4 w-4" /></button>
                  <button className="btn-danger px-2" onClick={async () => { await api(`/api/memory/${m.id}`, { method: "DELETE" }); reloadMem(); }} aria-label="Sil"><Trash2 className="h-4 w-4" /></button>
                </>
              )}
            </div>
          ))}
        </div>
        {!!memory?.length && <button className="btn-danger mt-3" onClick={async () => { if (confirm("Tüm hafıza silinsin mi?")) { await api("/api/memory", { method: "DELETE" }); reloadMem(); } }}>Tüm hafızayı sil</button>}
      </section>

      <p className="text-center text-xs text-muted">Selçuk AI · selcukyus · M. Selçuk</p>
    </div>
  );
}
