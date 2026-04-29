#!/usr/bin/env python3
"""
Gemini Protocol クライアント（テスト・対話用）
=============================================
サーバーに接続してgemtextを表示し、リンクを選んで対話的に探索できる。

Usage:
    python gemini_client.py                      # トップページ表示
    python gemini_client.py "量子力学とは"         # 直接質問
    python gemini_client.py -i                    # 対話モード
"""

from argparse import ArgumentParser
from urllib.parse import quote, unquote
import asyncio
import ssl
import sys
import re

HOST = "localhost"
PORT = 1965


# ---------------------------------------------------------------------------
# ANSIカラー
# ---------------------------------------------------------------------------
class C:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    H1 = "\033[1;36m"  # シアン太字
    H2 = "\033[1;33m"  # 黄色太字
    H3 = "\033[33m"  # 黄色
    LINK = "\033[1;35m"  # マゼンタ太字
    LINK_N = "\033[35m"  # マゼンタ
    PRE = "\033[32m"  # 緑
    INPUT = "\033[1;32m"  # 緑太字
    ERROR = "\033[1;31m"  # 赤太字
    META = "\033[2;37m"  # グレー


async def gemini_request(path: str) -> tuple[int, str, str]:
    """Geminiリクエストを送信し、(status, meta, body) を返す"""
    ssl_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE

    reader, writer = await asyncio.open_connection(HOST, PORT, ssl=ssl_ctx)

    url = f"gemini://{HOST}:{PORT}{path}"
    writer.write(f"{url}\r\n".encode("utf-8"))
    await writer.drain()

    # レスポンス読み取り
    data = await reader.read(65536)
    writer.close()
    await writer.wait_closed()

    text = data.decode("utf-8")

    # ステータス行をパース
    first_line_end = text.index("\r\n") if "\r\n" in text else text.index("\n")
    status_line = text[:first_line_end]
    body = text[first_line_end:].lstrip("\r\n")

    status = int(status_line[:2])
    meta = status_line[3:].strip()

    return status, meta, body


def render_gemtext(body: str) -> list[dict]:
    """gemtextを端末にカラー表示し、リンク一覧を返す"""
    links = []
    in_pre = False
    link_num = 0

    for line in body.split("\n"):
        line = line.rstrip("\r")

        # プリフォーマット切り替え
        if line.startswith("```"):
            in_pre = not in_pre
            continue

        if in_pre:
            print(f"{C.PRE}  {line}{C.RESET}")
            continue

        # 見出し
        if line.startswith("### "):
            print(f"{C.H3}{line[4:]}{C.RESET}")
        elif line.startswith("## "):
            print(f"{C.H2}{line[3:]}{C.RESET}")
        elif line.startswith("# "):
            print(f"\n{C.H1}{'━' * 50}")
            print(f"  {line[2:]}")
            print(f"{'━' * 50}{C.RESET}\n")

        # リンク
        elif line.startswith("=> "):
            link_num += 1
            parts = line[3:].strip().split(None, 1)
            url = parts[0] if parts else ""
            label = parts[1] if len(parts) > 1 else url
            links.append({"url": url, "label": label})
            print(f"  {C.LINK_N}[{link_num}]{C.RESET} {C.LINK}{label}{C.RESET}")

        # 区切り線
        elif line.strip() == "---":
            print(f"{C.DIM}{'─' * 50}{C.RESET}")

        # リスト項目
        elif line.startswith("* "):
            print(f"  • {line[2:]}")

        # 引用
        elif line.startswith("> "):
            print(f"{C.DIM}  │ {line[2:]}{C.RESET}")

        # 通常テキスト
        else:
            if line.strip():
                print(f"  {line}")
            else:
                print()

    return links


