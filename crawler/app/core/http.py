"""HTTP 客户端：统一 UA / 限流 / 重试 / 原始响应归档。"""
import json
import logging
import random
import time
from datetime import datetime
from pathlib import Path

import httpx

from app.config import settings
from app.core.ratelimit import bucket_for

log = logging.getLogger(__name__)

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class FetchError(Exception):
    def __init__(self, message: str, code: str = "NETWORK"):
        super().__init__(message)
        self.code = code


class HttpClient:
    def __init__(
        self,
        bucket_name: str,
        qps: float,
        timeout: float = 15.0,
        retries: int = 3,
        referer: str | None = None,
    ):
        self.bucket_name = bucket_name
        self.qps = qps
        self.retries = retries
        self.bucket = bucket_for(bucket_name, qps)
        headers = {
            "User-Agent": DEFAULT_UA,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        }
        if referer:
            headers["Referer"] = referer
        proxy = settings.http_proxy or None
        self._client = httpx.Client(
            headers=headers,
            timeout=timeout,
            follow_redirects=True,
            proxy=proxy,
        )

    def close(self) -> None:
        self._client.close()

    def get_json(
        self,
        url: str,
        params: dict | None = None,
        archive_tag: str | None = None,
    ) -> dict:
        last_err: Exception | None = None
        for attempt in range(self.retries):
            self.bucket.acquire()
            try:
                resp = self._client.get(url, params=params)
                if resp.status_code == 412:
                    raise FetchError("触发平台风控(412)", "RISK")
                if resp.status_code == 429:
                    raise FetchError("限流(429)", "RATE_LIMIT")
                resp.raise_for_status()
                data = resp.json()
                if archive_tag:
                    self._archive(archive_tag, data)
                return data
            except FetchError as e:
                last_err = e
                if e.code in ("RISK", "RATE_LIMIT"):
                    # 风控类错误直接上抛，由上层熔断
                    raise
                backoff = (2**attempt) * 1.0 + random.uniform(0, 0.5)
                log.warning("请求失败(第%d次) %s: %s，%.1fs 后重试", attempt + 1, url, e, backoff)
                time.sleep(backoff)
            except Exception as e:  # noqa: BLE001
                last_err = e
                backoff = (2**attempt) * 1.0 + random.uniform(0, 0.5)
                log.warning("请求异常(第%d次) %s: %s，%.1fs 后重试", attempt + 1, url, e, backoff)
                time.sleep(backoff)
        raise FetchError(f"请求最终失败: {url} | {last_err}", "NETWORK")

    def _archive(self, tag: str, data: dict) -> None:
        """把原始响应按日期归档，便于接口改版后回溯重解析。"""
        try:
            day = datetime.now().strftime("%Y-%m-%d")
            out_dir = Path(settings.raw_dir) / day
            out_dir.mkdir(parents=True, exist_ok=True)
            ts = datetime.now().strftime("%H%M%S")
            safe_tag = "".join(c if c.isalnum() or c in "-_" else "_" for c in tag)
            path = out_dir / f"{safe_tag}_{ts}.json"
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        except Exception as e:  # noqa: BLE001
            log.debug("归档失败(忽略) %s: %s", tag, e)
