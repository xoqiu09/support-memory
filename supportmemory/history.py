"""给会话保留带预算的最近对话和滚动摘要。"""

import json

from .redact import redact, redact_numbers


MAX_TURNS = 6
MAX_CHARACTERS = 400 * 2
SUMMARY_ADDRESS_CHECKED = "address_checked"


def encode_window(window):
    return json.dumps(window, ensure_ascii=False, separators=(",", ":"))


def _over_budget(window):
    return len(encode_window(window)) > MAX_CHARACTERS


def append_turn(window, message, answer, updates):
    turns = window["turns"]
    preferences = {key: redact(value) if value is not None else None for key, value in updates.items()}
    turns.append({"user": redact(message), "reply": redact(answer), "preferences": preferences})
    trim_window(window)


def trim_window(window, *, keep_preview_markers=True):
    turns = window["turns"]
    summary = window["summary"]

    while turns and (len(turns) > MAX_TURNS or _over_budget(window)):
        if len(turns) == 1 and not _over_budget({"turns": turns, "summary": []}):
            break
        oldest = turns.pop(0)
        preview = redact_numbers(oldest["user"][:20])
        entry = {"user": preview, "preferences": oldest["preferences"]}
        # 地址已按完整句判断。只在截断会改变判断时记下这个结果。
        if keep_preview_markers and redact(preview) != preview:
            entry[SUMMARY_ADDRESS_CHECKED] = True
        summary.append(entry)
        # 若只保留最新摘要仍放不下，先继续折叠，避免过早丢掉旧摘要。
        if len(turns) <= MAX_TURNS and not _over_budget({"turns": turns, "summary": summary[-1:]}):
            break

    minimum_summaries = 0 if turns else 1
    while len(summary) > minimum_summaries and _over_budget(window):
        summary.pop(0)

    if _over_budget(window):
        # 固定字段和 20 字预览都能装下，只有自填称呼可能单独用完整个预算。
        preferences = summary[-1]["preferences"]
        salutation = preferences["salutation"]
        low, high = 0, len(salutation) - 1
        while low < high:
            middle = (low + high + 1) // 2
            preferences["salutation"] = redact(salutation[:middle]) + "…"
            if _over_budget(window):
                high = middle - 1
            else:
                low = middle
        preferences["salutation"] = redact(salutation[:low]) + "…"
