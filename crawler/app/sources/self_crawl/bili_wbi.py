"""B站 WBI 签名。

搜索类接口（wbi/search/type）需要 w_rid + wts。
签名密钥来自 /x/web-interface/nav 返回的 wbi_img（未登录也会返回）。
"""
import hashlib
import time
import urllib.parse

import httpx

# 官方前端混淆表，用于重排 img_key+sub_key 得到 mixin_key
MIXIN_KEY_ENC_TAB = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
    27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
    37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
    22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52,
]


class WbiSigner:
    """带缓存的 WBI 签名器，密钥每日轮换，这里按 6 小时刷新。"""

    REFRESH_SECONDS = 6 * 3600

    def __init__(self, client: httpx.Client):
        self.client = client
        self._mixin_key: str | None = None
        self._updated_at: float = 0.0

    def _fetch_keys(self) -> None:
        data = self.client.get("https://api.bilibili.com/x/web-interface/nav").json()
        wbi = (data.get("data") or {}).get("wbi_img") or {}
        img_url = wbi.get("img_url", "")
        sub_url = wbi.get("sub_url", "")
        if not img_url or not sub_url:
            raise RuntimeError("无法获取 WBI 密钥")
        img_key = img_url.rsplit("/", 1)[-1].split(".")[0]
        sub_key = sub_url.rsplit("/", 1)[-1].split(".")[0]
        raw = img_key + sub_key
        self._mixin_key = "".join(raw[i] for i in MIXIN_KEY_ENC_TAB if i < len(raw))[:32]
        self._updated_at = time.time()

    @property
    def mixin_key(self) -> str:
        if self._mixin_key is None or time.time() - self._updated_at > self.REFRESH_SECONDS:
            self._fetch_keys()
        return self._mixin_key  # type: ignore[return-value]

    def sign(self, params: dict) -> dict:
        p = {k: v for k, v in params.items() if v is not None}
        p["wts"] = int(time.time())
        # 过滤 value 中的特殊字符，与官方实现一致
        cleaned = {
            k: "".join(ch for ch in str(v) if ch not in "!'()*")
            for k, v in sorted(p.items())
        }
        query = urllib.parse.urlencode(cleaned)
        p["w_rid"] = hashlib.md5((query + self.mixin_key).encode()).hexdigest()
        return p
