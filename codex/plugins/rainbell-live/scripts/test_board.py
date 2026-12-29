"""Pure tests. No user records are needed."""
import base64
import hashlib
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from board import render


def demo():
    return dict(enabled=True, updated="2027-01-16 18:30",
                stats=dict(threads=8, messages=43, once=1, skipped=2), projects=[
        dict(id="1", name="海岸图鉴", goal="完成春季版海岸路线图，保留适合初访者的三条短线。",
             progress="第一轮条目已核对，潮间带一节还缺两处坐标。",
             next="先核对两处标记，再决定是否把北岸线放进首版。",
             state="active", updated="2027-01-16", threads=4, days=6,
             choices=[
                 dict(scope="persistent", topic="路程", value="控制在两公里内", date="2027-01-11", confirmed=True),
                 dict(scope="once", topic="北岸", value="本次只走到入口", date="2027-01-12", confirmed=True),
                 dict(scope="reserved", topic="封面", value="由本人挑选", date="2027-01-13", confirmed=True),
                 dict(scope="withdraw", topic="路线", value="取消周五夜游", date="2027-01-15", confirmed=True),
                 dict(scope="persistent", topic="交通", value="优先步行", date="2027-01-15", confirmed=False)]),
        dict(id="2", name="街角放映室", state="active", updated="2027-01-14", days=3, threads=2,
             goal="排好下月的周末场。", next="核对场地可用日期。"),
        dict(id="3", name="手绘小店地图", state="paused", next="不能展示的旧建议", updated="2027-01-11"),
        dict(id="4", name="旅程明信片", state="done", next="已结束的建议", updated="2027-01-10")],
        oneoffs=[dict(name="选一张车站照片", date="2027-01-15")])


class Inspector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.refs, self.ids = [], [], []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        for name, value in attrs:
            if name == "id":
                self.ids.append(value)
            if name in ["href", "src", "action"]:
                self.refs.append(value)


class BoardTest(unittest.TestCase):
    def test_isolated(self):
        data = demo()
        inject = '"><img src=x onerror=alert(1)><script>alert(1)</script>'
        p = data["projects"][0]
        for key in ["goal", "name", "id", "updated", "next", "progress"]:
            p[key] = inject
        p["choices"][0]["value"] = inject
        data["updated"] = data["oneoffs"][0]["name"] = inject
        output = render(data)
        parser = Inspector()
        parser.feed(output)
        self.assertEqual(parser.tags.count("script"), 1)
        self.assertNotIn("img", parser.tags)
        self.assertNotIn(inject, output)
        self.assertIn("&lt;img", output)
        self.assertEqual(len(parser.ids), len(set(parser.ids)))
        self.assertTrue(all(k.startswith("#") and k[1:] in parser.ids for k in parser.refs))
        for tag in ("script", "style"):
            code = output.split("<" + tag + ">")[1].split("</" + tag + ">")[0]
            digest = base64.b64encode(hashlib.sha256(code.encode()).digest()).decode()
            self.assertIn("sha256-" + digest, output)

    def test_scope(self):
        output = render(demo())
        self.assertNotIn("不能展示的旧建议", output)
        self.assertNotIn("已结束的建议", output)
        for title in ["已确认的长期约定", "由本人决定", "仅此次", "已撤回的记录", "待核实的线索"]:
            self.assertIn(title, output)
        self.assertLess(output.index("待核实的线索"), output.index("优先步行"))
        self.assertIn('class="anon">项目 01', output)
        self.assertIn('class="anon">任务 01', output)
        self.assertIn("匿名显示", output)

    def test_empty(self):
        output = render(dict(enabled=False, projects=[]))
        self.assertIn("学习已暂停", output)
        self.assertIn("暂时没有", output)
        self.assertNotIn("<article", output)


if __name__ == "__main__":
    unittest.main()
