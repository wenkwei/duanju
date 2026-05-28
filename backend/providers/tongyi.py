import time
import httpx
from config import settings
from providers.base import VideoProvider, VideoTask, VideoResult

TONYI_BASE = "https://dashscope.aliyuncs.com"


class TongyiProvider(VideoProvider):
    def name(self) -> str:
        return "tongyi"

    def _headers(self) -> dict:
        if not settings.tongyi_api_key:
            raise RuntimeError("Tongyi API key not configured")
        return {
            "Authorization": f"Bearer {settings.tongyi_api_key}",
            "Content-Type": "application/json",
            "X-DashScope-Async": "enable",
        }

    def _request(self, method: str, path: str, json_body: dict = None, max_retries: int = 3, async_header: bool = False) -> dict:
        url = f"{TONYI_BASE}{path}"
        headers = self._headers()
        if async_header and method == "POST":
            headers["X-DashScope-Async"] = "enable"
        for attempt in range(max_retries):
            try:
                with httpx.Client(timeout=30) as client:
                    resp = client.request(method, url, headers=headers, json=json_body)
                if resp.status_code == 401:
                    raise RuntimeError("Tongyi API auth failed - check API key")
                if resp.status_code == 429:
                    if attempt < max_retries - 1:
                        time.sleep(5 * (attempt + 1))
                        continue
                    raise RuntimeError("Tongyi API rate limit exceeded")
                if resp.status_code >= 500:
                    if attempt < max_retries - 1:
                        time.sleep(5 * (attempt + 1))
                        continue
                    raise RuntimeError(f"Tongyi API server error: {resp.status_code}")
                return resp.json()
            except httpx.TimeoutException:
                if attempt < max_retries - 1:
                    time.sleep(5)
                    continue
                raise RuntimeError("Tongyi API request timeout")
        raise RuntimeError("Tongyi API request failed after retries")

    def submit_task(self, task: VideoTask) -> str:
        duration = min(max(task.duration_sec or 5, 2), 15)
        body = {
            "model": "wan2.7-t2v-2026-04-25",
            "input": {"prompt": task.prompt},
            "parameters": {
                "duration": duration,
                "ratio": "16:9",
                "resolution": "720P",
                "prompt_extend": True,
                "watermark": False,
            },
        }
        resp = self._request("POST", "/api/v1/services/aigc/video-generation/video-synthesis", json_body=body)
        return resp["output"]["task_id"]

    def query_task(self, task_id: str) -> VideoResult | None:
        resp = self._request("GET", f"/api/v1/tasks/{task_id}")
        output = resp.get("output", {})
        status = output.get("task_status", "")
        if status in ("PENDING", "RUNNING"):
            return None
        if status == "SUCCEEDED":
            return VideoResult(
                video_url=output.get("video_url", ""),
                thumbnail_url="",
                duration=output.get("video_duration", 0),
            )
        if status == "FAILED":
            return VideoResult(
                video_url="", thumbnail_url="", duration=0,
                error_message=output.get("message", "Tongyi task failed"),
            )
        return None
