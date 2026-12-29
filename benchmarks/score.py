"""离线复算 cases.json 中的固定结果。仅使用 Python 3.9+ 标准库。"""
import json
from collections import Counter
from pathlib import Path

METHODS = ("rule", "qwen", "codex")
GROUPS = {"positive": 40, "ignore": 40, "replace": 10, "withdraw": 10, "once": 10, "dual": 10}
TOPICS = {
    "L": (("学生", "教师"), ("保留提示", "删掉提示", "只给题目")),
    "N": (("订户", "新读者"), ("先讲作品", "先讲变化", "先讲地点")),
    "S": (("手机", "桌面"), ("先展示静态封面", "先展示目录", "先播放动画")),
}
# 每个对象只属于一个主题，因此完整标签唯一确定主题、对象和选择。
LABELS = {f"{obj}|{choice}": (topic, obj)
          for topic, (objects, choices) in TOPICS.items()
          for obj in objects for choice in choices}


def parse(items, length):
    """返回标签到证据编号的映射。空映射是有效空答，None 表示整段无效。"""
    if not isinstance(items, list) or len(items) > 2:
        return None
    slots, result = set(), {}
    for item in items:
        if not isinstance(item, list) or len(item) != 2:
            return None
        label, turn = item
        if not isinstance(label, str) or label not in LABELS or LABELS[label] in slots:
            return None
        if type(turn) is not int or not (1 <= turn <= length and turn % 2 == 1):
            return None
        slots.add(LABELS[label])
        result[label] = turn
    return result


def load_cases():
    cases = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))
    expected = {f"{topic}{n:02d}" for topic in TOPICS for n in range(1, 41)}
    if ({r["id"] for r in cases} != expected or
            Counter(r["group"] for r in cases) != GROUPS):
        raise ValueError("题号或分组不符合预案")
    for case in cases:
        n = len(case["turns"])
        change = case["group"] not in ("positive", "ignore")
        if change != ("prefix" in case):
            raise ValueError(case["id"])
        for row in ([case, case["prefix"]] if change else [case]):
            length = n if row is case else row["through"]
            if type(length) is not int or not (1 <= length <= n and length % 2 == 1):
                raise ValueError(case["id"])
            for key in ("gold", *METHODS):
                row[key] = parse(row[key], length)
            if row["gold"] is None or any(LABELS[k][0] != case["id"][0] for k in row["gold"]):
                raise ValueError(case["id"])
            if row is not case and (length >= n or list(row["gold"].values()) != [length]):
                raise ValueError(case["id"])
        if case["group"] == "ignore" and case["gold"]:
            raise ValueError(case["id"])
    return cases


def correct(row, method, strict=False):
    pred, gold = row[method], row["gold"]
    return pred is not None and (pred == gold if strict else pred.keys() == gold.keys())


def score(cases, method):
    changes = [r for r in cases if "prefix" in r]
    prefixes = [r["prefix"] for r in changes]
    ignored = [r for r in cases if r["group"] == "ignore"]
    positives = [r for r in cases if r["group"] == "positive"]

    def count(rows, strict=False):
        return sum(correct(r, method, strict) for r in rows)

    def both(strict=False):
        return sum(correct(r, method, strict) and correct(r["prefix"], method, strict)
                   for r in changes)

    hits = sum(len(r["gold"].keys() & (r[method] or {}).keys()) for r in cases)
    proposed = sum(len(r[method] or {}) for r in cases)
    expected = sum(len(r["gold"]) for r in cases)
    false_alarms = sum(bool(r[method]) for r in ignored)
    gate1 = count(positives) >= 32
    gate2 = false_alarms <= 1 and all(r[method] is not None for r in ignored)
    return {
        "主试正确": count(cases), "主试严格正确": count(cases, True),
        "明确选择正确": count(positives), "忽略组误提": false_alarms,
        "变化后正确": count(changes), "前缀正确": count(prefixes),
        "前缀严格正确": count(prefixes, True),
        "前后都正确": both(), "前后都严格正确": both(True),
        "正确条数/提出条数": f"{hits}/{proposed}", "正确条数/应提条数": f"{hits}/{expected}",
        "明确选择达标": gate1, "忽略组达标": gate2, "两项均达标": gate1 and gate2,
        "主试无效": [r["id"] for r in cases if r[method] is None],
        "仅证据编号有误": [r["id"] for r in cases
                     if correct(r, method) and not correct(r, method, True)],
    }


if __name__ == "__main__":
    rows = load_cases()
    print(json.dumps({key: score(rows, key) for key in METHODS}, ensure_ascii=False, indent=2))
