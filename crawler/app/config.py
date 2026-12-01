"""全局配置，从 .env 读取。"""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # 数据库
    db_host: str = "127.0.0.1"
    db_port: int = 3307
    db_user: str = "root"
    db_password: str = ""
    db_name: str = "hot_rank"

    # 服务
    server_base_url: str = "http://127.0.0.1:8080"
    internal_token: str = "hot-rank-internal"

    # 采集行为
    scheduler_enabled: bool = True
    run_on_start: bool = True
    bili_qps: float = 2.0
    http_proxy: str = ""

    # 日志
    log_level: str = "INFO"
    raw_dir: str = str(BASE_DIR / "data" / "raw")

    @property
    def db_kwargs(self) -> dict:
        return dict(
            host=self.db_host,
            port=self.db_port,
            user=self.db_user,
            password=self.db_password,
            database=self.db_name,
        )


settings = Settings()
