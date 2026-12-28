# ai-accountant

Nextcloud から同期された inbox に置かれた領収書を判定し、配置先へ振り分けるツール。
既定は **dry-run**（ファイルを移動せず、抽出結果と配置予定を表示）。
抽出に成功した項目は md5 で状態ディレクトリにキャッシュされ、同じファイルの `--apply` で再利用されます。

## 使い方

```bash
uv sync
uv run ai-accountant            # dry-run（既定）
uv run ai-accountant --apply    # 実際に移動し、台帳・移動ログを書く
```

設定は `.env`（`python-dotenv` で読み込み）または環境変数から渡す。
項目は `.env.example` を参照。
strata のタイムアウトは `STRATA_TIMEOUT_SECONDS`（既定30秒）または
`uv run ai-accountant --timeout 60` のように CLI の `--timeout` で指定できる。
タイムアウトを無効にしたい場合は `--no-timeout` を付ける。

処理中は各工程（スキャン、md5、MIME 判定、テキスト抽出、strata 抽出、配置予定、
移動、要確認送り）の進捗を STDOUT に即時出力し、最後に結果一覧を表示する。

## 処理の流れ

```mermaid
flowchart TD
    A["開始: uv run ai-accountant"] --> B["設定読み込み（.env / 環境変数）<br/>既定は dry-run"]
    B --> C["inbox をスキャン"]
    C --> D{"mtime が RECEIPT_MIN_AGE_SECONDS 以上前?"}
    D -->|"いいえ"| D1["スキップ: 更新直後<br/>次回に回す"]
    D -->|"はい"| E["md5 を計算"]
    E --> F{"md5 は台帳に既出?"}
    F -->|"はい"| F1["スキップ: 処理済み（冪等）"]
    F -->|"いいえ"| G["MIME type を判定<br/>先頭バイト優先"]
    G --> C{"抽出項目の md5 キャッシュあり?"}
    C -->|"はい"| L
    C -->|"いいえ"| H["入口を振り分け"]
    H --> H1["application/pdf<br/>テキスト層を抽出"]
    H --> H2["text/plain / text/html<br/>そのままテキスト化"]
    H --> H3["image/*<br/>未対応の枠のみ"]
    H --> H4["その他"]
    H1 --> I{"テキストを取得できた?"}
    H2 --> I
    H3 --> R
    H4 --> R
    I -->|"いいえ（空・暗号化・破損）"| R["要確認行き"]
    I -->|"はい"| J["strata（OpenAI 互換 API）に依頼<br/>種類・日付・店名・金額を JSON で抽出"]
    J --> K{"strata の応答は?"}
    K -->|"到達不能（eGPU 電源 OFF 等）"| K1["失敗回数を +1"]
    K1 --> K2{"RECEIPT_MAX_ATTEMPTS 回に達した?"}
    K2 -->|"いいえ"| K3["保留: 次回に回す"]
    K2 -->|"はい"| R
    K -->|"JSON 不正・項目欠け"| R
    K -->|"kind が other"| R
    K -->|"成功（receipt / credit_card_statement / statement）"| K4["抽出項目を検証<br/>dry-run なら md5 キャッシュへ保存"]
    K4 --> L["配置先を決定<br/>配置先/YYYY/YYYYMMDD_種類_店名_index.ext<br/>店名は正規化・危険文字除去してから使用"]
    L --> M{"dry-run?"}
    M -->|"はい"| M1["表示のみ: 配置予定"]
    M -->|"いいえ（--apply）"| M2["ファイルを移動<br/>台帳に追記<br/>移動ログに記録<br/>失敗回数をクリア<br/>利用したキャッシュを削除"]
    R --> O{"dry-run?"}
    O -->|"はい"| O1["表示のみ: 要確認予定"]
    O -->|"いいえ（--apply）"| O2["要確認フォルダへ移動<br/>移動ログに記録<br/>失敗回数をクリア"]
```

