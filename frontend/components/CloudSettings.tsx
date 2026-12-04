"use client";
import { useState } from "react";
import { ExternalLink, KeyRound, ShieldAlert, Trash2 } from "lucide-react";
import { api, post } from "@/lib/api";
import { useApi } from "@/lib/hooks";

type Cloud = { id: string; provider_id: string; name: string; key_url: string; limits: string; privacy: string; has_key: boolean; key_hint: string; enabled: boolean };

export default function CloudSettings({ onChange }: { onChange?: () => void }) {
  const { data, reload } = useApi<Cloud[]>("/api/cloud");
  const [keys, setKeys] = useState<Record<string, string>>({});
  const [error, setError] = useState("");

  async function save(c: Cloud) {
    setError("");
    try {
      await api(`/api/cloud/${c.id}`, { method: "PUT", body: JSON.stringify({ key: keys[c.id] }) });
      setKeys((k) => ({ ...k, [c.id]: "" }));
      reload(); onChange?.();
    } catch (e: any) { setError(e.message); }
  }

  async function toggle(c: Cloud, enabled: boolean) {
    if (enabled && !confirm(`${c.name} açılsın mı?\n\nBu modeli seçtiğinde mesajların, eklediğin dosyaların ilgili bölümleri ve hafıza kayıtların bu servise gönderilir. Servisin kendi içerik politikası uygulanır.\n\n${c.privacy}`)) return;
    await post(`/api/providers/${c.provider_id}`, { enabled });
    reload(); onChange?.();
  }

  return (
    <section>
      <h2 className="mb-1 font-semibold">Ücretsiz bulut modelleri</h2>
      <p className="mb-3 text-xs text-muted">
        Yerel donanımın çalıştıramadığı büyük modellere ücretsiz kotayla erişim. Varsayılan kapalıdır. Kota dolunca yanıt yerel modelle tamamlanır; ücretli servise asla geçilmez. Yerel modellerde içerik filtresi yoktur, bulut servislerinde ise servisin kendi politikası geçerlidir.
      </p>
      {error && <p className="mb-2 text-sm text-err">{error}</p>}
      <div className="space-y-2">
        {data?.map((c) => (
          <div key={c.id} className="card space-y-2 py-3 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <p className="flex-1 font-medium">{c.name}</p>
              <span className="rounded-full border border-warn/30 px-2 py-0.5 text-[11px] text-warn">Ücretsiz kota sınırlı</span>
              <label className="flex items-center gap-2 text-xs text-muted">
                <input type="checkbox" className="accent-accent" disabled={!c.has_key} checked={c.enabled} onChange={(e) => toggle(c, e.target.checked)} /> Açık
              </label>
            </div>
            <p className="text-xs text-muted">{c.limits}</p>
            <p className="flex gap-1 text-xs text-warn"><ShieldAlert className="h-3.5 w-3.5 shrink-0" /> {c.privacy}</p>
            <div className="flex flex-wrap items-center gap-2">
              {c.has_key ? (
                <>
                  <span className="flex items-center gap-1 text-xs text-ok"><KeyRound className="h-3.5 w-3.5" /> Anahtar kayıtlı {c.key_hint}</span>
                  <button className="btn-danger px-2 py-1 text-xs" onClick={async () => { await api(`/api/cloud/${c.id}`, { method: "DELETE" }); reload(); onChange?.(); }}><Trash2 className="h-3.5 w-3.5" /> Sil</button>
                </>
              ) : (
                <>
                  <input className="input max-w-sm" type="password" autoComplete="off" placeholder="API anahtarı" value={keys[c.id] ?? ""} onChange={(e) => setKeys((k) => ({ ...k, [c.id]: e.target.value.trim() }))} />
                  <button className="btn-primary" disabled={(keys[c.id] ?? "").length < 8} onClick={() => save(c)}>Kaydet</button>
                </>
              )}
              <a className="btn-ghost px-2 py-1 text-xs" href={c.key_url} target="_blank" rel="noopener noreferrer"><ExternalLink className="h-3.5 w-3.5" /> Ücretsiz anahtar al</a>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
