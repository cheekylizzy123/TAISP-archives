"""One Telegram sync: new channel posts become drafts for an admin to approve. Run hourly (at least daily).

    .venv/bin/python scripts/telegram_sync.py

Prints "N new drafts, M updated". Exits with 1 if Telegram couldn't be read, so a scheduler shows the run as failed.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import telegram_feed  # noqa: E402

result = telegram_feed.sync()
print(f"{result['new']} new drafts, {result['updated']} updated" + (" (mock mode: sample posts)" if telegram_feed.use_mock() else ""))
sys.exit(1 if result["error"] else 0)
