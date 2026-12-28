"""環境変数から設定を読み込む。

パスの既定値は「配置先配下」か「ユーザーの状態ディレクトリ」に寄せ、
環境変数で上書きできるようにしてある。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

DEFAULT_MIN_AGE_SECONDS = 120
DEFAULT_MAX_ATTEMPTS = 3
DEFAULT_LLM_TIMEOUT_SECONDS = 30.0
DEFAULT_STRATA_BASE_URL = "http://localhost:8080/v1"
DEFAULT_STRATA_MODEL = "strata"
REVIEW_DIR_NAME = "要確認"
LEDGER_FILE_NAME = "ledger.jsonl"


class ConfigError(RuntimeError):
    """設定が不足・不正なときに送出する。"""


@dataclass(frozen=True)
class Config:
    inbox_dir: Path
    dest_dir: Path
    review_dir: Path
    state_dir: Path
    ledger_path: Path
    strata_base_url: str
    strata_model: str
    strata_api_key: str
    dry_run: bool = True
    min_age_seconds: int = DEFAULT_MIN_AGE_SECONDS
    max_attempts: int = DEFAULT_MAX_ATTEMPTS
    llm_timeout_seconds: float | None = DEFAULT_LLM_TIMEOUT_SECONDS

    @property
    def failures_path(self) -> Path:
        return self.state_dir / "failures.json"

    @property
    def field_cache_dir(self) -> Path:
        return self.state_dir / "field_cache"

    @property
    def journal_path(self) -> Path:
        return self.state_dir / "moves.jsonl"


def _required_path(env: Mapping[str, str], key: str) -> Path:
    raw = env.get(key, "").strip()
    if not raw:
        raise ConfigError(f"環境変数 {key} が設定されていません")
    return Path(raw).expanduser()


def _optional_path(env: Mapping[str, str], key: str, default: Path) -> Path:
    raw = env.get(key, "").strip()
    return Path(raw).expanduser() if raw else default


def _int_env(env: Mapping[str, str], key: str, default: int) -> int:
    raw = env.get(key, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"環境変数 {key} は整数である必要があります: {raw!r}") from exc


def _float_env(env: Mapping[str, str], key: str, default: float) -> float:
    raw = env.get(key, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ConfigError(f"環境変数 {key} は数値である必要があります: {raw!r}") from exc


def _default_state_dir(env: Mapping[str, str]) -> Path:
    xdg = env.get("XDG_STATE_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else Path.home() / ".local" / "state"
    return base / "ai-accountant"


def load_config(env: Mapping[str, str] | None = None, *, dry_run: bool = True) -> Config:
    """環境変数マッピングから Config を組み立てる。

    ``dry_run`` は CLI 引数から渡す（既定は True）。
    """
    env = os.environ if env is None else env

    inbox_dir = _required_path(env, "RECEIPT_INBOX_DIR")
    dest_dir = _required_path(env, "RECEIPT_DEST_DIR")

    if not inbox_dir.is_dir():
        raise ConfigError(f"RECEIPT_INBOX_DIR がディレクトリではありません: {inbox_dir}")
    if inbox_dir.resolve() == dest_dir.resolve():
        raise ConfigError("RECEIPT_INBOX_DIR と RECEIPT_DEST_DIR に同じディレクトリは指定できません")

    review_dir = _optional_path(env, "RECEIPT_REVIEW_DIR", dest_dir / REVIEW_DIR_NAME)
    state_dir = _optional_path(env, "RECEIPT_STATE_DIR", _default_state_dir(env))
    ledger_path = _optional_path(env, "RECEIPT_LEDGER_PATH", dest_dir / LEDGER_FILE_NAME)

    api_key = env.get("STRATA_API_KEY", "").strip()
    if not api_key:
        raise ConfigError("環境変数 STRATA_API_KEY が設定されていません")

    base_url = env.get("STRATA_BASE_URL", "").strip() or DEFAULT_STRATA_BASE_URL
    model = env.get("STRATA_MODEL", "").strip() or DEFAULT_STRATA_MODEL

    min_age = _int_env(env, "RECEIPT_MIN_AGE_SECONDS", DEFAULT_MIN_AGE_SECONDS)
    max_attempts = _int_env(env, "RECEIPT_MAX_ATTEMPTS", DEFAULT_MAX_ATTEMPTS)
    timeout = _float_env(env, "STRATA_TIMEOUT_SECONDS", DEFAULT_LLM_TIMEOUT_SECONDS)
    if min_age < 0 or max_attempts < 1 or timeout <= 0:
        raise ConfigError("RECEIPT_MIN_AGE_SECONDS>=0, RECEIPT_MAX_ATTEMPTS>=1, STRATA_TIMEOUT_SECONDS>0 が必要です")

    return Config(
        inbox_dir=inbox_dir,
        dest_dir=dest_dir,
        review_dir=review_dir,
        state_dir=state_dir,
        ledger_path=ledger_path,
        strata_base_url=base_url,
        strata_model=model,
        strata_api_key=api_key,
        dry_run=dry_run,
        min_age_seconds=min_age,
        max_attempts=max_attempts,
        llm_timeout_seconds=timeout,
    )
