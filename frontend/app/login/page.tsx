"use client";
import { useState } from "react";
import { post } from "@/lib/api";

export default function Login() {
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await post("/api/auth/login", { password });
      location.href = "/";
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-dvh items-center justify-center p-4">
      <form onSubmit={submit} className="card w-full max-w-sm space-y-4">
        <div className="flex items-center gap-2 text-lg font-semibold">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent text-white">S</span> Selçuk AI
        </div>
        <div>
          <label className="label" htmlFor="pw">Erişim parolası</label>
          <input id="pw" type="password" autoComplete="current-password" className="input" value={password} onChange={(e) => setPassword(e.target.value)} autoFocus />
        </div>
        {error && <p className="text-sm text-err">{error}</p>}
        <button className="btn-primary w-full" disabled={!password || busy}>{busy ? "Kontrol ediliyor…" : "Giriş yap"}</button>
        <p className="text-center text-[11px] text-muted">selcukyus · M. Selçuk</p>
      </form>
    </div>
  );
}
