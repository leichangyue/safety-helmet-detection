"""Desktop transport for the shared monitoring service."""

import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import httpx


class Client:
    def __init__(self, base_url):
        password = os.getenv("YOLO_MONITOR_PASSWORD")
        self.http = httpx.Client(base_url=base_url, timeout=10, trust_env=False,
                                 auth=("operator", password) if password else None)

    def request(self, method, path, **kwargs):
        try:
            response = self.http.request(method, "/api/" + path, **kwargs)
        except httpx.RequestError as error:
            raise RuntimeError("检测服务暂不可用，请检查连接或设置页。") from error
        if response.is_error:
            try:
                detail = response.json().get("detail")
            except ValueError:
                detail = None
            raise RuntimeError(detail if isinstance(detail, str) else f"服务请求失败 ({response.status_code})")
        return response

    def get(self, path, **kwargs):
        return self.request("GET", path, **kwargs).json()

    def post(self, path, **kwargs):
        return self.request("POST", path, **kwargs).json()

    def patch(self, path, **kwargs):
        return self.request("PATCH", path, **kwargs).json()

    def upload(self, path, file):
        file = Path(file)
        with file.open("rb") as stream:
            return self.post(path, files={"file": (file.name, stream)}, timeout=120)

    def image(self, path):
        return self.request("GET", path).content

    def save_video(self, identifier, destination):
        destination = Path(destination)
        temporary = None
        try:
            with self.http.stream("GET", f"/api/sessions/{identifier}/video", timeout=60) as response:
                if response.is_error:
                    raise RuntimeError("无法下载标注视频，结果可能已清理。")
                with NamedTemporaryFile(dir=destination.parent, delete=False) as output:
                    temporary = Path(output.name)
                    for chunk in response.iter_bytes():
                        output.write(chunk)
            temporary.replace(destination)
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)
