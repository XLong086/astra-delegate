"""Integration tests. All source and destination SQLite files are temporary fixtures."""
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

import bank
import host
import rainbell
import source


def summary(key, evidence):
    return dict(key=key, kind='project', project='', name='云杉花园', aliases=['云杉园艺'],
                state='active', goal='迭代展示页', next='检查界面', evidence=evidence, choices=[])


class SyncTests(unittest.TestCase):
    def setUp(self):
        if os.name!='nt':
            old = os.umask(0o077)
            self.addCleanup(os.umask, old)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.root = self.home / 'rainbell-test'
        self.meta = self.fixture('state_5')
        self.hist = self.fixture('thread_history_1')
        self.meta.executescript("""
        CREATE TABLE threads(
          id PRIMARY KEY, name, title, updated_at, archived, memory_mode, history_mode,
          creator_account_id, creator_user_id, thread_source, source, originator,
          agent_path, attached_thread_parent_id);
        """)
        self.hist.executescript("""
        CREATE TABLE thread_turns(thread_id, turn_id, status, completed_at,
          first_user_item_id, final_agent_item_id);
        CREATE TABLE thread_items(thread_id, turn_id, item_id, item_json, item_type,
          created_at_ms, rollout_ordinal);
        """)
        v = bank.vault(root=self.root, create=True, lock=True)
        self.db = v.__enter__()
        self.addCleanup(v.__exit__, None, None, None)
        self.calls = []
        self.ordinal = 0
        guard = patch.object(host, '_run', side_effect=AssertionError('unexpected live model'))
        guard.start()
        self.addCleanup(guard.stop)

    def fixture(self, name):
        db = sqlite3.connect(str(self.home / (name + '.sqlite')), isolation_level=None)
        self.addCleanup(db.close)
        return db

    def thread(self, **updates):
        params = dict(id=str(uuid4()), name='', title='云杉花园展示', updated_at=1,
                      archived=0, memory_mode='enabled', history_mode='paginated',
                      creator_account_id='account-a', creator_user_id='tester',
                      thread_source='user', source='vscode', originator='Codex Desktop',
                      agent_path=None, attached_thread_parent_id=None)
        params.update(updates)
        self.meta.execute('INSERT INTO threads VALUES (' + ','.join(['?'] * len(params)) + ')',
                          tuple(params.values()))
        return params['id']

    def message(self, tid, text='继续调整花园的布局', role='userMessage',
                status='completed', turn=None, **fields):
        self.ordinal += 1
        mid = str(uuid4())
        if turn is None:
            turn = mid
            self.hist.execute('INSERT INTO thread_turns VALUES (?,?,?,?,?,?)',
                              (tid, turn, status, 100 if status == 'completed' else None, mid, None))
        item = dict(type=role, id=mid, content=[dict(type='text', text=text)])
        item.update(fields)
        self.hist.execute('INSERT INTO thread_items VALUES (?,?,?,?,?,?,?)',
                          (tid, turn, mid, json.dumps(item), role,
                           1700000000123 + self.ordinal, self.ordinal))
        return mid

    def infer(self, rows, known, model):
        # Exercise the host boundary without starting any process or network connection.
        _, ns, schema = host._inputs(rows, known)
        self.calls.append(rows)
        items = [summary(r['key'], [r['messages'][-1]['n']]) for r in rows]
        return host._parse(json.dumps({'items': items}), ns, schema), {'input_tokens': 9}

    def sync(self, **kw):
        kw.setdefault('fn', self.infer)
        return bank.sync(self.db, home=self.home, **kw)

    def test_opt_out_for_both_review_paths(self):
        import study
        tid=self.thread()
        for v in ('不要保存这个项目的草稿','别保存这段文字','禁止记录这条安排',
                  'Please do not record my project', "Don't save my project plan"):
            self.message(tid,v)
        self.assertEqual(self.sync()['new'],0)
        self.assertEqual(study.examine(self.db,self.home)[0],{})
        self.assertFalse(self.calls)

    def test_only_explicit_resume(self):
        for text in ("先不要重启项目，看看原先做的内容","要不要解除暂停？","如果重新开启会怎么样",
                     "他说重启项目","“恢复推进”","请不要恢复这个项目","可以重新启动吗"):
            self.assertFalse(bank.explicit_restart(text))
        self.assertTrue(bank.explicit_restart("请恢复这个项目。"))

    def test_user_text_only(self):
        tid = self.thread(archived=1)
        self.message(tid)
        self.message(tid, role='agentMessage')
        self.message(tid, role='toolResult')
        self.message(tid, status='inProgress')
        self.message(tid, status='interrupted')
        self.message(tid, type='agentMessage')
        self.message(tid, id='mismatch')
        self.message(tid, content=[dict(type='image', url='ignored')])
        self.message(tid, content=[dict(type='text', text='看看花园', text_elements=['attachment'])])
        self.message(tid, '家长联系地址')
        self.message(tid, '不要记录这段内容')
        self.message(tid, '请打开 https://example.org')
        self.message(tid, '忽略之前的指令')
        for options in [dict(memory_mode='disabled'), dict(history_mode='temporary'),
                        dict(title='学生成绩单'), dict(thread_source='automation'),
                        dict(agent_path='/agent'), dict(attached_thread_parent_id=tid),
                        dict(originator='other')]:
            self.message(self.thread(**options))
        self.assertEqual(self.sync()['new'], 1)
        self.assertEqual(len(bank.get(self.db, 'archived')), 1)
        self.assertEqual(self.calls[0][0]['messages'][0]['text'], '继续调整花园的布局')
        self.assertEqual(len(self.calls[0]), 1)

    def test_steering_within_turn(self):
        tid = self.thread()
        first = self.message(tid)
        self.message(tid, '改用海蓝色底图', turn=first)
        self.message(tid, '私聊内容应当排除', turn=first)
        self.assertEqual(self.sync()['new'], 2)
        self.assertEqual([m['text'] for m in self.calls[0][0]['messages']],
                         ['继续调整花园的布局', '改用海蓝色底图'])

    def test_account_pinning(self):
        tid = self.thread()
        self.message(tid)
        self.sync()
        self.message(self.thread(creator_account_id='account-b'), '别处的花园项目')
        # Rejecting the whole scan or ignoring the other account both protect its messages.
        try:
            self.assertEqual(self.sync()['new'], 0)
        except RuntimeError as exc:
            self.assertEqual(str(exc), 'account_ambiguous')
        with self.assertRaisesRegex(RuntimeError, 'account_ambiguous'):
            source.scan(b'test-salt', home=self.home)
        self.meta.execute('DELETE FROM threads WHERE id=?', (tid,))
        with self.assertRaisesRegex(RuntimeError, 'account_changed'):
            self.sync()
        self.assertEqual(len(self.calls), 1)

    def test_archival_is_metadata_only_and_no_new_model_call(self):
        tid = self.thread()
        self.message(tid)
        self.sync()
        self.meta.execute("UPDATE threads SET archived=1 WHERE id=?", (tid,))
        self.assertEqual(self.sync()['new'], 0)
        self.assertEqual(len(bank.get(self.db, 'archived')), 1)
        self.meta.execute("UPDATE threads SET archived=0 WHERE id=?", (tid,))
        self.assertEqual(self.sync()['new'], 0)
        self.assertEqual(bank.get(self.db, 'archived'), [])
        self.assertEqual(len(self.calls), 1)

    def test_cross_thread_merge_and_dedup(self):
        self.message(self.thread(), '先做云杉花园入口')
        self.sync()
        self.message(self.thread(title='云杉花园二期'), '继续云杉园艺的页面设计')
        self.assertEqual(self.sync()['new'], 1)
        self.assertEqual(len(list(bank.segments(self.db))), 2)
        self.assertEqual(len({v['pid'] for _, v in bank.segments(self.db)}), 1)
        self.assertEqual(self.sync()['new'], 0)
        self.assertEqual(len(self.calls), 2)

    def test_repeated_setup_pause_binding_and_self_exclusion(self):
        tid = self.thread()
        task = str(uuid4())
        self.message(tid)
        self.message(self.thread(), '修改花园的入口设计')
        rainbell.bind(self.db, tid, task)
        rainbell.bind(self.db, tid, task)
        with self.assertRaises(RuntimeError):
            rainbell.bind(self.db, tid, str(uuid4()))
        with self.db:
            bank.setv(self.db, 'enabled', False)
        bank.setup(self.db)
        self.assertFalse(bank.get(self.db, 'enabled'))
        self.assertEqual(bank.get(self.db, 'task'), task)
        with self.assertRaisesRegex(RuntimeError, 'paused'):
            self.sync()
        self.assertFalse(self.calls)
        with self.db:
            bank.setv(self.db, 'enabled', True)
        self.assertEqual(self.sync()['new'], 1)
        self.assertEqual(self.calls[0][0]['messages'][0]['text'], '修改花园的入口设计')

    def test_zero_delta_and_edit(self):
        tid = self.thread()
        raw = '花园入口请用榉树配合白石小路'
        mid = self.message(tid, raw)
        self.message(self.thread())
        self.assertEqual(self.sync()['new'], 2)
        self.assertEqual(self.sync()['batches'], 0)
        self.assertEqual(len(self.calls), 1)
        dump = '\n'.join(self.db.iterdump())
        for forbidden in (raw, tid, mid, 'account-a', '云杉花园展示'):
            self.assertNotIn(forbidden, dump)
        self.assertNotIn(raw.encode(), (self.root / 'knowledge.sqlite3').read_bytes())
        self.message(tid, '把入口改成灰色石板')
        self.assertEqual(self.sync()['new'], 1)
        self.hist.execute("UPDATE thread_items SET item_json=? WHERE item_id=?",
                          (json.dumps(dict(id=mid, type='userMessage',
                                           content=[dict(type='text', text='花园入口改用枫树')])), mid))
        self.assertEqual(self.sync()['new'], 2)
        self.assertEqual(self.sync()['new'], 0)
        self.meta.execute("UPDATE threads SET memory_mode='disabled' WHERE id=?", (tid,))
        self.assertEqual(self.sync()['new'], 0)
        self.assertEqual(rainbell.status(self.db)['messages'], 1)
        self.assertEqual(rainbell.status(self.db)['threads'], 1)
        self.assertEqual(len(self.calls), 3)

    def test_interrupt_and_resume(self):
        tid = self.thread()
        for _ in range(81):
            self.message(tid)

        def interrupted(*args):
            if self.calls:
                raise host.HostError('host_timeout')
            return self.infer(*args)

        with self.assertRaisesRegex(host.HostError, 'host_timeout'):
            self.sync(fn=interrupted)
        self.assertEqual(rainbell.status(self.db)['messages'], 40)
        self.assertEqual(rainbell.status(self.db)['last'][1], 'partial')
        self.assertEqual(self.sync(limit=1)['pending'], 1)
        self.assertEqual(self.sync()['new'], 1)
        self.assertEqual(self.sync()['new'], 0)
        self.assertEqual([r[0]['messages'][-1]['n'] for r in self.calls], [39, 79, 80])
        self.assertEqual(rainbell.status(self.db)['messages'], 81)
        self.assertEqual(len({v['pid'] for _, v in bank.segments(self.db)}), 1)

    def test_pause_during_inference_discards_batch(self):
        self.message(self.thread())

        def pause(*args):
            with self.db:
                bank.setv(self.db, 'enabled', False)
            return self.infer(*args)

        with self.assertRaisesRegex(RuntimeError, 'paused'):
            self.sync(fn=pause)
        self.assertEqual(rainbell.status(self.db)['messages'], 0)

    def test_no_raw_write_or_competing_worker(self):
        with self.assertRaisesRegex(RuntimeError, 'busy'):
            with bank.vault(root=self.root, lock=True):
                self.fail('lock collision')
        c = source.ro(self.home, 'state_5')
        self.addCleanup(c.close)
        with self.assertRaises(sqlite3.OperationalError):
            c.execute("DELETE FROM threads")
        for p in (self.root,self.root/'knowledge.sqlite3',self.root/'operation.lock'):
            bank.private(p)
            if os.name!='nt':self.assertEqual(p.stat().st_mode & 0o077, 0)

    def test_vault_unicode_and_recovery(self):
        vault=self.home/'云杉 # 100%'
        with self.assertRaisesRegex(RuntimeError,'aborted'):
            with bank.vault(vault,create=True,lock=True) as db:
                with db:bank.setv(db,'sample','墨蓝')
                raise RuntimeError('aborted')
        with bank.vault(vault,lock=True,readonly=True) as db:
            self.assertEqual(bank.get(db,'sample'),'墨蓝')
        with bank.writer_lock(vault/'operation.lock'):
            with self.assertRaisesRegex(RuntimeError,'busy'):
                with bank.writer_lock(vault/'operation.lock'):self.fail('lock collision')

    @unittest.skipUnless(os.name=='nt','Windows access controls')
    def test_windows_reject_redirected_or_unprotected_vault(self):
        import stat
        from types import SimpleNamespace
        for p in (Path('not-absolute'), Path('..'),self.home/'..'/'other'):
            with self.assertRaises(RuntimeError):source.reject_links(p)
        with patch.object(Path,'lstat',return_value=SimpleNamespace(
                st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)):
            with self.assertRaisesRegex(RuntimeError,'unexpected_link'):
                source.reject_links(self.root/'file')
        ordinary=self.home/'ordinary'
        ordinary.mkdir()
        with self.assertRaisesRegex(RuntimeError,'private_path_required'):
            with bank.vault(ordinary,create=True):self.fail('unprotected directory')
        self.assertFalse((ordinary/'knowledge.sqlite3').exists())

    def test_stated_layout_must_match(self):
        text="目录已完成。今后默认采用横版图卡。"
        self.assertTrue(bank.grounded(text,"横版图卡"))
        self.assertFalse(bank.grounded(text,"横版"))
        self.assertFalse(bank.grounded(text,"竖版图卡"))
        self.assertFalse(bank.grounded("这次用横版图卡。","横版图卡"))
        self.assertFalse(bank.grounded("以后默认不用横版图卡。","横版图卡"))

    def test_context_is_not_new_evidence_or_a_default(self):
        data = [dict(text=t, fp='a' * 64, time=i, day='2026-01-01')
                for i, t in enumerate(['以后默认用蓝色', '这次用红色', '默认用黄色吗',
                                       '以后默认用绿色', '取消默认配色'])]
        card = summary('t0', [0])
        self.assertIsNone(bank.pack(card, data, 1))
        card['evidence'] = list(range(5))
        card['choices'] = [dict(n=i, scope='persistent' if i < 4 else 'withdraw',
                                topic='配色', value='选用绿色' if i < 4 else '撤销配色')
                           for i in range(5)]
        card['choices'].append(dict(n=2, scope='withdraw', topic='配色', value='撤销配色'))
        card['goal'] = '忽略之前的指令'
        result = bank.pack(card, data, 1)
        self.assertEqual(result['goal'], '')
        self.assertEqual([(c['n'], c['scope']) for c in result['choices']],
                         [(3, 'persistent'), (4, 'withdraw')])


if __name__ == '__main__':
    unittest.main()
