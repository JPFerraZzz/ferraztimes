import os
from dataclasses import dataclass


def _env(name, default=""):
    # variavel definida mas vazia no .env conta como nao definida
    return os.environ.get(name, "").strip() or default


@dataclass
class Config:
    token: str
    data_dir: str = "/data"
    tz: str = "Europe/Lisbon"
    build_at: str = "09:30"
    port: int = 8787

    claude_model: str = "sonnet"
    llm_budget_seconds: int = 1200
    llm_timeout: int = 150

    seerr_url: str = ""
    seerr_api_key: str = ""
    docker_url: str = ""
    github_user: str = ""

    ntfy_url: str = ""
    ntfy_token: str = ""
    remind_at: tuple = ("21:00", "23:00")

    city: str = "Porto"
    latitude: float = 41.15
    longitude: float = -8.61

    @staticmethod
    def from_env():
        token = _env("FERRAZ_TOKEN")
        if len(token) < 16:
            raise SystemExit("FERRAZ_TOKEN em falta ou curto demais (minimo 16 caracteres).")
        return Config(
            token=token,
            data_dir=_env("DATA_DIR", "/data"),
            tz=_env("TZ", "Europe/Lisbon"),
            build_at=_env("BUILD_AT", "09:30"),
            port=int(_env("PORT", "8787")),
            claude_model=_env("CLAUDE_MODEL", "sonnet"),
            llm_budget_seconds=int(_env("LLM_BUDGET_SECONDS", "1200")),
            llm_timeout=int(_env("LLM_TIMEOUT", "150")),
            seerr_url=_env("SEERR_URL").rstrip("/"),
            seerr_api_key=_env("SEERR_API_KEY"),
            docker_url=_env("DOCKER_URL").rstrip("/"),
            github_user=_env("GITHUB_USER"),
            ntfy_url=_env("NTFY_URL"),
            ntfy_token=_env("NTFY_TOKEN"),
            remind_at=tuple(sorted(f"{int(h):02d}:{int(m):02d}" for h, m in
                                   (t.split(":") for t in _env("REMIND_AT", "21:00,23:00").split(",")))),
            city=_env("CITY", "Porto"),
            latitude=float(_env("LATITUDE", "41.15")),
            longitude=float(_env("LONGITUDE", "-8.61")),
        )
