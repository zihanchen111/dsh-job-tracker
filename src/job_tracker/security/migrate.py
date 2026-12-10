"""把旧版本以明文保存的凭据迁移为 DPAPI 密文。"""
from __future__ import annotations

import logging

from .secret_store import SecretError, is_encrypted, protect

log = logging.getLogger(__name__)

SECRET_KEYS = ("publish_password", "remote_password", "llm_api_key")


def encrypt_existing(settings) -> int:
    """加密 settings 中仍是明文的凭据，返回迁移数量。

    解密失败时保留原值并记录警告，避免因为换机器/换用户导致设置无法保存。
    """
    migrated = 0
    for key in SECRET_KEYS:
        try:
            value = str(settings.get(key) or "")
        except Exception:  # noqa: BLE001
            continue
        if not value or is_encrypted(value):
            continue
        try:
            settings.set(key, protect(value))
            migrated += 1
        except SecretError as exc:
            log.warning("凭据 %s 迁移失败：%s", key, exc)
    return migrated
