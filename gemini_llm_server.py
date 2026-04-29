#!/usr/bin/env python3
"""
Gemini Protocol + LLM Server
============================
gemini:// プロトコルでアクセスすると、URLパスをプロンプトとして
LLMに問い合わせ、gemtext形式で応答を返すサーバー。

Usage:
    python gemini_llm_server.py

    # 別ターミナルからテスト（TLS自己署名証明書を無視）:
    # geminiクライアント or:
    #   openssl s_client -connect localhost:1965 -quiet <<< "gemini://localhost/ask/量子力学とは"
"""

import asyncio
import ssl
import subprocess
import os
import sys
import json
import re
from urllib.parse import unquote, quote
from pathlib import Path

from google import genai
from google.genai import types

# ---------------------------------------------------------------------------
# 設定
# ---------------------------------------------------------------------------
HOST = "0.0.0.0"
PORT = 1965
CERT_DIR = Path(__file__).parent / "certs"
CERT_FILE = CERT_DIR / "cert.pem"
KEY_FILE = CERT_DIR / "key.pem"

# GEMINI API (環境変数 GEMINI_API_KEY を使用)
GEMINI_MODEL = "gemini-3.1-flash-lite-preview"


# ---------------------------------------------------------------------------
# 自己署名TLS証明書の生成
# ---------------------------------------------------------------------------
def ensure_certs():
    """TLS証明書がなければ自己署名証明書を生成"""
    CERT_DIR.mkdir(exist_ok=True)
    if CERT_FILE.exists() and KEY_FILE.exists():
        return
    print("[*] 自己署名TLS証明書を生成中...")
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-keyout",
            str(KEY_FILE),
            "-out",
            str(CERT_FILE),
            "-days",
            "365",
            "-nodes",
            "-subj",
            "/CN=localhost",
        ],
        check=True,
        capture_output=True,
    )
    print("[*] 証明書生成完了")


# ---------------------------------------------------------------------------
# LLM呼び出し
# ---------------------------------------------------------------------------
def has_api_key() -> bool:
    return bool(os.environ.get("GEMINI_API_KEY"))


async def query_llm_real(prompt: str) -> dict:
    """Gemini APIに問い合わせ（APIキーがある場合）"""

    system_prompt = """あなたはGeminiプロトコル上で動作する知識探索AIです。
ユーザーの質問に対して、明快で構造的な回答を提供してください。

回答は以下のJSON形式で返してください（他のテキストは一切不要）:
{
  "title": "回答のタイトル",
  "sections": [
    {
      "heading": "セクション見出し（省略可）",
      "body": "本文テキスト。改行は\\nで。"
    }
  ],
  "related": [
    {
      "prompt": "関連する質問文（URLパスになる）",
      "label": "リンクのラベル"
    }
  ]
}

- sectionsは1〜4個程度
- relatedは3〜5個程度
- 回答は日本語で。質問が英語なら英語で。
- JSON以外は絶対に出力しないでください。Markdownのコードブロックも不要です。"""

    def _call():
        client = genai.Client()
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                max_output_tokens=2048,
            ),
        )
        return response.text

    raw = await asyncio.to_thread(_call)
    raw = raw.strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {
            "title": "回答",
            "sections": [{"heading": None, "body": raw}],
            "related": [],
        }


async def query_llm(prompt: str) -> dict:
    """APIキーがあれば本物、なければデモ応答"""
    if has_api_key():
        return await query_llm_real(prompt)
    else:
        raise NotImplementedError(
            "APIキーが設定されていないため、LLM呼び出しはできません。"
        )


# ---------------------------------------------------------------------------
# gemtext整形
# ---------------------------------------------------------------------------
def format_gemtext(data: dict, original_prompt: str) -> str:
    """LLMの構造化レスポンスをgemtext形式に変換"""
    lines = []

    # タイトル
    lines.append(f"# {data.get('title', '回答')}")
    lines.append("")

    # セクション
    for section in data.get("sections", []):
        heading = section.get("heading")
        if heading:
            lines.append(f"## {heading}")
            lines.append("")
        body = section.get("body", "")
        # gemtextでは段落は空行区切り
        for paragraph in body.split("\n"):
            p = paragraph.strip()
            if p:
                lines.append(p)
                lines.append("")

    # 関連トピックのリンク
    related = data.get("related", [])
    if related:
        lines.append("## 関連トピック")
        lines.append("")
        for item in related:
            encoded = quote(item["prompt"], safe="")
            lines.append(f"=> /ask/{encoded} → {item['label']}")
        lines.append("")

    # ナビゲーション
    lines.append("---")
    lines.append("=> / 🏠 トップに戻る")
    lines.append("=> /ask/ 🔍 新しい質問をする")
    lines.append("")
    lines.append(f"Powered by Gemini Protocol + Gemini API")

    return "\r\n".join(lines)


