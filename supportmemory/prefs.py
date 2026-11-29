"""用固定词句识别三种偏好。"""

import re


PREFERENCE_KEYS = ("order_filter", "brevity", "salutation")

_SALUTATION_SPEAKER = r"(?:维修师傅|师傅|客服|维修人员)"
_SALUTATION_QUESTION = re.compile(r"(?:什么|啥)(?:\s*名字)?(?:\s*来着)?(?:\s*[呢呀啊])?")
_PREVIOUS_SALUTATION_PREFIX = re.compile(
    r"(?:上次|之前|先前|以前|原来|原先|刚才|刚刚|刚|当时)(?:\s*(?:我|你|您|是|让|请|说))*\s*$"
)
_NOTIFICATION_SALUTATION = re.compile(r"一声(?:\s*[吧啊呀呗哦哈嘛])?")
_NAMING_SALUTATION_PREFIX = re.compile(
    r"\s*(?:[你您]\s*)?(?:以后|今后|往后|从今(?:天)?起)\s*(?:[就都]\s*)?(?:请\s*)?(?:[你您]\s*)?"
)
_FILTER_STATUS = r"(?:未发货|已发货)"
_ALL_ORDERS = r"看\s*全部订单"
_FILTER_CHOICE = rf"{_FILTER_STATUS}的?(?:订单)?"
_CLAUSE_END = re.compile(r"[，,。！？!?；;\r\n]|\.(?=\s)")
_CLAUSE_TEXT = rf"(?:(?!{_CLAUSE_END.pattern}).)"
_FILTER_QUESTION = rf"(?:能|可以){_CLAUSE_TEXT}*?(?:只看\s*{_FILTER_CHOICE}|{_ALL_ORDERS})\s*吗"
_FILTER_ALTERNATIVES = (
    rf"(?:只看\s*{_FILTER_CHOICE}|{_ALL_ORDERS})"
    rf"(?:\s*(?:[，,]\s*)?还是\s*(?:(?:只看\s*)?{_FILTER_CHOICE}|{_ALL_ORDERS}))+"
)
_RULE = re.compile(
    r"(?P<negated>(?:不要|不用|不必|不想|别|不)\s*)?(?:"
    r"(?:(?P<one_turn>这次\s*(?:(?:请|想)\s*)?)?"
    rf"(?:(?P<filter_question>{_FILTER_QUESTION})|(?P<filter_alternatives>{_FILTER_ALTERNATIVES})"
    rf"|只看\s*(?P<filter>{_FILTER_STATUS})|(?P<all>{_ALL_ORDERS})))"
    r"|(?P<short>(?:回答\s*)?简短点)"
    r"|(?P<long>(?:回答\s*)?详细一点)"
    rf"|(?P<reported_salutation>{_SALUTATION_SPEAKER}\s*(?:(?:刚才|刚刚|之前|先前|刚)\s*)?叫我)"
    rf"|(?P<salutation>(?:请\s*{_SALUTATION_SPEAKER}\s*)?叫我))"
)
_CONDITIONAL_CLAUSE = re.compile(
    rf"如果(?:{_CLAUSE_TEXT}*[，,]\s*(?:我\s*)?就|{_CLAUSE_TEXT}*?就)(?P<consequent>{_CLAUSE_TEXT}*)"
)
_PARENTHETICAL_PREFERENCE = re.compile(r"(?<=\S)[ \t]*[（(]\s*以后[^（）()]*[）)]")
_DETAIL_COMPARISON = re.compile(r"\S\s*(?<!性价)比(?![如较例]|方说)\s*\S.*详细一点$")
_POLITE_REQUEST_PREFIX = re.compile(r"^\s*请\s*(?:[你您]\s*)?")
_QUOTED_TEXT = r"""(?:‘[^’]*’|“[^”]*”|「[^」]*」|『[^』]*』|"[^"]*"|'[^']*')"""
# Consume complete quote pairs even when they are outside a meaning question.
_QUOTED_EXAMPLES = re.compile(
    rf"{_QUOTED_TEXT}(?:[ \t，,、]*(?:(?:和|或|以及|与|及)[ \t，,、]*)?{_QUOTED_TEXT})*"
    r"(?P<meaning>[\s，,、：:；;]*(?=(?:这句话\s*)?(?:是?(?:什么|啥)意思|怎么理解)))?"
)


def _conditional_filter_spans(message):
    for clause in _CONDITIONAL_CLAUSE.finditer(message):
        start = clause.start()
        offset = clause.start("consequent")
        # 已有条件结果时，括号里的长期偏好可以独立生效。
        for preference in _PARENTHETICAL_PREFERENCE.finditer(clause["consequent"]):
            yield start, offset + preference.start()
            start = offset + preference.end()
        yield start, clause.end()


def extract_preferences(message):
    message = _QUOTED_EXAMPLES.sub(
        lambda match: "，" if match["meaning"] is not None else match[0], message
    )
    conditional_clauses = list(_conditional_filter_spans(message))
    matches = list(_RULE.finditer(message))
    updates = {}
    for index, match in enumerate(matches):
        if match["negated"] or match["reported_salutation"] or match["filter_alternatives"] or match["filter_question"]:
            continue
        if match.lastgroup in ("filter", "all"):
            if any(start <= match.start() < end for start, end in conditional_clauses):
                continue
            key = "one_turn_order_filter" if match["one_turn"] else "order_filter"
            updates[key] = {"未发货": "unshipped", "已发货": "shipped"}.get(match["filter"])
        elif match.lastgroup == "short":
            updates["brevity"] = "short"
        elif match.lastgroup == "long":
            clause = _CLAUSE_END.split(message[:match.end()])[-1]
            if not _DETAIL_COMPARISON.search(_POLITE_REQUEST_PREFIX.sub("", clause)):
                updates["brevity"] = "long"
        else:
            end = matches[index + 1].start() if index + 1 < len(matches) else len(message)
            tail = message[match.end():end]
            terminator = _CLAUSE_END.search(tail)
            salutation = (tail[:terminator.start()] if terminator else tail).strip()
            prefix = _CLAUSE_END.split(message[:match.start()])[-1]
            if _SALUTATION_QUESTION.fullmatch(salutation):
                if (terminator and terminator.group() in ("？", "?")) or (
                    _PREVIOUS_SALUTATION_PREFIX.search(prefix)
                ):
                    continue
            if _NOTIFICATION_SALUTATION.fullmatch(salutation) and not _NAMING_SALUTATION_PREFIX.fullmatch(prefix):
                continue
            if salutation:
                updates["salutation"] = salutation
    return updates
