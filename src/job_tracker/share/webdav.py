"""极简 WebDAV 客户端：只做发布/订阅需要的四件事。

用坚果云实测：账号是登录邮箱，密码是「第三方应用密码」。
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Dict, Optional, Tuple
from urllib.parse import quote

import requests

from ..config import REMOTE_FILENAME

log = logging.getLogger(__name__)

PROBE_NAME = "_write_probe.txt"


class WebDavError(Exception):
    """带人话的 WebDAV 错误。"""

    def __init__(self, message: str, kind: str = "error", status: Optional[int] = None):
        super().__init__(message)
        self.message = message
        self.kind = kind      # auth / not_found / busy / network / error
        self.status = status


def normalize_dir(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    if not url.lower().startswith(("http://", "https://")):
        raise WebDavError("地址需要以 https:// 开头", kind="error")
    return url if url.endswith("/") else url + "/"


@dataclass
class WebDavConfig:
    directory: str
    username: str
    password: str
    filename: str = REMOTE_FILENAME
    timeout: float = 15.0

    @property
    def base(self) -> str:
        return normalize_dir(self.directory)

    @property
    def file_url(self) -> str:
        return self.base + quote(self.filename)

    @property
    def ready(self) -> bool:
        return bool(self.base and self.username and self.password)


class WebDavClient:
    def __init__(self, config: WebDavConfig, session: Optional[requests.Session] = None):
        self.config = config
        self.session = session or requests.Session()

    # ------------------------------------------------------------ 内部

    @property
    def _auth(self) -> Tuple[str, str]:
        return (self.config.username, self.config.password)

    def _raise_for(self, response: requests.Response, action: str) -> None:
        status = response.status_code
        if status in (200, 201, 204, 207, 405):
            return
        if status == 401:
            raise WebDavError("账号或应用密码不正确（应用密码不是登录密码）", "auth", status)
        if status == 403:
            raise WebDavError("没有权限访问该目录", "auth", status)
        if status == 404:
            raise WebDavError("目录或文件不存在", "not_found", status)
        if status in (429, 503):
            raise WebDavError("网盘暂时限流，稍后重试", "busy", status)
        raise WebDavError("%s失败：HTTP %d" % (action, status), "error", status)

    def _request(self, method: str, url: str, **kwargs):
        try:
            return self.session.request(
                method, url, auth=self._auth, timeout=self.config.timeout, **kwargs
            )
        except requests.Timeout as exc:
            raise WebDavError("连接网盘超时，请检查网络", "network") from exc
        except requests.RequestException as exc:
            raise WebDavError("连接网盘失败：%s" % exc.__class__.__name__, "network") from exc

    # ------------------------------------------------------------ 操作

    def ensure_dir(self) -> None:
        url = self.config.base
        response = self._request("MKCOL", url)
        if response.status_code in (201, 405, 301):
            return
        if response.status_code == 409:
            raise WebDavError("上级目录不存在，请先在网盘里建好", "not_found", 409)
        self._raise_for(response, "创建目录")

    def put_bytes(self, data: bytes) -> None:
        self.put_named(self.config.filename, data)

    def put_named(self, filename: str, data: bytes) -> None:
        response = self._request(
            "PUT",
            self.config.base + quote(filename),
            data=data,
            headers={"Content-Type": "application/octet-stream"},
        )
        self._raise_for(response, "上传")

    def get_bytes(self) -> bytes:
        return self.get_named(self.config.filename)

    def get_named(self, filename: str) -> bytes:
        response = self._request("GET", self.config.base + quote(filename))
        if response.status_code == 404:
            raise WebDavError("网盘上还没有共享文件（对方还没发布过）", "not_found", 404)
        self._raise_for(response, "下载")
        return response.content

    def delete(self, name: str) -> None:
        response = self._request("DELETE", self.config.base + quote(name))
        if response.status_code not in (200, 204, 404):
            self._raise_for(response, "删除")

    # ------------------------------------------------------------ 自检

    def check(self) -> str:
        """建目录 → 写探针 → 读回 → 删除，验证读、写、目录权限。"""
        self.ensure_dir()
        probe_url = self.config.base + PROBE_NAME
        put = self._request("PUT", probe_url, data=b"ok")
        self._raise_for(put, "写入测试文件")
        got = self._request("GET", probe_url)
        self._raise_for(got, "读取测试文件")
        if got.content != b"ok":
            raise WebDavError("读回内容不一致，请检查目录权限", "error")
        self.delete(PROBE_NAME)
        return "连接成功：目录可读写（%s）" % self.config.base
