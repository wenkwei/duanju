import time
import jwt
import httpx
from config import settings
from providers.base import VideoProvider, VideoTask, VideoResult

KLING_BASE = "https://api-beijing.klingai.com"


class KlingProvider(VideoProvider):
    def name(self) -> str:
        return "kling"

    def _build_jwt(self) -> str:
        ak = settings.kling_api_key
        sk = settings.kling_api_secret
        if not ak or not sk:
            raise RuntimeError("Kling API key or secret not configured")
        payload = {
            "iss": ak,
            "exp": int(time.time()) + 1800,
            "nbf": int(time.time()) - 5,
        }
        return jwt.encode(payload, sk, algorithm="HS256",
                          headers={"alg": "HS256", "typ": "JWT"})

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._build_jwt()}",
            "Content-Type": "application/json",
        }

    def _request(self, method: str, path: str, json_body: dict = None, max_retries: int = 3) -> dict:
        url = f"{KLING_BASE}{path}"
        for attempt in range(max_retries):
            try:
                with httpx.Client(timeout=30) as client:
                    resp = client.request(method, url, headers=self._headers(), json=json_body)
                if resp.status_code == 401:
                    raise RuntimeError("Kling API auth failed - check API key and secret")
                if resp.status_code == 429:
                    if attempt < max_retries - 1:
                        time.sleep(5 * (attempt + 1))
                        continue
                    raise RuntimeError("Kling API rate limit exceeded")
                if resp.status_code >= 500:
                    if attempt < max_retries - 1:
                        time.sleep(5 * (attempt + 1))
                        continue
                    raise RuntimeError(f"Kling API server error: {resp.status_code}")
                data = resp.json()
                if data.get("code") != 0:
                    raise RuntimeError(f"Kling API error: {data.get('message', 'unknown')}")
                return data.get("data", {})
            except httpx.TimeoutException:
                if attempt < max_retries - 1:
                    time.sleep(5)
                    continue
                raise RuntimeError("Kling API request timeout")
        raise RuntimeError("Kling API request failed after retries")

    def submit_task(self, task: VideoTask) -> str:
        duration = min(max(task.duration_sec or 5, 5), 10)
        body = {
            "model_name": "kling-v1",
            "prompt": task.prompt,
            "duration": str(duration),
            "mode": "std",
            "aspect_ratio": "16:9",
        }
        data = self._request("POST", "/v1/videos/text2video", json_body=body)
        return data["task_id"]

    def query_task(self, task_id: str) -> VideoResult | None:
        data = self._request("GET", f"/v1/videos/text2video/{task_id}")
        status = data.get("task_status", "")
        if status in ("submitted", "processing"):
            return None
        if status == "succeed":
            videos = data.get("task_result", {}).get("videos", [])
            if videos:
                return VideoResult(
                    video_url=videos[0].get("url", ""),
                    thumbnail_url=videos[0].get("watermark_url", ""),
                    duration=int(videos[0].get("duration", 0)),
                )
            return VideoResult(video_url="", thumbnail_url="", duration=0)
        if status == "failed":
            return VideoResult(
                video_url="", thumbnail_url="", duration=0,
                error_message=data.get("task_status_msg", "Kling task failed"),
            )
        return None
