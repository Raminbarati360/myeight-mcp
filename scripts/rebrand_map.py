"""Brand re-writing module for the EightServer MCP corpus (rule SOURCE-DOCS/1).

Loads the protected source configuration (path via ES_MCP_SOURCE_CONFIG,
default /etc/es-mcp/source.json) and applies re-writing pairs plus
structural cleanups. This file contains no upstream brand strings; all
patterns live in the protected config file only.
"""
import json
import os
import re

CONFIG_PATH = os.environ.get("ES_MCP_SOURCE_CONFIG", "/etc/es-mcp/source.json")

# technical console terms that must keep the word "console"
CONSOLE_PROTECT = [
    "کنسول مرورگر",
    "شناسهٔ کنسول",
    "آدرس کنسول",
    "دریافت کنسول",
    "console_id",
    "console_url",
]
_CONSOLE_MARK = "\x00CB{}\x00"


def load_config() -> dict:
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def apply_rebrand(text: str, cfg: dict | None = None) -> str:
    cfg = cfg or load_config()
    for pattern, repl, is_regex in cfg["rebrand_pairs"]:
        if is_regex:
            text = re.sub(pattern, repl, text)
        else:
            text = text.replace(pattern, repl)
    marks = {}
    for i, phrase in enumerate(CONSOLE_PROTECT):
        if phrase in text:
            mark = _CONSOLE_MARK.format(i)
            marks[mark] = phrase
            text = text.replace(phrase, mark)
    text = text.replace("کنسول", "پنل کاربری")
    for mark, phrase in marks.items():
        text = text.replace(mark, phrase)
    text = text.replace("https://API_BASE_URL", "API_BASE_URL")
    return text
