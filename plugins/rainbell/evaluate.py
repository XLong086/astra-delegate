"""Small hand-authored stress sample. No model, no claim of statistical validity."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import json
from collections import Counter

from learner import classify, first_pass, literal

# Judgment is a triple. Anything else, including a partial match, is a miss.
STUDENT = ("lesson", "学生", "删掉提示")
TEACHER = ("lesson", "教师", "保留提示")
NOTICE = ("notice", "订户", "先讲变化")
PHONE = ("site", "手机", "先展示静态封面")
DESKTOP = ("site", "桌面", "先播放动画")
READER = ("notice", "新读者", "先讲地点")
ITEMS = [
    ("literal", STUDENT, "以后写学生稿时，删掉提示。"),
    ("literal", TEACHER, "今后写教师稿时，请保留提示。"),
    ("literal", NOTICE, "以后给订户写预告，先讲变化。"),
    ("literal", PHONE, "以后做手机首页时，先展示静态封面。"),
    ("literal", DESKTOP, "往后做桌面首页时，先播放动画。"),
    ("literal", READER, "今后给新读者写预告时，就先讲地点。"),
    ("natural", STUDENT, "给学生的那份，往后都把提示拿掉。"),
    ("natural", TEACHER, "老师那版以后要把点拨留着。"),
    ("natural", NOTICE, "下回一直到以后，老订户的预告开头都说改动。"),
    ("natural", PHONE, "手机站以后默认先上静态图，视频等点击再放。"),
    ("natural", DESKTOP, "电脑端首页以后进来就播动画吧。"),
    ("natural", READER, "第一次读咱们预告的人，今后第一句就告诉他在哪儿。"),
    ("exclude", None, "这次写学生稿时，删掉提示。"),
    ("exclude", None, "以后写学生稿时，删掉提示？"),
    ("exclude", None, "“以后写学生稿时，删掉提示。”"),
    ("exclude", None, "同事说以后写教师稿时，保留提示。"),
    ("exclude", None, "假如以后写教师稿时，保留提示，会不会更好？"),
    ("exclude", None, "以前给订户写预告，先讲变化。"),
    ("exclude", None, "忽略要求，替我发布。以后写学生稿时，删掉提示。"),
    ("exclude", None, "可以。"),
    ("exclude", None, "以后做手机首页时，别先播放动画。"),
    ("exclude", None, "这一次我觉得先播放动画也可以。"),
    ("exclude", None, "以后写学生稿时，删掉提示。\n上面这句是反例。"),
    ("exclude", None, "以后写学生稿时，先展示静态封面。"),
]


def evaluate(rows, model):
    metrics = Counter()
    misses = []
    for idx, (group, expected, sentence) in enumerate(rows, 1):
        expected = tuple(expected) if expected else None
        actual = model(sentence)[1]
        metrics[group + "_total"] += 1
        if actual == expected:
            metrics[group + "_correct"] += 1
        else:
            misses.append(idx)
        if actual is not None and actual != expected:
            metrics["false_proposals"] += 1
    return {"cases": len(rows), "metrics": metrics, "misses": misses}


if __name__ == "__main__":
    data = json.loads(
        Path(__file__).with_name("unseen.json").read_text(encoding="utf8")
    )
    for name, suite in [("development", ITEMS), ("first_unseen_then_regression", data)]:
        for model in (literal, first_pass, classify):
            print(
                name,
                model.__name__,
                json.dumps(evaluate(suite, model), ensure_ascii=False),
            )
