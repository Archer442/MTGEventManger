"""User preferences (language, event being shown), saved in config.json."""
import json
import os

from paths import APP_FILES_DIR, write_file

CONFIG_FILE = os.path.join(APP_FILES_DIR, "config.json")


def load(config_file=None):
    """Saved preferences; empty if the file is missing or damaged."""
    try:
        with open(config_file or CONFIG_FILE, "r", encoding="utf-8") as f:
            values = json.load(f)
        return values if isinstance(values, dict) else {}
    except (OSError, ValueError):
        return {}


def save(**values):
    """Change these preferences and keep the others. If it fails, the app goes on without saving them."""
    try:
        os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
        write_file(CONFIG_FILE, json.dumps({**load(), **values}))
    except OSError:
        pass
