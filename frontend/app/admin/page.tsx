"use client";
import { useEffect } from "react";
import { formatBytes } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { Labels, PageHeader, StatusDot } from "@/components/ui";

function Meter({ label, value, max, unit = "GB" }: { label: string; value: number; max: number; unit?: string }) {
  const pct = max ? Math.min(100, (value / max) * 100) : 0;
  return (
    <div className="card">
      <p className="label">{label}</p>
      <p className="text-xl font-semibold">{value.toFixed(1)} <span className="text-sm text-muted">/ {max.toFixed(1)} {unit}</span></p>
      <div className="mt-2 h-1.5 overflow-hidden rounded bg-panel-2"><div className={`h-full ${pct > 85 ? "bg-err" : pct > 65 ? "bg-warn" : "bg-accent"}`} style={{ width: `${pct}%` }} /></div>
    </div>
  );
}

export default function Admin() {
  const { data: s, reload, error } = useApi<any>("/api/system/stats");
  useEffect(() => {
    const t = setInterval(reload, 5000);
    return () => clearInterval(t);
  }, [reload]);

  if (error) return <div className="p-6 text-err">{error}</div>;
  if (!s) return <div className="p-6 text-muted">Yükleniyor…</div>;
  const hw = s.hardware;
  return (
    <div className="mx-auto max-w-6xl space-y-8 p-6">
      <PageHeader title="Yönetim Paneli" subtitle={`${hw.os} · ${hw.arch} · ${hw.cpu_threads} iş parçacığı · ${hw.accelerator.toUpperCase()} · 5 sn'de bir yenilenir`} />
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Meter label="CPU" value={hw.cpu_percent} max={100} unit="%" />
        <Meter label="RAM" value={hw.ram_used_gb} max={hw.ram_total_gb} />
        <Meter label="Disk (kullanılan)" value={hw.disk_total_gb - hw.disk_free_gb} max={hw.disk_total_gb} />
        {hw.gpus.length ? hw.gpus.map((g: any, i: number) => <Meter key={i} label={`VRAM · ${g.name} · GPU %${g.utilization}`} value={g.vram_used_gb} max={g.vram_total_gb} />)
          : <div className="card"><p className="label">GPU / VRAM</p><p className="text-sm text-muted">NVIDIA GPU tespit edilmedi.</p></div>}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="card">
          <h2 className="mb-3 font-semibold">Modeller</h2>
          <p className="label">Bellekte aktif</p>
          {s.running_models.length === 0 ? <p className="mb-3 text-sm text-muted">Şu an yüklü model yok.</p> :
            s.running_models.map((m: any) => <p key={m.name} className="text-sm">{m.name} · {formatBytes(m.size)} (VRAM: {formatBytes(m.size_vram)})</p>)}
          <p className="label mt-3">Kurulu / indirilen</p>
          {s.installed_models.map((m: any) => <p key={m.name} className="text-sm">{m.name} · {formatBytes(m.size_bytes)}</p>)}
          <p className="mt-3 text-xs text-muted">Uygulama verisi: {formatBytes(s.storage.data_bytes)}</p>
        </section>
        <section className="card">
          <h2 className="mb-3 font-semibold">Görevler</h2>
          <div className="grid grid-cols-5 gap-2 text-center text-sm">
            {[["Aktif", s.jobs.running], ["Bekleyen", s.jobs.queued], ["Biten", s.jobs.done], ["Başarısız", s.jobs.failed], ["İptal", s.jobs.cancelled]].map(([l, v]) => (
              <div key={l} className="rounded-lg bg-panel-2 p-2"><p className="text-lg font-semibold">{v}</p><p className="text-[11px] text-muted">{l}</p></div>
            ))}
          </div>
          {s.failed_jobs.length > 0 && <>
            <p className="label mt-4">Son başarısız görevler</p>
            {s.failed_jobs.map((j: any) => <p key={j.id} className="truncate text-xs text-err" title={j.error}>{j.kind}: {j.error}</p>)}
          </>}
        </section>
      </div>

      <section>
        <h2 className="mb-3 font-semibold">Servis bağlantıları ve sağlık kontrolleri</h2>
        <div className="grid gap-2 md:grid-cols-2">
          {s.providers.map((p: any) => (
            <div key={p.id} className="card flex gap-3 py-3">
              <StatusDot ok={p.available} />
              <div className="min-w-0"><p className="text-sm font-medium">{p.name}</p><p className="text-xs text-muted">{p.detail}</p><div className="mt-1"><Labels labels={p.labels} /></div></div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
