"""AI Provider Manager: her sağlayıcı bağımsız, açılıp kapatılabilir, sağlık durumu raporlanır."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db import ProviderSetting

# Ücretsizlik politikası etiketleri (madde 14)
FREE_LOCAL = "free_local"            # Ücretsiz ve yerel
FREE_ONLINE = "free_online"          # Ücretsiz ve internet bağlantılı
FREE_QUOTA = "free_quota"            # Ücretsiz kota sınırlı
PAID_DISABLED = "paid_disabled"      # Ücretli, devre dışı
NEEDS_HARDWARE = "needs_hardware"    # Donanım gerektiriyor
NOT_INSTALLED = "not_installed"      # Kurulmamış

LABELS_TR = {
    FREE_LOCAL: "Ücretsiz ve yerel",
    FREE_ONLINE: "Ücretsiz ve internet bağlantılı",
    FREE_QUOTA: "Ücretsiz kota sınırlı",
    PAID_DISABLED: "Ücretli, devre dışı",
    NEEDS_HARDWARE: "Donanım gerektiriyor",
    NOT_INSTALLED: "Kurulmamış",
}


@dataclass
class Health:
    available: bool
    detail: str = ""
    labels: list[str] = field(default_factory=list)
    extra: dict = field(default_factory=dict)


class Provider:
    id: str = ""
    kind: str = ""  # llm | image | video | search | speech | files | embedding
    name: str = ""
    cost_label: str = FREE_LOCAL
    setup_hint: str = ""
    default_enabled: bool = True  # üçüncü taraf servisler False: kullanıcı açıkça açmadan istek gönderilmez

    async def health(self) -> Health:  # pragma: no cover - alt sınıflar uygular
        raise NotImplementedError


class ProviderRegistry:
    def __init__(self) -> None:
        self._providers: dict[str, Provider] = {}

    def register(self, provider: Provider) -> None:
        self._providers[provider.id] = provider

    def get(self, pid: str) -> Provider | None:
        return self._providers.get(pid)

    def all(self) -> list[Provider]:
        return list(self._providers.values())

    def by_kind(self, kind: str) -> list[Provider]:
        return [p for p in self._providers.values() if p.kind == kind]

    async def enabled_map(self, session: AsyncSession) -> dict[str, bool]:
        rows = (await session.execute(select(ProviderSetting))).scalars().all()
        state = {p.id: p.default_enabled for p in self.all()}
        state.update({r.id: r.enabled for r in rows})
        return state

    async def set_enabled(self, session: AsyncSession, pid: str, enabled: bool) -> None:
        row = await session.get(ProviderSetting, pid)
        if row:
            row.enabled = enabled
        else:
            session.add(ProviderSetting(id=pid, enabled=enabled))
        await session.commit()

    async def is_enabled(self, session: AsyncSession, pid: str) -> bool:
        row = await session.get(ProviderSetting, pid)
        if row is None:
            p = self.get(pid)
            return p.default_enabled if p else False
        return row.enabled

    async def status(self, session: AsyncSession) -> list[dict]:
        enabled = await self.enabled_map(session)

        async def one(p: Provider) -> dict:
            if not enabled.get(p.id, p.default_enabled):
                h = Health(False, "Kullanıcı tarafından kapatıldı.")
            else:
                try:
                    h = await asyncio.wait_for(p.health(), timeout=6)
                except Exception as e:  # bir modülün hatası diğerlerini etkilemez
                    h = Health(False, f"Sağlık kontrolü başarısız: {e.__class__.__name__}")
            labels = [p.cost_label, *h.labels]
            if not h.available and NOT_INSTALLED not in labels and enabled.get(p.id, True) and p.cost_label != FREE_QUOTA:
                labels.append(NOT_INSTALLED)
            return {
                "id": p.id, "kind": p.kind, "name": p.name, "enabled": enabled.get(p.id, p.default_enabled),
                "third_party": not p.default_enabled,
                "available": h.available, "detail": h.detail, "setup_hint": p.setup_hint,
                "labels": [{"key": k, "text": LABELS_TR[k]} for k in dict.fromkeys(labels)],
                "extra": h.extra,
            }

        return list(await asyncio.gather(*(one(p) for p in self.all())))


registry = ProviderRegistry()
