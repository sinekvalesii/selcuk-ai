"use client";
import Link from "next/link";
import { useState } from "react";
import { Loader2, MessageSquare, Trash2, Upload } from "lucide-react";
import { api, formatBytes, post } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { PageHeader } from "@/components/ui";

type FileRow = { id: string; filename: string; kind: string; size: number; analysis: any; text_chars: number; created_at: string };

export default function Files() {
  const { data, reload } = useApi<FileRow[]>("/api/files");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [open, setOpen] = useState<(FileRow & { text: string }) | null>(null);

  async function upload(list: FileList | null) {
    if (!list) return;
    setBusy(true); setError("");
    try {
      for (const f of Array.from(list)) {
        const fd = new FormData();
        fd.append("file", f);
        await post("/api/files", fd);
      }
    } catch (e: any) { setError(e.message); } finally { setBusy(false); reload(); }
  }

  async function askAbout(f: FileRow) {
    const chat = await post("/api/chats", { title: f.filename });
    sessionStorage.setItem(`attach:${chat.id}`, JSON.stringify([{ id: f.id, filename: f.filename }]));
    location.href = `/?c=${chat.id}`;
  }

  return (
    <div className="mx-auto max-w-5xl p-6">
      <PageHeader title="Dosyalarım" subtitle="PDF, DOCX, XLSX, CSV, TXT, JSON, JPG, PNG, MP3, MP4. Yalnızca gerçekten okunabilen içerik çıkarılır." />
      <label className="btn-ghost mb-4 w-full cursor-pointer border border-dashed border-line py-6">
        {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />} Dosya yükle
        <input type="file" multiple hidden onChange={(e) => { upload(e.target.files); e.target.value = ""; }} />
      </label>
      {error && <p className="mb-4 text-sm text-err">{error}</p>}
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="space-y-1">
          {data?.length === 0 && <p className="text-sm text-muted">Henüz dosya yok.</p>}
          {data?.map((f) => (
            <div key={f.id} className={`flex items-center gap-2 rounded-lg px-3 py-2 hover:bg-panel ${open?.id === f.id ? "bg-panel" : ""}`}>
              <button className="min-w-0 flex-1 text-left" onClick={async () => setOpen(await api(`/api/files/${f.id}`))}>
                <p className="truncate">{f.filename}</p>
                <p className="text-xs text-muted">{f.kind.toUpperCase()} · {formatBytes(f.size)} · {f.text_chars.toLocaleString("tr-TR")} karakter metin</p>
              </button>
              <button className="btn-ghost px-2" title="Bu dosya hakkında sor" onClick={() => askAbout(f)}><MessageSquare className="h-4 w-4" /></button>
              <button className="btn-danger px-2" onClick={async () => { await api(`/api/files/${f.id}`, { method: "DELETE" }); reload(); }} aria-label="Sil"><Trash2 className="h-4 w-4" /></button>
            </div>
          ))}
        </div>
        {open && (
          <div className="card min-w-0 space-y-3 text-sm">
            <div className="flex items-center justify-between"><p className="font-medium">{open.filename}</p><Link className="text-xs text-accent" href={`/api/files/${open.id}/raw`} target="_blank">Orijinal</Link></div>
            <Analysis a={open.analysis} />
            {open.text ? <pre className="max-h-96 overflow-auto whitespace-pre-wrap rounded bg-panel-2 p-3 text-xs">{open.text.slice(0, 20000)}</pre> : <p className="text-muted">Metin çıkarılamadı.</p>}
          </div>
        )}
      </div>
    </div>
  );
}

function Analysis({ a }: { a: any }) {
  if (!a) return null;
  const tables = a.sheets ?? (a.stats ? [{ name: "Tablo", rows: a.rows, stats: a.stats }] : []);
  return (
    <div className="space-y-2">
      {a.pages !== undefined && <p>Sayfa: {a.pages}{a.empty_pages ? ` · metinsiz sayfa: ${a.empty_pages}` : ""}</p>}
      {a.note && <p className="text-warn">{a.note}</p>}
      {a.transcript_note && <p className="text-warn">{a.transcript_note}</p>}
      {a.duration_s !== undefined && <p>Süre: {a.duration_s.toFixed(1)} sn</p>}
      {tables.map((t: any) => t.stats && (
        <div key={t.name} className="overflow-x-auto">
          <p className="mb-1 text-xs text-muted">{t.name} · {t.rows} satır</p>
          <table className="w-full text-xs">
            <thead><tr className="text-muted"><th className="text-left">Sütun</th><th>Tür</th><th>Dolu</th><th>Min</th><th>Max</th><th>Ort.</th><th>Toplam</th></tr></thead>
            <tbody>{t.stats.map((s: any) => (
              <tr key={s.column} className="border-t border-line"><td>{s.column}</td><td>{s.type}</td><td>{s.non_empty}</td><td>{s.min ?? "-"}</td><td>{s.max ?? "-"}</td><td>{s.mean ?? "-"}</td><td>{s.sum ?? "-"}</td></tr>
            ))}</tbody>
          </table>
        </div>
      ))}
    </div>
  );
}
