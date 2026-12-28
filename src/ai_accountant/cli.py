"""コマンドラインエントリポイント。既定は dry-run。"""

from __future__ import annotations

import argparse
import sys

from dotenv import load_dotenv

from ai_accountant.config import Config, ConfigError, load_config
from ai_accountant.field_cache import FieldCache
from ai_accountant.failure_store import FailureStore
from ai_accountant.journal import Journal
from ai_accountant.ledger import Ledger
from ai_accountant.llm import OpenAiCompatibleClient, StrataFieldExtractor
from ai_accountant.pipeline import ReceiptPipeline
from ai_accountant.planner import PlacementPlanner
from ai_accountant.progress import StdoutProgress
from ai_accountant.report import render_report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="ai-accountant",
        description="inbox の領収書を判定し、配置先へ振り分ける（既定は dry-run）",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="移動せず抽出結果と配置予定だけ表示する（既定）",
    )
    mode.add_argument(
        "--apply",
        action="store_true",
        help="実際にファイルを移動し、台帳と移動ログを書き込む",
    )
    return parser.parse_args(argv)


def build_pipeline(config: Config) -> ReceiptPipeline:
    client = OpenAiCompatibleClient(
        base_url=config.strata_base_url,
        api_key=config.strata_api_key,
        model=config.strata_model,
        timeout=config.llm_timeout_seconds,
    )
    return ReceiptPipeline(
        config=config,
        field_extractor=StrataFieldExtractor(client),
        ledger=Ledger(config.ledger_path),
        failures=FailureStore(config.failures_path),
        field_cache=FieldCache(config.field_cache_path),
        journal=Journal(config.journal_path),
        planner=PlacementPlanner(config.dest_dir),
        progress=StdoutProgress(),
    )


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    load_dotenv()
    dry_run = not args.apply
    try:
        config = load_config(dry_run=dry_run)
    except ConfigError as exc:
        print(f"設定エラー: {exc}", file=sys.stderr)
        return 2

    pipeline = build_pipeline(config)
    reports = pipeline.process_inbox()
    print()
    print(
        render_report(
            reports,
            dry_run=config.dry_run,
            inbox_dir=config.inbox_dir,
            dest_dir=config.dest_dir,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
