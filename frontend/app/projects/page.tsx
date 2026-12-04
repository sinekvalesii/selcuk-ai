"use client";
import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { api, post } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { PageHeader } from "@/components/ui";

type Project = { id: string; name: string; description: string; instructions: string };
type ChatRow = { id: string; title: string; updated_at: string };

export default function Projects() {
  const { data, reload } = useApi<Project[]>("/api/projects");
  const [sel, setSel] = useState<Project | null>(null);
  const { data: chats } = useApi<ChatRow[]>(sel ? `/api/chats?project_id=${sel.id}` : null, [sel?.id]);
  const [form, setForm] = useState({ name: "", description: "", instructions: "" });

  async function save() {
    if (sel) await api(`/api/projects/${sel.id}`, { method: "PUT", body: JSON.stringify(form) });
    else await post("/api/projects", form);
    setSel(null); setForm({ name: "", description: "", instructions: "" }); reload();
  }

  async function newChat() {
    if (!sel) return;
    const c = await post("/api/chats", { project_id: sel.id, title: `${sel.name} sohbeti` });
    location.href = `/?c=${c.id}`;
  }

  return (
    <div className="mx-auto max-w-5xl p-6">
      <PageHeader title="Projelerim" subtitle="Proje talimatları, o projedeki her sohbetin sistem bağlamına eklenir." />
      <div className="grid gap-6 md:grid-cols-[260px_1fr]">
        <div className="space-y-1">
          <button className="btn-ghost w-full justify-start" onClick={() => { setSel(null); setForm({ name: "", description: "", instructions: "" }); }}><Plus className="h-4 w-4" /> Yeni proje</button>
          {data?.map((p) => (
            <button key={p.id} className={`block w-full truncate rounded-lg px-3 py-2 text-left text-sm ${sel?.id === p.id ? "bg-panel-2" : "hover:bg-panel"}`} onClick={() => { setSel(p); setForm(p); }}>{p.name}</button>
          ))}
        </div>
        <div className="card space-y-3">
          <input className="input" placeholder="Proje adı" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          <input className="input" placeholder="Kısa açıklama" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          <textarea className="input min-h-32" placeholder="Talimatlar (ör. 'Yanıtları tablo halinde ver', 'Hedef kitle: lise öğrencileri')" value={form.instructions} onChange={(e) => setForm({ ...form, instructions: e.target.value })} />
          <div className="flex gap-2">
            <button className="btn-primary" disabled={!form.name.trim()} onClick={save}>{sel ? "Kaydet" : "Oluştur"}</button>
            {sel && <button className="btn-ghost" onClick={newChat}>Bu projede sohbet başlat</button>}
            {sel && <button className="btn-danger ml-auto" onClick={async () => { if (confirm("Proje silinsin mi? Sohbetler silinmez.")) { await api(`/api/projects/${sel.id}`, { method: "DELETE" }); setSel(null); reload(); } }}><Trash2 className="h-4 w-4" /> Sil</button>}
          </div>
          {sel && (
            <div className="border-t border-line pt-3">
              <p className="label">Proje sohbetleri</p>
              {chats?.length === 0 && <p className="text-sm text-muted">Henüz sohbet yok.</p>}
              {chats?.map((c) => <a key={c.id} href={`/?c=${c.id}`} className="block rounded px-2 py-1 text-sm hover:bg-panel-2">{c.title}</a>)}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
