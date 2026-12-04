from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="SELCUK_", extra="ignore")

    app_name: str = "Selçuk AI"
    data_dir: Path = Path("./data")
    workflows_dir: Path = Path("../storage/workflows")
    database_url: str = ""  # boşsa data_dir/selcuk.db
    cors_origins: str = "http://localhost:3000"
    api_token: str = ""  # sunucuda zorunlu: giriş parolası/erişim anahtarı (min. 24 karakter önerilir)
    require_auth: bool = True  # True iken api_token boşsa uygulama başlamaz
    cookie_secure: bool = True  # HTTPS arkasında True; yalnızca yerel geliştirmede False

    ollama_url: str = "http://localhost:11434"
    default_model: str = ""
    searxng_url: str = "http://localhost:8080"
    comfyui_url: str = "http://localhost:8188"

    max_upload_mb: int = 50
    rate_limit_per_minute: int = 600  # tüm API istekleri (galeri, durum yenileme dahil)
    rate_limit_heavy_per_minute: int = 30  # model/indirme/yükleme tetikleyen ağır istekler
    # Uygulama katmanında içerik filtresi yok. SearXNG SafeSearch: 0=kapalı, 1=orta, 2=sıkı.
    search_safesearch: int = 0
    research_max_pages: int = 6
    research_max_queries: int = 3
    fetch_timeout: float = 15.0
    fetch_max_bytes: int = 2_000_000
    context_char_budget: int = 24_000
    # Ollama varsayılanı <24 GB VRAM'de 4k token: uzun belge/araştırma bağlamı sessizce kesilmesin diye yükseltilir.
    num_ctx: int = 16_384
    file_char_budget: int = 20_000  # sohbete eklenen dosyalar için toplam karakter bütçesi

    # Ücretsizlik politikası: ücretli sağlayıcılar varsayılan kapalı, kod tabanında ücretli sağlayıcı yok.
    enable_paid_providers: bool = False

    @property
    def db_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite+aiosqlite:///{(self.data_dir / 'selcuk.db').resolve()}"

    @property
    def media_dir(self) -> Path:
        return self.data_dir / "media"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"


settings = Settings()


def ensure_dirs() -> None:
    for d in (settings.data_dir, settings.media_dir, settings.uploads_dir, settings.data_dir / "voices"):
        d.mkdir(parents=True, exist_ok=True)
