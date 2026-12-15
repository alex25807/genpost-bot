"""Точка входа для локального запуска бота.

Каноническая реализация живёт в ``app/genpost_bot.py``.
Этот файл оставлен, чтобы ``python genpost_bot.py`` продолжал работать.
На Railway web и бот стартуют вместе через ``python start.py``.
"""

from app.genpost_bot import GenPostDialogBot

if __name__ == "__main__":
    GenPostDialogBot().run()
