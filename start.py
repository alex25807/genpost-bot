#!/usr/bin/env python3
"""Запускает FastAPI и Telegram-бота в одном сервисе.

Railway Volume монтируется только к одному сервису, поэтому оба процесса
должны жить в одном контейнере и писать в один каталог
(``GENPOST_DATA_DIR`` / ``RAILWAY_VOLUME_MOUNT_PATH``).

Web слушает ``PORT`` и остаётся главным процессом для health-check Railway.
Если бот падает, он перезапускается с backoff; если падает web — выходим,
чтобы Railway перезапустил весь сервис.
"""

from __future__ import annotations

import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB_CMD = [sys.executable, str(ROOT / "main.py")]
BOT_CMD = [sys.executable, "-m", "app.genpost_bot"]


def _spawn(cmd: list[str]) -> subprocess.Popen:
    return subprocess.Popen(cmd, cwd=str(ROOT))


def main() -> int:
    from app.runtime_data import ensure_runtime_data

    data_dir = ensure_runtime_data()
    print(f"Runtime data directory: {data_dir}", flush=True)

    web = _spawn(WEB_CMD)
    bot = _spawn(BOT_CMD)
    stopping = False
    bot_backoff = 1.0

    def shutdown(signum: int, _frame) -> None:
        nonlocal stopping
        stopping = True
        for proc in (web, bot):
            if proc.poll() is None:
                proc.send_signal(signum)

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)

    while not stopping:
        web_code = web.poll()
        if web_code is not None:
            stopping = True
            if bot.poll() is None:
                bot.terminate()
                try:
                    bot.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    bot.kill()
                    bot.wait()
            return web_code

        bot_code = bot.poll()
        if bot_code is not None:
            print(
                f"Telegram bot exited with code {bot_code}; restarting in {bot_backoff:.0f}s.",
                flush=True,
            )
            time.sleep(bot_backoff)
            if stopping or web.poll() is not None:
                break
            bot = _spawn(BOT_CMD)
            bot_backoff = min(bot_backoff * 2, 30)
        else:
            bot_backoff = 1.0
        time.sleep(0.5)

    if web.poll() is None:
        web.terminate()
        try:
            web.wait(timeout=10)
        except subprocess.TimeoutExpired:
            web.kill()
            web.wait()
    if bot.poll() is None:
        bot.terminate()
        try:
            bot.wait(timeout=10)
        except subprocess.TimeoutExpired:
            bot.kill()
            bot.wait()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
