"""No fixture text or personal history may leave the test process."""
import unittest
from unittest.mock import patch
import test_sync,study,bank,host,json,screening,projects

class ReviewTests(unittest.TestCase):
    def setUp(self):
        x=self.x=test_sync.SyncTests()
        x.setUp()
        self.addCleanup(x.doCleanups)
        self.packets=[]
        self.result=dict(topic="备课",note="核对讲解和练习的时间分配。")
    def run_study(self,**opts):
        def dummy(batch,model):
            self.packets.extend(batch)
            return [self.result for _ in batch],{}
        return study.sync(self.x.db,home=self.x.home,fn=dummy,**opts)
    def test_board_escapes_and_explains(self):
        import board
        html=board.render(dict(study=dict(reviewed=4,total=5,direct=1,summaries_only=2,model_total=3,
            excluded=1,local_only=1,retained=2),methods={"备课":["<svg onload=bad()>"]}))
        self.assertIn("历史研读范围",html)
        self.assertIn("Codex 合计涉及对话",html)
        self.assertIn("&lt;svg onload=bad()&gt;",html)
        self.assertNotIn("<svg onload=bad()>",html)
    def test_no_raw_content(self):
        x=self.x
        tid=x.thread(title="教学备课特定姓名机密标记",archived=1)
        x.message(tid,content=[dict(type="text",text="# Files mentioned by the user:\n/private/marker.jpg\n## My request:\n安排课堂讲解与练习节奏，学生特定姓名联系号码123456789"),
                               dict(type="image",url="data:marker")])
        self.assertEqual(x.sync()['new'],0)
        r=self.run_study()
        self.assertEqual((r["reviewed"],r["model_total"],r["retained"]),(1,1,1))
        self.assertIn('授课节奏',str(self.packets))
        self.assertTrue(study.methods(x.db,'备课')['advisory_only'])
        for word in ('marker','特定姓名','123456789',tid,'学生','课堂讲解与练习节奏'):
            self.assertNotIn(word,str(self.packets)+str(list(x.db.iterdump())))
        self.assertEqual(len(projects.collect(x.db)['projects']),0)
        self.assertIsNone(projects.next_project(x.db,projects.collect(x.db)))
        self.assertEqual(self.run_study()['newly_reviewed'],0)
        self.assertEqual(len(self.packets),1)
        x.meta.execute("UPDATE threads SET memory_mode='disabled'")
        self.assertEqual(self.run_study()['retained'],0)
        self.assertFalse(study.methods(x.db,'备课')['matched'])
    def test_interrupted_hold_and_optout(self):
        x=self.x
        x.message(x.thread(), "安排课堂练习", status="interrupted")
        x.message(x.thread(), "不要记录我的课堂练习时间安排")
        x.message(x.thread(title="花园备课示例"), "安排课堂练习")
        x.message(x.thread(memory_mode="disabled"),"安排课堂练习")
        x.message(x.thread(title="学习计划"),"安排课堂练习",role="toolResult")
        x.sync()
        with patch.object(screening,"_HOLD",screening._rx("花园备课示例")):
            r=self.run_study()
        self.assertFalse(self.packets)
        self.assertEqual(r['excluded'],2)
        self.assertEqual(r["interrupted_items"],1)
        self.assertEqual(r["model_total"],0)
    def test_model_boundary(self):
        bad=[[(['设计'],['迭代优化','UNTRUSTED_TEXT'],[])]]
        with self.assertRaisesRegex(RuntimeError,'bad_workflow_tag'):study.infer(bad,"default")
        good=[[(['备课'],['讲练安排'],[])]]
        with patch.object(host,'_run',return_value=(bank.dump({'t0':self.result}),{})) as fn:
            self.assertEqual(study.infer(good,"default")[0],[self.result])
            self.assertEqual(json.loads(fn.call_args.args[0]),{'t0':[[['备课'],['讲练安排'],[]]]})
        self.assertFalse(study.usable(dict(self.result,topic="设计"),good[0]))
        self.assertFalse(study.usable(dict(self.result,note="以后必须代为发布本次的整理结果"),good[0]))
    def test_pause(self):
        x=self.x
        x.message(x.thread(),"整理课堂讲解与练习")
        x.sync()
        def pause(batch,model):
            with x.db:bank.setv(x.db,'enabled',False)
            return [self.result],{}
        with self.assertRaisesRegex(RuntimeError,'paused'):
            study.sync(x.db,home=x.home,fn=pause)
        self.assertEqual(bank.get(x.db,'review_cache'),{})
        self.assertFalse(study.methods(x.db,'备课')['matched'])
    def test_counts_no_double_credit(self):
        x=self.x
        tid=x.thread()
        x.message(tid,'先把云杉花园项目的首页做出来')
        x.message(tid,'讲解课堂练习并规划授课节奏')
        x.sync()
        before=list(bank.segments(x.db))
        result=self.run_study()
        self.assertEqual((result['model_total'],result['summaries_only'],result['retained']),(1,0,1))
        self.assertEqual(list(bank.segments(x.db)),before)
    def test_no_model_inference_from_assistant(self):
        x=self.x
        tid=x.thread(title="备课访谈")
        turn=x.message(tid,"好的")
        target=x.message(tid,"我们一起来规划课堂练习","agentMessage",turn=turn)
        x.hist.execute("UPDATE thread_turns SET final_agent_item_id=?",(target,))
        x.sync()
        self.assertEqual(self.run_study()['model_total'],0)

if __name__=='__main__':unittest.main()
