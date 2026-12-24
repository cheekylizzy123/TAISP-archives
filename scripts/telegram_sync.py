"""One Telegram sync: new event posts go into the opportunity feed, likely ads are held as drafts for an admin. Run hourly (at least daily).

    .venv/bin/python scripts/telegram_sync.py

Prints "N published, K held as drafts, M updated". Exits with 1 if Telegram couldn't be read, so a scheduler shows the run as failed.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import telegram_feed  # noqa: E402

result = telegram_feed.sync()
print(telegram_feed.summary(result) + (" (mock mode: sample posts)" if telegram_feed.use_mock() else ""))
sys.exit(1 if result["error"] else 0)
