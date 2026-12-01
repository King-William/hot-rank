"""数据源适配器抽象：自建采集与第三方 API 都实现它，便于降级切换。"""
from abc import ABC, abstractmethod

from app.pipeline.normalizer import ContentDTO


class SourceAdapter(ABC):
    platform_code: str = ""

    @abstractmethod
    def handle(self, task: dict) -> list[ContentDTO]:
        """执行一个采集任务，返回归一化后的作品列表。"""

    def close(self) -> None:  # pragma: no cover - 可选实现
        pass
