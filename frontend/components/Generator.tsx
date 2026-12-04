"use client";
import { useEffect, useRef, useState } from "react";
import { Loader2, RefreshCw, Upload } from "lucide-react";
import { api, mediaUrl, post } from "@/lib/api";
import { useApi, useProviders } from "@/lib/hooks";
import { JobView, PageHeader, ProviderGate, type Job } from "./ui";

const RATIOS: Record<string, [number, number]> = {
  "1:1": [1024, 1024], "16:9": [1344, 768], "9:16": [768, 1344], "4:3": [1152, 896], "3:4": [896, 1152],
};
const VIDEO_RATIOS: Record<string, [number, number]> = { "16:9": [1280, 704], "9:16": [704, 1280], "1:1": [960, 960] };

export default function Generator({ kind, initialPrompt = "" }: { kind: "image" | "video"; initialPrompt?: string }) {
  const { get, loading } = useProviders();
  const provider = get(kind === "image" ? "comfyui-image" : "comfyui-video");
  const { data: gallery, reload } = useApi<Job[]>(`/api/jobs?kind=${kind}`);
  const ratios = kind === "image" ? RATIOS : VIDEO_RATIOS;
  const [prompt, setPrompt] = useState(initialPrompt);
  const [negative, setNegative] = useState("");
  const [ratio, setRatio] = useState(Object.keys(ratios)[0]);
  const [scale, setScale] = useState(1);
  const [steps, setSteps] = useState(kind === "image" ? 25 : 30);
  const [cfg, setCfg] = useState(kind === "image" ? 6 : 5);
  const [batch, setBatch] = useState(1);
  const [seed, setSeed] = useState("");
  const [template, setTemplate] = useState("");
  const [checkpoint, setCheckpoint] = useState("");
  const [refImage, setRefImage] = useState<{ id: string; filename: string } | null>(null);
  const [denoise, setDenoise] = useState(0.6);
  const [frames, setFrames] = useState(81);
  const [fps, setFps] = useState(24);
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState("");
  const esRef = useRef<EventSource | null>(null);

  const templates: { id: string; name: string; description: string; needs_image: boolean }[] = provider?.extra?.templates ?? [];
  const checkpoints: string[] = provider?.extra?.checkpoints ?? [];
  useEffect(() => {
    if (kind === "video" && !template && templates[0]) setTemplate(templates[0].id);
  }, [kind, template, templates]);
  useEffect(() => () => esRef.current?.close(), []);

  function watch(id: string) {
    esRef.current?.close();
    const es = new EventSource(`/api/jobs/${id}/events`, { withCredentials: true });
    es.onmessage = (e) => {
      const j = JSON.parse(e.data);
      setJob(j);
      if (["done", "failed", "cancelled"].includes(j.status)) {
        es.close();
        reload();
      }
    };
    es.onerror = () => es.close();
    esRef.current = es;
  }

  async function uploadRef(f?: File) {
    if (!f) return;
    const fd = new FormData();
    fd.append("file", f);
    try {
      const r = await post("/api/files", fd);
      setRefImage({ id: r.id, filename: r.filename });
    } catch (e: any) {
      setError(e.message);
    }
  }

  async function generate(overrides: Partial<Record<string, unknown>> = {}) {
    setError("");
    const [w, h] = ratios[ratio];
    const round = (n: number) => Math.round((n * scale) / 64) * 64;
    try {
      const j = await post<Job>("/api/media/generate", {
        kind, prompt, negative, width: round(w), height: round(h), steps, cfg, batch,
        seed: seed ? Number(seed) : null, template: template || null, checkpoint: checkpoint || null,
        image_file_id: refImage?.id ?? null, denoise, frames, fps, ...overrides,
      });
      setJob(j);
      watch(j.id);
    } catch (e: any) {
      setError(e.message);
    }
  }

  function remix(j: Job) {
    setPrompt(j.params.prompt);
    setNegative(j.params.negative ?? "");
    setSeed("");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  const running = job && ["queued", "running"].includes(job.status);
  const needsImage = templates.find((t) => t.id === template)?.needs_image;

  return (
    <div className="mx-auto max-w-5xl p-6">
      <PageHeader
        title={kind === "image" ? "Görsel Oluştur" : "Video Oluştur"}
        subtitle={kind === "image" ? "ComfyUI üzerinden text-to-image ve image-to-image. Şablonlarla Qwen-Image, FLUX.2 klein, inpainting, upscaling." : "ComfyUI video iş akışları (ör. Wan 2.2 5B). Donanım yetersizse üretim başlatılmaz."}
      />
      <ProviderGate provider={provider} loading={loading}>
        <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
          <div className="space-y-4">
            <textarea className="input min-h-28" placeholder="Ne üretmek istiyorsun? (Türkçe veya İngilizce)" value={prompt} onChange={(e) => setPrompt(e.target.value)} />
            <input className="input" placeholder="Negatif prompt (istenmeyenler)" value={negative} onChange={(e) => setNegative(e.target.value)} />
            <div className="flex flex-wrap gap-2">
              <button className="btn-primary" disabled={!prompt.trim() || !!running || (needsImage && !refImage)} onClick={() => generate()}>
                {running ? <Loader2 className="h-4 w-4 animate-spin" /> : null} Oluştur
              </button>
              {job?.status === "done" && <button className="btn-ghost" onClick={() => generate({ seed: null })}><RefreshCw className="h-4 w-4" /> Yeniden üret</button>}
            </div>
            {error && <p className="rounded-lg border border-err/30 bg-err/5 px-3 py-2 text-sm text-err">{error}</p>}
            {job && <JobView job={job} onCancel={() => post(`/api/jobs/${job.id}/cancel`)} />}
          </div>

          <div className="card space-y-3 text-sm">
            <div>
              <span className="label">İş akışı</span>
              <select className="input" value={template} onChange={(e) => setTemplate(e.target.value)}>
                {kind === "image" && <option value="">Yerleşik (checkpoint)</option>}
                {templates.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
              </select>
            </div>
            {kind === "image" && !template && (
              <div>
                <span className="label">Checkpoint</span>
                <select className="input" value={checkpoint} onChange={(e) => setCheckpoint(e.target.value)}>
                  {checkpoints.map((c) => <option key={c}>{c}</option>)}
                </select>
              </div>
            )}
            <div>
              <span className="label">En-boy oranı</span>
              <div className="flex flex-wrap gap-1">
                {Object.keys(ratios).map((r) => <button key={r} className={`btn px-2 py-1 text-xs ${ratio === r ? "bg-accent/15 text-accent" : "bg-panel-2 text-muted"}`} onClick={() => setRatio(r)}>{r}</button>)}
              </div>
            </div>
            <div>
              <span className="label">Çözünürlük ({Math.round((ratios[ratio][0] * scale) / 64) * 64}×{Math.round((ratios[ratio][1] * scale) / 64) * 64})</span>
              <input type="range" min={0.5} max={1.5} step={0.25} value={scale} onChange={(e) => setScale(Number(e.target.value))} className="w-full accent-accent" />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <label><span className="label">Adım (kalite)</span><input type="number" className="input" min={1} max={150} value={steps} onChange={(e) => setSteps(Number(e.target.value))} /></label>
              <label><span className="label">CFG</span><input type="number" className="input" step={0.5} value={cfg} onChange={(e) => setCfg(Number(e.target.value))} /></label>
              {kind === "image" ? (
                <label><span className="label">Adet</span><input type="number" className="input" min={1} max={4} value={batch} onChange={(e) => setBatch(Number(e.target.value))} /></label>
              ) : (
                <>
                  <label><span className="label">Kare (süre)</span><input type="number" className="input" min={8} max={257} value={frames} onChange={(e) => setFrames(Number(e.target.value))} /></label>
                  <label><span className="label">FPS</span><input type="number" className="input" min={4} max={60} value={fps} onChange={(e) => setFps(Number(e.target.value))} /></label>
                </>
              )}
              <label><span className="label">Seed</span><input className="input" placeholder="rastgele" value={seed} onChange={(e) => setSeed(e.target.value.replace(/\D/g, ""))} /></label>
            </div>
            {kind === "video" && <p className="text-xs text-muted">Süre ≈ {(frames / fps).toFixed(1)} sn</p>}
            <div>
              <span className="label">Referans görsel {kind === "image" ? "(image-to-image)" : "(image-to-video)"}</span>
              {refImage ? (
                <div className="flex items-center justify-between rounded-lg bg-panel-2 px-2 py-1"><span className="truncate">{refImage.filename}</span><button className="text-muted" onClick={() => setRefImage(null)}>Kaldır</button></div>
              ) : (
                <label className="btn-ghost w-full cursor-pointer border border-dashed border-line"><Upload className="h-4 w-4" /> Görsel yükle<input type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={(e) => uploadRef(e.target.files?.[0])} /></label>
              )}
              {refImage && kind === "image" && (
                <label className="mt-2 block"><span className="label">Değişim gücü ({denoise})</span><input type="range" min={0.1} max={1} step={0.05} value={denoise} onChange={(e) => setDenoise(Number(e.target.value))} className="w-full accent-accent" /></label>
              )}
            </div>
          </div>
        </div>
      </ProviderGate>

      <h2 className="mb-3 mt-10 text-lg font-semibold">Galeri</h2>
      {gallery?.filter((g) => g.status === "done").length === 0 && <p className="text-sm text-muted">Henüz üretim yok.</p>}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {gallery?.filter((g) => g.status === "done").flatMap((g) => (g.result.files ?? []).map((f) => (
          <div key={f.file} className="group relative overflow-hidden rounded-lg border border-line">
            {f.kind === "video" && !/\.(gif|webp)$/.test(f.file) ? <video src={mediaUrl(f.file)} className="aspect-square w-full object-cover" muted loop onMouseEnter={(e) => e.currentTarget.play()} /> :
              // eslint-disable-next-line @next/next/no-img-element
              <img src={mediaUrl(f.file)} alt={g.params.prompt} className="aspect-square w-full object-cover" loading="lazy" />}
            <div className="absolute inset-x-0 bottom-0 flex gap-1 bg-black/70 p-1 opacity-0 transition group-hover:opacity-100">
              <a className="btn-ghost px-2 py-1 text-xs" href={mediaUrl(f.file)} download>İndir</a>
              <button className="btn-ghost px-2 py-1 text-xs" onClick={() => remix(g)}>Tekrar kullan</button>
              {kind === "image" && <button className="btn-ghost px-2 py-1 text-xs" onClick={async () => {
                const blob = await api<Blob>(mediaUrl(f.file));
                await uploadRef(new File([blob], f.file, { type: blob.type || "image/png" }));
                window.scrollTo({ top: 0, behavior: "smooth" });
              }}>Düzenle</button>}
            </div>
          </div>
        )))}
      </div>
    </div>
  );
}