1. `RECEIPT_INBOX_DIR` をスキャン（mtime が `RECEIPT_MIN_AGE_SECONDS` 秒以上前のものだけ）
2. md5 を計算し、台帳（`ledger.jsonl`）に既出ならスキップ（冪等）
3. 同じ md5 の抽出項目キャッシュがあれば再利用。なければ MIME type で入口を振り分け（`mime.py` → `extractors/registry.py`）
   - `application/pdf`: テキスト層を抽出。空・暗号化・破損は要確認へ
   - `text/plain`, `text/html`: そのままテキスト化
   - `image/*`: 将来 OCR 対応の枠のみ。現状は要確認へ
   - その他: 要確認へ
4. strata（OpenAI 互換 API）に書類の種類（`kind`）・日付・店名・金額だけを JSON で抽出させる
   - 到達不能（eGPU 電源OFF等）: 次回に回す。失敗回数を数え、`RECEIPT_MAX_ATTEMPTS` 回で要確認へ
   - JSON 不正・項目欠け: 要確認へ
   - `kind` は `receipt`（領収書・レシート）、`credit_card_statement`（クレジットカード明細）、`statement`（普通の明細書）、`other`（その他）
   - `other` は要確認へ
5. 配置先を決める（`配置先/YYYY/YYYYMMDD_種類_店名_index.ext`、金額は入れない）
   - 種類の固定値は `領収書` / `クレジットカード明細` / `明細書`
   - 店名は NFKC 正規化・危険文字除去・長さ制限してから使う。LLM 出力をそのままパスにしない
6. dry-run なら配置予定を表示し、成功した抽出項目を状態ディレクトリにキャッシュ。`--apply` は同じ md5 のキャッシュを再利用し、移動 → 台帳追記 → 移動ログ追記
   - 配置パス自体はキャッシュせず、apply 時点で連番を再計算する（dry-run 後に配置先が変わっても衝突しないようにする）

## ディレクトリの提案

- 要確認フォルダ: `RECEIPT_REVIEW_DIR`、未設定時は `RECEIPT_DEST_DIR/要確認`。
  Nextcloud 側でそのまま手動確認できるよう配置先配下に置く。別の場所にしたければ環境変数で上書き。
- 状態ディレクトリ: `RECEIPT_STATE_DIR`、未設定時は `~/.local/state/ai-accountant`。
  Nextcloud の同期ノイズを避けるため配置先の外に置く。以下を保存:
  - `failures.json`: strata 失敗回数（md5 ごと）
  - `field_cache/<md5>.json`: dry-run で成功した抽出項目（1件1ファイル、中身は date/store/amount）。apply 成功後に該当ファイルを削除
  - `moves.jsonl`: 移動・要確認・エラーの追記ログ
- 台帳: `RECEIPT_LEDGER_PATH`、未設定時は `RECEIPT_DEST_DIR/ledger.jsonl`（JSON Lines）。
  1行に日付・店名・金額・元ファイル名・md5・配置先相対パス・記録時刻。

## ファイル構成

```
src/ai_accountant/
  cli.py               CLI と依存の組み立て
  config.py            環境変数の読み込み・検証
  models.py            値オブジェクト・レポート型
  scanner.py           inbox スキャンと mtime 判定
  mime.py              MIME 判定・入口振り分け
  extractors/          テキスト抽出工程（差し替え可能）
    base.py            TextExtractor Protocol
    registry.py        MIME → 抽出器の選択
    pdf.py / text.py / image.py
  llm/                 strata 連携
    client.py          OpenAI 互換 API クライアント
    fields.py          プロンプト・JSON 検証（ReceiptFieldExtractor）
  naming.py            ファイル名正規化・配置パス決定
  planner.py           同日同名の連番管理
  ledger.py            台帳の読み書き
  failure_store.py     失敗回数の永続化
  journal.py           移動ログ
  pipeline.py          1ファイル処理のオーケストレーション
  report.py            表示
```

各工程は Protocol / 関数呼び出しで分離してあり、テストでは fake に差し替えている。
画像対応を足すときは `extractors/image.py` の `ImageExtractor` を実装に置き換えるだけでよい。

## テスト

```bash
uv run pytest
```