async def interactive_session(initial_prompt: str | None = None):
    """対話的にGeminiサーバーを探索"""
    if initial_prompt:
        current_path = f"/ask/{quote(initial_prompt, safe='')}"
    else:
        current_path = "/"

    print(f"""
{C.H1}╔══════════════════════════════════════════════════╗
║  🌐 Gemini × LLM クライアント                    ║
║                                                  ║
║  番号: リンクを選択   /ask/質問: 直接質問          ║
║  q: 終了             r: 再読み込み                ║
╚══════════════════════════════════════════════════╝{C.RESET}
""")

    while True:
        try:
            print(
                f"{C.META}[接続中: gemini://localhost:{PORT}{current_path}]{C.RESET}\n"
            )
            status, meta, body = await gemini_request(current_path)

            if status == 10 or status == 11:
                # INPUT要求
                print(f"{C.INPUT}📝 {meta}{C.RESET}")
                user_input = input(f"{C.INPUT}> {C.RESET}").strip()
                if user_input.lower() == "q":
                    break
                encoded = quote(user_input, safe="")
                current_path = f"{current_path.rstrip('/')}/{encoded}"
                continue

            elif status == 20:
                # 成功
                links = render_gemtext(body)

            elif status == 30 or status == 31:
                # リダイレクト
                print(f"{C.META}[リダイレクト → {meta}]{C.RESET}")
                current_path = meta
                continue

            elif status >= 40:
                print(f"{C.ERROR}エラー {status}: {meta}{C.RESET}")
                links = []

            else:
                print(f"{C.META}ステータス {status}: {meta}{C.RESET}")
                links = []

        except ConnectionRefusedError:
            print(
                f"{C.ERROR}サーバーに接続できません。gemini_llm_server.py を起動してください。{C.RESET}"
            )
            break
        except Exception as e:
            print(f"{C.ERROR}通信エラー: {e}{C.RESET}")
            links = []

        # ユーザー入力
        print()
        try:
            cmd = input(f"{C.INPUT}[番号/パス/q] > {C.RESET}").strip()
        except (EOFError, KeyboardInterrupt):
            break

        if not cmd or cmd.lower() == "q":
            break
        elif cmd.lower() == "r":
            continue  # 再読み込み
        elif cmd.isdigit():
            n = int(cmd)
            if 1 <= n <= len(links):
                url = links[n - 1]["url"]
                if url.startswith("gemini://"):
                    # 絶対URL → パスだけ取り出す
                    after = url.split("://", 1)[1]
                    current_path = "/" + after.split("/", 1)[1] if "/" in after else "/"
                elif url.startswith("/"):
                    current_path = url
                else:
                    current_path = current_path.rstrip("/") + "/" + url
            else:
                print(f"{C.ERROR}リンク番号が範囲外です{C.RESET}")
        elif cmd.startswith("/"):
            current_path = cmd
        else:
            # テキスト入力 → 質問として扱う
            encoded = quote(cmd, safe="")
            current_path = f"/ask/{encoded}"

    print(f"\n{C.DIM}👋 またね{C.RESET}")


async def single_query(prompt: str):
    """単発の質問"""
    encoded = quote(prompt, safe="")
    path = f"/ask/{encoded}"

    print(f"{C.META}[問い合わせ中...]{C.RESET}\n")
    try:
        status, meta, body = await gemini_request(path)
        if status == 20:
            render_gemtext(body)
        else:
            print(f"{C.ERROR}ステータス {status}: {meta}{C.RESET}")
    except ConnectionRefusedError:
        print(f"{C.ERROR}サーバーに接続できません。{C.RESET}")


def main():
    parser = ArgumentParser(description="Gemini Protocol クライアント")
    parser.add_argument("query", nargs="?", help="直接質問するテキスト")
    parser.add_argument(
        "-d", "--disable-interactive", action="store_true", help="対話モードを無効化"
    )
    args = parser.parse_args()
    if args.disable_interactive:
        if args.query:
            asyncio.run(single_query(args.query))
        else:
            print(f"{C.ERROR}クエリを指定してください。{C.RESET}")
    else:
        asyncio.run(interactive_session(args.query))


if __name__ == "__main__":
    main()
