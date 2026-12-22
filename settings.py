"""User preferences (language, event being shown), saved in config.json."""
import json
import os

from paths import APP_FILES_DIR, write_file

CONFIG_FILE = os.path.join(APP_FILES_DIR, "config.json")


def _read(config_file):
    """Preferences in the file; empty if it is missing or damaged. OSError if it cannot be read now."""
    try:
        with open(config_file, "r", encoding="utf-8") as f:
            values = json.load(f)
        return values if isinstance(values, dict) else {}
    except (FileNotFoundError, ValueError):
        return {}


def load(config_file=None):
    """Saved preferences; empty if there are none or the file cannot be read."""
    try:
        return _read(config_file or CONFIG_FILE)
    except OSError:
        return {}


def save(**values):
    """Change these preferences and keep the others. If it fails, the app goes on without saving them."""
    try:
        os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
        # Not load(): if the file is in use, writing only the new values would delete the others
        write_file(CONFIG_FILE, json.dumps({**_read(CONFIG_FILE), **values}))
    except OSError:
        pass
