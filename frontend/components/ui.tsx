"use client";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { AlertTriangle, CheckCircle2, Loader2, XCircle } from "lucide-react";
import type { Provider } from "@/lib/hooks";
import { mediaUrl } from "@/lib/api";

export function Markdown({ children }: { children: string }) {
  return (
    <div className="prose-chat">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{ a: ({ node: _n, ...p }) => <a {...p} target="_blank" rel="noopener noreferrer" /> }}
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}

export function PageHeader({ title, subtitle, right }: { title: string; subtitle?: string; right?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-muted">{subtitle}</p>}
      </div>
      {right}
    </div>
  );
}

const labelColor: Record<string, string> = {
  free_local: "text-ok border-ok/30",
  free_online: "text-ok border-ok/30",
  free_quota: "text-warn border-warn/30",
  paid_disabled: "text-err border-err/30",
  needs_hardware: "text-warn border-warn/30",
  not_installed: "text-muted border-line",
};

export function Labels({ labels }: { labels: Provider["labels"] }) {
  return (
    <div className="flex flex-wrap gap-1">
      {labels.map((l) => (
        <span key={l.key} className={`rounded-full border px-2 py-0.5 text-[11px] ${labelColor[l.key] ?? "text-muted border-line"}`}>
          {l.text}
        </span>
      ))}
    </div>
  );
}

export function StatusDot({ ok }: { ok: boolean }) {
  return <span className={`inline-block h-2 w-2 rounded-full ${ok ? "bg-ok" : "bg-err"}`} />;
}

/** Modül hazır değilse dürüst açıklama + kurulum ipucu gösterir. */
export function ProviderGate({ provider, loading, children }: { provider?: Provider; loading: boolean; children: React.ReactNode }) {
  if (loading) return <div className="flex items-center gap-2 text-sm text-muted"><Loader2 className="h-4 w-4 animate-spin" /> Modül durumu kontrol ediliyor…</div>;
  if (!provider) return <div className="card text-sm text-err">Modül durumu alınamadı (sunucu bağlantısı veya istek sınırı). Sayfayı birkaç saniye sonra yenileyin.</div>;
  if (provider.available) return <>{children}</>;
  return (
    <div className="card border-warn/30">
      <div className="flex items-center gap-2 font-medium"><AlertTriangle className="h-4 w-4 text-warn" /> {provider.name} kullanılamıyor</div>
      <p className="mt-2 text-sm text-muted">{provider.detail}</p>
      {provider.setup_hint && <p className="mt-2 text-sm"><span className="text-muted">Kurulum: </span>{provider.setup_hint}</p>}
      <div className="mt-3"><Labels labels={provider.labels} /></div>
    </div>
  );
}

export type Job = { id: string; kind: string; status: string; progress: number; error: string; params: any; result: { files?: { file: string; kind: string }[] } };

export function JobView({ job, onCancel }: { job: Job; onCancel?: () => void }) {
  const running = job.status === "queued" || job.status === "running";
  return (
    <div className="card space-y-3">
      <div className="flex items-center justify-between gap-2 text-sm">
        <div className="flex items-center gap-2">
          {running && <Loader2 className="h-4 w-4 animate-spin text-accent" />}
          {job.status === "done" && <CheckCircle2 className="h-4 w-4 text-ok" />}
          {(job.status === "failed" || job.status === "cancelled") && <XCircle className="h-4 w-4 text-err" />}
          <span>{{ queued: "Kuyrukta", running: "Üretiliyor", done: "Tamamlandı", failed: "Başarısız", cancelled: "İptal edildi" }[job.status] ?? job.status}</span>
          {running && <span className="text-muted">%{job.progress}</span>}
        </div>
        {running && onCancel && <button className="btn-danger" onClick={onCancel}>İptal</button>}
      </div>
      {running && <div className="h-1.5 overflow-hidden rounded bg-panel-2"><div className="h-full bg-accent transition-all" style={{ width: `${job.progress}%` }} /></div>}
      {job.error && <p className="text-sm text-err">{job.error}</p>}
      {job.result?.files && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {job.result.files.map((f) => (
            <a key={f.file} href={mediaUrl(f.file)} target="_blank" rel="noreferrer" className="block overflow-hidden rounded-lg border border-line">
              {f.kind === "video" && !f.file.endsWith(".gif") && !f.file.endsWith(".webp") ? (
                <video src={mediaUrl(f.file)} controls className="w-full" />
              ) : (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={mediaUrl(f.file)} alt={job.params?.prompt ?? ""} className="w-full" />
              )}
            </a>
          ))}
        </div>
      )}
    </div>
  );
}
