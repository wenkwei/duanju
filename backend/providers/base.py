from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class VideoTask:
    prompt: str
    style: str
    duration_sec: int
    style_ref_url: str = ""
    char_ref_url: str = ""


@dataclass
class VideoResult:
    video_url: str
    thumbnail_url: str
    duration: int
    error_message: str = ""


class VideoProvider(ABC):
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    def submit_task(self, task: VideoTask) -> str:
        """提交生成任务，返回任务ID"""
        ...

    @abstractmethod
    def query_task(self, task_id: str) -> VideoResult | None:
        """查询任务状态，None = 还在处理中"""
        ...
