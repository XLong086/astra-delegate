import unittest,sqlite3,json,os
from datetime import datetime,timedelta
import bank as b,projects,signals

class Projects(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        b.setup(self.c)
        self.seq=0
        self.clock=datetime.now(b.TZ)-timedelta(minutes=30)
    def add(self,t,p,name="北风图鉴",state="active",kind="project",**kwargs):
        self.seq+=1
        now=self.clock+timedelta(seconds=self.seq)
        days=[(now-timedelta(days=1)).date().isoformat(),now.date().isoformat()]
        f=dict(pid=p,name=name,kind=kind,aliases=[],dates=days,last=int(now.timestamp()*1000),
          state=state,goal="验证卡片",next="核对样稿",evidence=[f'{self.seq:012x}'],choices=[])
        f.update(kwargs)
        self.c.execute("INSERT INTO segments VALUES (?,?,?,?,?,?)",(t,self.seq,self.seq+1,"x","[]",b.dump([f])))
        return f
    def data(self):return projects.collect(self.c)
    def test_grounding(self):
        value="默认使用横版图卡。"
        self.assertTrue(b.grounded("北风图鉴以后默认采用横版图卡。",value))
        for v in ("以后不使用横版图卡","以后默认采用竖版图卡","以后默认使用横版图卡吗","如果是封面，以后默认使用横版图卡","这次使用横版图卡"):
            self.assertFalse(b.grounded(v,value))
        self.assertFalse(b.grounded("以后默认发布横版图卡","发布横版图卡"))
    def test_no_duplicate_progress(self):
        self.add("a","1",aliases=['wind-guide'])
        self.add("b","1")
        data=self.data()
        self.assertEqual(len(data["projects"]),1)
        p=projects.choose(data,"wind-guide")
        self.assertEqual(p['threads'],2)
        projects.progress(self.c,p,"已核对首轮样稿。")
        self.assertIsNone(projects.next_project(self.c,self.data()))
        with self.assertRaises(RuntimeError):projects.progress(self.c,self.data()['projects'][0],"重复")
        self.add("b","1",next="检查新一期")
        self.assertEqual(projects.next_project(self.c,self.data())["next"],"检查新一期")
    def test_no_reminder_without_change(self):
        f=self.add('a','1')
        b.setv(self.c,'fresh_refs',[])
        self.assertIsNone(projects.next_project(self.c,self.data()))
        self.assertTrue(projects.choose(self.data(),"北风图鉴"))
        b.setv(self.c,'fresh_refs',f['evidence'])
        self.assertIsNotNone(projects.next_project(self.c,self.data()))
    def test_readonly_vault_without_lock(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'vault'
            with b.vault(root=root,create=True) as c:pass
            with b.vault(root=root,readonly=True) as c:
                with self.assertRaises(sqlite3.OperationalError):b.setv(c,'enabled',False)
                self.assertTrue(b.get(c,'enabled'))
            self.assertFalse((root/'operation.lock').exists())
    def test_pause_sticky(self):
        self.add("a","1",state="paused")
        self.add("b","1")
        self.assertIsNone(projects.choose(self.data(),"北风图鉴"))
        self.assertIsNone(projects.next_project(self.c,self.data()))
        self.add("b","1",restart=True)
        self.assertTrue(projects.choose(self.data(),"北风图鉴"))
        b.setv(self.c,'archived',['b'])
        self.assertIsNone(projects.choose(self.data(),"北风图鉴"))
    def test_closed_ambiguous_pause(self):
        self.add("a","1",state="done")
        self.add("b","2")
        self.assertIsNone(projects.choose(self.data(),"北风图鉴"))
        self.assertIsNone(projects.choose(self.data(),"图鉴"))
        b.setv(self.c,'enabled',False)
        self.assertIsNone(projects.choose(self.data(),"2"))
        self.assertIsNone(projects.next_project(self.c,self.data()))
    def test_partial_old_oneoff(self):
        self.add("a","1",kind="once")
        self.add("b","2",dates=['2026-12-12'])
        self.add("c","3",last=1)
        self.assertIsNone(projects.next_project(self.c,self.data()))
        self.assertEqual(len(self.data()['oneoffs']),2)
        self.add("d","4")
        b.setv(self.c,"pending",1)
        self.assertIsNone(projects.next_project(self.c,self.data()))
    def test_withdraw_override(self):
        def c(kind,n):
            return dict(at=n,scope=kind,date='2026-12-20',confirmed=True,topic='配色',value='用绿色')
        self.add("a","1",choices=[c("persistent",1),c("once",2)])
        out=lambda:projects.summary(projects.choose(self.data(),"北风图鉴"))
        self.assertEqual(len(out()['defaults']),1)
        self.add("b","1",choices=[c("withdraw",3)])
        self.assertFalse(out()['defaults'])
        self.assertNotIn("用绿色",b.dump(out()))
    def test_scoped_forget(self):
        self.add("a","1")
        self.add("b","1")
        self.add("b","2","雾凇绘本")
        p=projects.choose(self.data(),"北风图鉴")
        projects.progress(self.c,p,"已核对首轮样稿。")
        projects.forget(self.c,p)
        self.assertIsNone(projects.choose(self.data(),"北风图鉴"))
        self.assertTrue(projects.choose(self.data(),"雾凇绘本"))
        self.assertEqual(self.c.execute("select * from blocked").fetchall(),[("a",)])
        self.assertFalse(self.c.execute("select * from actions").fetchall())
        self.assertNotIn("北风图鉴",str(list(self.c.iterdump())))
    def test_reply_corroboration(self):
        self.add('a','1',aliases=['wind-guide'])
        self.add('b','2','早期工程')
        def row(n):return dict(messages=[{'text':'汇总','fp':'xyz'}],signals=[{'wind-guide'}]*n)
        signals.update(self.c,{'a':row(3),'b':row(1)})
        self.assertEqual(len(self.data()['projects']),2)
        signals.update(self.c,{'a':row(3),'b':row(2)})
        self.assertEqual(len(self.data()['projects']),1)
        self.assertEqual(b.get(self.c,'replies'),5)
    def test_keep_private(self):
        self.add("a","1",aliases=["wind-guide"])
        self.add("b","2","其他项目")
        result=projects.summary(projects.choose(self.data(),"wind-guide"))
        self.assertNotIn("其他项目",b.dump(result))
        self.assertNotIn("_sources",result)
        self.assertTrue(result['advisory_only'])

    def test_panel_fields_retention_and_minimization(self):
        self.add("a","1",aliases=["wind-guide"])
        self.add("b","1")
        self.add("c","2","云杉图册",state="paused")
        self.add("d","3","只做一次",kind="once")
        data=self.data()
        data["projects"][0]["next"]="不应展示"
        view=projects.panel(data)
        self.assertEqual(set(view),{'enabled','updated','projects','oneoffs'})
        self.assertEqual(set(view["projects"][0]),{'name','state','updated','next','threads'})
        self.assertEqual(view["projects"][0]["next"],'')
        self.assertEqual(view["projects"][1]["threads"],2)
        self.assertEqual(view["projects"][1]["next"],"核对样稿")
        self.assertEqual(set(view["oneoffs"][0]),{'name','date'})
        self.assertNotIn("wind-guide",b.dump(view))
        self.assertNotIn("验证卡片",b.dump(view))
        data["projects"]*=75
        data["oneoffs"]*=150
        view=projects.panel(data)
        self.assertEqual([len(view[k]) for k in ('projects','oneoffs')],[100,100])
        data["enabled"]=False
        self.assertEqual(projects.panel(data),{'enabled':False})

    @unittest.skipUnless(os.name=='nt','Windows project panel')
    def test_windows_panel_refresh(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from pathlib import Path
        import tempfile
        from unittest.mock import patch
        self.add('a','1')
        self.c.commit()
        with tempfile.TemporaryDirectory() as d, patch.object(b,'ROOT',Path(d)/'测试'),redirect_stdout(StringIO()):
            b.private_directory(b.ROOT)
            panel=b.ROOT/'panel.json'
            page=b.ROOT/'项目看板.html'
            view=lambda:json.loads(panel.read_text(encoding='utf-8'))
            projects.publish(self.c)
            self.assertEqual(view()['projects'][0]['next'],'核对样稿')
            for path in (panel,page):b.private(path)
            with patch('sys.stdin',StringIO('已核对首轮样稿。')):
                projects.run(self.c,'advance','1')
            self.assertEqual(view()['projects'][0]['next'],'')
            with self.c:b.setv(self.c,'enabled',False)
            projects.publish(self.c)
            self.assertEqual(view(),{'enabled':False})
            self.assertNotIn('北风图鉴',page.read_text(encoding='utf-8'))
            with self.c:b.setv(self.c,'enabled',True)
            projects.publish(self.c)
            self.assertEqual(view()['projects'][0]['name'],'北风图鉴')
            with patch.object(b,'atomic',side_effect=OSError):
                with self.assertRaises(OSError):projects.publish(self.c)
            self.assertFalse(panel.exists() or page.exists())
            projects.publish(self.c)
            projects.run(self.c,'forget','1')
            self.assertEqual(view()['projects'],[])
            self.assertNotIn('北风图鉴',page.read_text(encoding='utf-8'))

if __name__=='__main__':unittest.main()
