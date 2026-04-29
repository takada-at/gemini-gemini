# 🌐 Gemini × LLM 知識探索サーバー

Geminiプロトコル（RFC風仕様: [geminiprotocol.net](https://geminiprotocol.net/)）上で
LLM（Gemini）を動かし、URLベースの対話的知識探索を実現するサーバーとクライアント。

## アーキテクチャ

```
[Geminiクライアント]                    [サーバー]
     │                                    │
     │ gemini://host/ask/量子力学とは       │
     ├──────────────────────────────────→ │
     │         TLS 1.3                    │  URLパスをパース
     │                                    │  → Gemini API に問い合わせ
     │                                    │  → JSON応答をgemtextに変換
     │    20 text/gemini                  │
     │    # 量子力学                       │
     │    本文...                          │
     │    => /ask/関連トピック1 ラベル       │
     │ ←──────────────────────────────── │
     │                                    │
     │ （ユーザーがリンクを選択）             │
     │ gemini://host/ask/関連トピック1      │
     ├──────────────────────────────────→ │
     ...
```

## セットアップ

```bash
uv sync
export GEMINI_API_KEY="..."
```

## 起動

```bash
# サーバー起動（初回は自己署名TLS証明書を自動生成）
python gemini_llm_server.py

# クライアント（別ターミナル）
python gemini_client.py              # 対話モード
python gemini_client.py "量子力学とは"  # 単発質問
python gemini_client.py -i           # 対話モード（明示）
```

APIキーがない場合はデモモード（スタブ応答）で動作します。

## 既存のGeminiクライアントでも使える

- [Lagrange](https://gmi.skyjake.fi/lagrange/) (GUI)
- [Amfora](https://github.com/makeworld-the-web/amfora) (TUI)
- [gmni](https://sr.ht/~sircmpwn/gmni/) (CLI)

```
# 例: gmni
gmni gemini://localhost:1965/ask/日本語の敬語の使い分け
```

## Geminiプロトコルの特性とLLMの相性

| Geminiの特徴 | LLM連携での利点 |
|---|---|
| TLS必須 | クライアント証明書で安全なユーザー識別 |
| 1行リクエスト（URLのみ） | URLパス＝プロンプトという直感的設計 |
| gemtext（シンプルなマークアップ） | LLM出力をほぼそのまま配信可能 |
| ステータス10（INPUT） | サーバー主導のテキスト入力要求 |
| ヘッダーなし・Cookie無し | ステートレス＋証明書ベースの個人化 |

## ファイル構成

- `gemini_llm_server.py` - Geminiプロトコルサーバー + LLM連携
- `gemini_client.py` - ANSIカラー対応の対話型クライアント
- `certs/` - 自動生成されるTLS証明書（初回起動時）