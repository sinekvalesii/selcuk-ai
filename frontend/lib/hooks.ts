"use client";
import { useCallback, useEffect, useState } from "react";
import { api } from "./api";

export type Provider = {
  id: string;
  kind: string;
  name: string;
  enabled: boolean;
  available: boolean;
  detail: string;
  setup_hint: string;
  labels: { key: string; text: string }[];
  extra: any;
};

export function useProviders() {
  const [providers, setProviders] = useState<Provider[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const reload = useCallback(async () => {
    setLoading(true);
    try {
      setProviders(await api<Provider[]>("/api/providers"));
      setError("");
    } catch (e: any) {
      setError(e.message); // önceki durum korunur
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    reload();
  }, [reload]);
  const get = (id: string) => providers.find((p) => p.id === id);
  return { providers, loading, reload, get, error };
}

export function useApi<T>(path: string | null, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reload = useCallback(async () => {
    if (!path) return;
    try {
      setData(await api<T>(path));
      setError(null);
    } catch (e: any) {
      setError(e.message);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, ...deps]);
  useEffect(() => {
    reload();
  }, [reload]);
  return { data, error, reload, setData };
}
