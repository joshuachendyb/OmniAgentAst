# -*- coding: utf-8 -*-
# 2026-11-29 小欧 - 新建 VAPID 密钥加载/生成。
#   密钥落 config/vapid.json(与 config.yaml 同目录, 该目录已 gitignore);
#   路径经 get_config_path() 的父目录推导, 不复用 get_config_path("vapid.json")——
#   config.py 的 OMNI_CONFIG_PATH 分支会忽略 filename 直接返回 config.yaml 路径。
#   环境变量优先(部署不落盘私钥); 文件 mtime 变化即重载(密钥轮转免重启)。
"""vapid — WebPush VAPID 密钥加载/生成 — 小欧 2026-11-29"""
import base64
import json
import os
from pathlib import Path
from typing import Dict, Optional, Tuple

from app.config import get_config_path
from app.logger import logger

_ENV_PUB = "OMNI_VAPID_PUBLIC_KEY"
_ENV_PRIV = "OMNI_VAPID_PRIVATE_KEY"
_DEFAULT_SUBJECT = "mailto:admin@localhost"

_cache: Optional[Dict[str, str]] = None
_cache_mtime: float = 0.0


def _vapid_path() -> Path:
    return Path(get_config_path()).parent / "vapid.json"


def _subject() -> str:
    return os.getenv("OMNI_VAPID_SUBJECT") or _DEFAULT_SUBJECT


def _generate() -> Dict[str, str]:
    """生成一对 VAPID 密钥; 私钥以 PEM 文本存储, 公钥为浏览器可直接用的 b64url(无 padding)。"""
    from py_vapid import Vapid
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    v = Vapid()
    v.generate_keys()
    raw_pub = v.public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    pub = base64.urlsafe_b64encode(raw_pub).rstrip(b"=").decode("ascii")
    priv = v.private_pem().decode("ascii")
    return {"public_key": pub, "private_key": priv}


def _read_disk(path: Path) -> Optional[Dict[str, str]]:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        if d.get("public_key") and d.get("private_key"):
            return {"public_key": d["public_key"], "private_key": d["private_key"]}
    except FileNotFoundError:
        return None
    except Exception as e:
        logger.warning(f"[WebPush] vapid.json 解析失败, 将重新生成: {e!r}")
    return None


def _write_disk(path: Path, d: Dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("vapid.json.tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass  # Windows ACL 不认 POSIX 位, 忽略


def load_vapid() -> Tuple[str, str]:
    """返回 (public_key_b64url, private_pem); 环境变量 > 磁盘 > 新生成。"""
    global _cache, _cache_mtime
    env_pub, env_priv = os.getenv(_ENV_PUB), os.getenv(_ENV_PRIV)
    if env_pub and env_priv:
        return env_pub, env_priv

    path = _vapid_path()
    try:
        mtime = path.stat().st_mtime
    except FileNotFoundError:
        mtime = 0.0
    if _cache is not None and mtime == _cache_mtime:
        return _cache["public_key"], _cache["private_key"]

    d = _read_disk(path)
    if d is None:
        d = _generate()
        try:
            _write_disk(path, d)
            mtime = path.stat().st_mtime
            logger.info(f"[WebPush] 已生成新的 VAPID 密钥: {path}")
        except Exception as e:
            mtime = 0.0
            logger.error(f"[WebPush] VAPID 写盘失败(本次仅内存有效): {e!r}")
    _cache = d
    _cache_mtime = mtime
    return d["public_key"], d["private_key"]


def public_key() -> str:
    return load_vapid()[0]


def subject() -> str:
    return _subject()
