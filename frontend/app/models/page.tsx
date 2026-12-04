"use client";
import { useState } from "react";
import { Check, Download, Loader2, Star, Trash2 } from "lucide-react";
import { api, formatBytes, post, stream } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { PageHeader, StatusDot } from "@/components/ui";

type Installed = { name: string; size_bytes: number; family: string; parameter_size: string; quantization: string; loaded: boolean };
type Rec = { tag: string; family: string; params: string; size_gb: number; license: string; use: string; fits: boolean; reason: string; vision?: boolean };

export default function Models() {
  const { data: lib, reload } = useApi<{ connected: boolean; models: Installed[]; cloud: { name: string; id: string; provider: string; context?: number }[]; default: string }>("/api/models");
  const { data: hw } = useApi<{ hardware: any; recommendations: { budget_gb: number; llm: Rec[]; media: any[]; suggested_default: string; alternatives: string[]; speech: any[] } }>("/api/hardware");
  const [pulling, setPulling] = useState<Record<string, string>>({});
  const [custom, setCustom] = useState("");
  const [error, setError] = useState("");
  const installed = new Set(lib?.models.map((m) => m.name));

  async function pull(name: string) {
    setError("");
    setPulling((p) => ({ ...p, [name]: "Başlıyor…" }));
    try {
      await stream("/api/models/pull", { name }, (ev) => {
        if (ev.type === "progress") setPulling((p) => ({ ...p, [name]: `${ev.status}${ev.percent != null ? ` %${ev.percent}` : ""}` }));
        if (ev.type === "error") setError(`${name}: ${ev.text}`);
      });
    } catch (e: any) { setError(e.message); }
    setPulling((p) => { const { [name]: _, ...rest } = p; return rest; });
    reload();
  }

  return (
    <div className="mx-auto max-w-5xl space-y-8 p-6">
      <PageHeader title="Model Kütüphanesi" subtitle="Kurulu modeller Ollama'dan canlı okunur. Öneriler sunucunun donanımına göre hesaplanır." />
      {error && <p className="rounded-lg border border-err/30 bg-err/5 px-3 py-2 text-sm text-err">{error}</p>}

      <section>
        <h2 className="mb-3 flex items-center gap-2 font-semibold"><StatusDot ok={!!lib?.connected} /> Kurulu modeller</h2>
        {lib && !lib.connected && <p className="text-sm text-err">Ollama'ya bağlanılamadı.</p>}
        {lib?.connected && lib.models.length === 0 && <p className="text-sm text-muted">Kurulu model yok — aşağıdan indir.</p>}
        <div className="space-y-2">
          {lib?.models.map((m) => (
            <div key={m.name} className="card flex flex-wrap items-center gap-3 py-3">
              <div className="min-w-0 flex-1">
                <p className="font-medium">{m.name} {lib.default === m.name && <span className="ml-1 rounded bg-accent/15 px-1.5 py-0.5 text-[11px] text-accent">varsayılan</span>}</p>
                <p className="text-xs text-muted">{m.family} · {m.parameter_size} · {m.quantization} · {formatBytes(m.size_bytes)} · Yerel {m.loaded ? "· belleğe yüklü" : ""}</p>
              </div>
              {lib.default !== m.name && <button className="btn-ghost" onClick={async () => { await post("/api/models/default", { name: m.name }); reload(); }}><Star className="h-4 w-4" /> Varsayılan yap</button>}
              <button className="btn-danger" onClick={async () => { if (confirm(`${m.name} silinsin mi?`)) { await api(`/api/models/${encodeURIComponent(m.name)}`, { method: "DELETE" }); reload(); } }}><Trash2 className="h-4 w-4" /></button>
            </div>
          ))}
        </div>
        <div className="mt-3 flex gap-2">
          <input className="input" placeholder="Herhangi bir Ollama model etiketi (ör. qwen3.5:9b)" value={custom} onChange={(e) => setCustom(e.target.value.trim())} />
          <button className="btn-primary" disabled={!custom || !!pulling[custom]} onClick={() => pull(custom)}><Download className="h-4 w-4" /> İndir</button>
        </div>
      </section>

      {!!lib?.cloud?.length && (
        <section>
          <h2 className="mb-1 font-semibold">Ücretsiz bulut modelleri</h2>
          <p className="mb-3 text-xs text-muted">Kota sınırlı. Ayarlar'dan yönetilir; kota dolunca yerel modele geçilir.</p>
          <div className="space-y-1">
            {lib.cloud.map((m) => (
              <div key={m.name} className="flex flex-wrap items-center gap-2 rounded-lg px-3 py-2 hover:bg-panel">
                <p className="flex-1 text-sm">{m.id} <span className="text-xs text-muted">· {m.provider}{m.context ? ` · ${Math.round(m.context / 1000)}K bağlam` : ""}</span></p>
                {lib.default === m.name ? <span className="rounded bg-accent/15 px-1.5 py-0.5 text-[11px] text-accent">varsayılan</span> :
                  <button className="btn-ghost py-1 text-xs" onClick={async () => { await post("/api/models/default", { name: m.name }); reload(); }}><Star className="h-3.5 w-3.5" /> Varsayılan yap</button>}
              </div>
            ))}
          </div>
        </section>
      )}

      {hw && (
        <section>
          <h2 className="mb-1 font-semibold">Donanıma göre önerilen dil modelleri</h2>
          <p className="mb-3 text-xs text-muted">
            {hw.hardware.os} · {hw.hardware.cpu_threads} iş parçacığı · RAM {hw.hardware.ram_total_gb} GB ·{" "}
            {hw.hardware.gpus.length ? hw.hardware.gpus.map((g: any) => `${g.name} ${g.vram_total_gb} GB`).join(", ") : hw.hardware.apple_silicon ? "Apple Silicon" : "GPU yok (CPU)"} · Model bütçesi ≈ {hw.recommendations.budget_gb} GB
          </p>
          {hw.recommendations.alternatives.map((a) => <p key={a} className="mb-2 text-sm text-warn">{a}</p>)}
          <div className="grid gap-2 md:grid-cols-2">
            {hw.recommendations.llm.map((m) => (
              <div key={m.tag} className={`card py-3 ${m.fits ? "" : "opacity-60"}`}>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-medium">{m.tag} {hw.recommendations.suggested_default === m.tag && <span className="ml-1 rounded bg-ok/15 px-1.5 py-0.5 text-[11px] text-ok">önerilen</span>}</p>
                    <p className="text-xs text-muted">{m.family} · {m.params} · ~{m.size_gb} GB · {m.license}{m.vision ? " · görsel anlama" : ""}</p>
                    <p className="mt-1 text-xs">{m.use}</p>
                    <p className={`mt-1 text-xs ${m.fits ? "text-ok" : "text-warn"}`}>{m.reason}</p>
                  </div>
                  {installed.has(m.tag) ? <span className="flex items-center gap-1 text-xs text-ok"><Check className="h-4 w-4" /> Kurulu</span> :
                    pulling[m.tag] ? <span className="flex items-center gap-1 text-xs text-muted"><Loader2 className="h-4 w-4 animate-spin" />{pulling[m.tag]}</span> :
                      <button className="btn-ghost shrink-0" onClick={() => pull(m.tag)}><Download className="h-4 w-4" /> İndir</button>}
                </div>
              </div>
            ))}
          </div>
          <h2 className="mb-2 mt-8 font-semibold">Görsel, video ve ses modelleri</h2>
          <p className="mb-3 text-xs text-muted">Bu modeller ComfyUI / ses motorlarına kurulur (bkz. docs/MODELS.md). Lisans ≠ ücretsiz erişim: ağırlıkların indirilebilir olması ticari kullanım izni anlamına gelmez.</p>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="text-left text-xs text-muted"><th className="py-1">Model</th><th>Tür</th><th>Lisans</th><th>Min VRAM</th><th>Bu sunucu</th></tr></thead>
              <tbody>
                {hw.recommendations.media.map((m: any) => (
                  <tr key={m.name} className="border-t border-line" title={m.note}><td className="py-2">{m.name}</td><td>{m.kind === "image" ? "Görsel" : "Video"}</td><td className="text-xs">{m.license}</td><td>{m.min_vram_gb} GB</td><td className={m.fits ? "text-ok" : "text-warn"}>{m.fits ? "Uygun" : "Donanım yetersiz"}</td></tr>
                ))}
                {hw.recommendations.speech.map((m: any) => (
                  <tr key={m.name} className="border-t border-line" title={m.note}><td className="py-2">{m.name}</td><td>Ses</td><td className="text-xs">{m.license}</td><td>CPU</td><td className="text-ok">Uygun</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