def format_top_page() -> str:
    """トップページのgemtext"""
    return "\r\n".join(
        [
            "# 🌐 Gemini × LLM 知識探索サーバー",
            "",
            "Geminiプロトコルを通じてLLMに質問できます。",
            "URLのパスに質問を書くか、下のリンクから試してください。",
            "",
            "## 使い方",
            "",
            "gemini://localhost/ask/ここに質問を書く",
            "",
            "## 試してみる",
            "",
            f"=> /ask/{quote('量子力学の観測問題とは', safe='')} 量子力学の観測問題とは",
            f"=> /ask/{quote('日本語の敬語の体系を教えて', safe='')} 日本語の敬語の体系を教えて",
            f"=> /ask/{quote('Geminiプロトコルの設計思想', safe='')} Geminiプロトコルの設計思想",
            f"=> /ask/{quote('関数型プログラミングの利点', safe='')} 関数型プログラミングの利点",
            f"=> /ask/{quote('シュレーディンガーの猫を小学生に説明して', safe='')} シュレーディンガーの猫を小学生に説明して",
            "",
            "---",
            "Powered by Gemini Protocol + Gemini API",
        ]
    )


def format_input_page() -> str:
    """入力要求ページ（Geminiの10 ステータス）"""
    # Gemini status 10 = INPUT: クライアントにテキスト入力を促す
    return None  # 特殊ハンドリング


# ---------------------------------------------------------------------------
# Geminiプロトコル処理
# ---------------------------------------------------------------------------
async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
    """1つのGeminiリクエストを処理"""
    peer = writer.get_extra_info("peername")
    try:
        # Geminiリクエスト: "gemini://host/path\r\n" (最大1024バイト)
        raw_request = await asyncio.wait_for(reader.readline(), timeout=10)
        request_url = raw_request.decode("utf-8").strip()
        print(f"[←] {peer}: {request_url}")

        # URLパース（簡易）
        path = "/"
        if "://" in request_url:
            after_scheme = request_url.split("://", 1)[1]
            if "/" in after_scheme:
                path = "/" + after_scheme.split("/", 1)[1]

        path = unquote(path)

        # ルーティング
        if path == "/" or path == "":
            # トップページ
            body = format_top_page()
            response = f"20 text/gemini; charset=utf-8\r\n{body}"

        elif path == "/ask/" or path == "/ask":
            # 入力要求（Gemini INPUT status）
            response = "10 質問を入力してください\r\n"

        elif path.startswith("/ask/"):
            # LLMに問い合わせ
            prompt = path[5:].strip()
            if not prompt:
                response = "10 質問を入力してください\r\n"
            else:
                print(f"[?] LLMに問い合わせ中: {prompt[:60]}...")
                try:
                    data = await query_llm(prompt)
                    body = format_gemtext(data, prompt)
                    response = f"20 text/gemini; charset=utf-8\r\n{body}"
                    print(f"[✓] 回答生成完了")
                except Exception as e:
                    print(f"[✗] LLMエラー: {e}")
                    body = f"# エラー\r\n\r\nLLMへの問い合わせ中にエラーが発生しました。\r\n\r\n{e}\r\n\r\n=> / トップに戻る"
                    response = f"20 text/gemini; charset=utf-8\r\n{body}"

        else:
            # 不明なパス → トップへリダイレクト
            response = "30 /\r\n"

        writer.write(response.encode("utf-8"))
        await writer.drain()

    except asyncio.TimeoutError:
        print(f"[✗] {peer}: タイムアウト")
    except Exception as e:
        print(f"[✗] {peer}: {e}")
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# サーバー起動
# ---------------------------------------------------------------------------
async def run_server():
    ensure_certs()

    ssl_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ssl_ctx.load_cert_chain(str(CERT_FILE), str(KEY_FILE))
    # Geminiはクライアント証明書をオプションで受け付ける
    ssl_ctx.verify_mode = ssl.CERT_NONE

    server = await asyncio.start_server(handle_client, HOST, PORT, ssl=ssl_ctx)

    mode = "🟢 LIVE (Gemini API)" if has_api_key() else "🟡 DEMO (スタブ応答)"
    print(f"""
╔══════════════════════════════════════════════════════╗
║   🌐 Gemini × LLM Server                            ║
║   Listening on gemini://localhost:{PORT}/              ║
║   Mode: {mode:<43}║
║                                                      ║
║   テスト:                                             ║
║   $ python gemini_client.py                          ║
║   $ python gemini_client.py "量子力学とは"             ║
║                                                      ║
║   Ctrl+C で停止                                      ║
╚══════════════════════════════════════════════════════╝
""")

    async with server:
        await server.serve_forever()


def main():
    try:
        asyncio.run(run_server())
    except KeyboardInterrupt:
        print("\n[*] サーバー停止")


if __name__ == "__main__":
    main()
