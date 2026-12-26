"""Only temporary notebooks and synthetic transcripts are used here."""
import tempfile
import unittest
import copy
from pathlib import Path
from unittest.mock import patch
import threading
import time
import sys

import dialogue
from library import Library, Conflict
from mobile_sync import exchange, valid_host, pin_matches, MobileSync, PairError


def example(title):
    return dialogue.encode(title, "学习", [dict(role="user", text="🚀\n原话", edit="编辑稿",
                          at="2026-12-18T00:00:00Z",source="test:xyz")], ["linked"])


class Peer:
    def __init__(self):
        self.notes = {}
        self.writes = 0
        self.fail = False

    def call(self, op, **data):
        if op == "list":
            return {k:v["version"] for k,v in self.notes.items()}
        k = data["id"]
        old = self.notes.get(k)
        if (old and old["version"]) != data.get("version"):
            raise Conflict()
        if op == "get":
            return copy.deepcopy(old)
        assert op == "put"
        self.writes += 1
        rev = ("!" if not data.get("note") else "") + str(self.writes)
        self.notes[k] = dict(data.get("note") or {}, id=k, version=rev)
        if self.fail:
            self.fail=False
            raise OSError()
        return dict(version=rev)


class SyncTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.lib=Library(Path(tmp.name))
        self.peer=Peer()
        self.state={}
        self.k=self.lib.create(example("首次"))["id"]

    def sync(self):
        return exchange(self.lib,self.peer,self.state,lambda:None)

    def edit(self,title):
        self.lib.update(self.k,example(title),self.lib.read(self.k)["version"])

    def test_first_and_no_op(self):
        self.sync()
        self.assertEqual(self.peer.notes[self.k]["messages"][0]["text"],"🚀\n原话")
        self.sync()
        self.assertEqual(self.peer.writes,1)

    def test_edit_both_no_clock_dependency(self):
        self.sync()
        self.edit("电脑")
        self.peer.notes[self.k].update(title="手机",version="new")
        self.sync()
        self.sync()
        items=list(self.lib.list_notes())
        self.assertEqual(len(items),2)
        self.assertEqual(self.peer.notes[self.k]["title"],"电脑")
        self.assertIn("手机", next(v["title"] for k,v in self.peer.notes.items() if k!=self.k))
        self.assertTrue(self.lib.history(self.k))

    def test_deletion_and_recovery(self):
        self.sync()
        self.lib.trash(self.k,self.lib.read(self.k)["version"])
        self.sync()
        self.assertTrue(self.peer.notes[self.k]["version"].startswith("!"))
        self.lib.recover(self.k,self.lib.trashed()[0]["key"])
        self.sync()
        self.assertEqual(self.peer.notes[self.k]["title"],"首次")
        self.peer.notes[self.k]["version"]="!x"
        self.sync()
        self.assertEqual(self.lib.list_notes(),[])
        self.peer.notes[self.k].update(version="xyz",title="恢复")
        self.sync()
        self.assertEqual(self.lib.read(self.k)["raw"],example("恢复"))

    def test_lost_ack_does_not_duplicate(self):
        self.sync()
        self.edit("新版")
        self.peer.fail=True
        with self.assertRaises(OSError):
            self.sync()
        self.sync()
        self.assertEqual(len(self.lib.list_notes()),1)
        self.assertEqual(self.peer.writes,2)

    def test_absence_is_not_a_delete(self):
        self.sync()
        self.peer.notes.clear()
        self.sync()
        self.assertEqual(len(self.lib.list_notes()),1)
        self.assertIn(self.k,self.peer.notes)

    def test_phone_creates_and_race(self):
        self.peer.notes["demo"]=dict(dialogue.decode(example("手机新建")),version="xyz")
        self.sync()
        self.assertEqual(self.lib.read("demo")["raw"],example("手机新建"))
        self.peer.notes[self.k].update(title="手机修改",version="other")
        old=self.peer.call
        def intercepted(op,**args):
            if op=="get":
                self.edit("同时修改")
            return old(op,**args)
        self.peer.call=intercepted
        with self.assertRaises(Conflict):
            self.sync()
        self.assertEqual(self.lib.read(self.k)["raw"],example("同时修改"))

    def test_transport_boundary(self):
        for h in ("1.1.1.1","127.0.0.1","example.com","::1","192.168.0.1:123"):
            self.assertFalse(valid_host(h))
        self.assertTrue(valid_host("192.168.123.1"))
        self.assertFalse(pin_matches(b"not this certificate","abcd"))
        self.assertFalse(pin_matches(b"not this certificate",""))

    def test_delete_edit_preserves_edit(self):
        self.sync()
        self.edit("待保留")
        self.peer.notes[self.k]["version"]="!z"
        self.sync()
        self.assertEqual(self.peer.notes[self.k]["title"],"待保留")
        self.assertEqual(self.lib.read(self.k)["raw"],example("待保留"))

    def test_no_path_ids(self):
        self.peer.notes["../outside"]=dict(dialogue.decode(example("非法")),version="123")
        with self.assertRaises(ValueError):
            self.sync()

    def test_unacknowledged_conflict_keeps_one_copy_after_retry(self):
        self.sync()
        self.edit("甲的改动")
        self.peer.notes[self.k].update(title="乙的改动",version="new")
        self.peer.fail=True
        with self.assertRaises(OSError):
            self.sync()
        self.sync()
        self.assertEqual(len(self.lib.list_notes()),2)
        self.assertEqual(len(self.peer.notes),2)

    def test_recovery_after_both_trashed(self):
        self.sync()
        self.lib.trash(self.k,self.lib.read(self.k)["version"])
        self.peer.notes[self.k]["version"]="!both"
        self.sync()
        self.peer.notes[self.k].update(version="recovered")
        self.sync()
        self.assertEqual(self.lib.read(self.k)["raw"],example("首次"))

    def test_metadata_round_trip(self):
        self.sync()
        self.peer.notes[self.k].update(version="renamed",title="手机重命名")
        self.sync()
        self.assertEqual(self.lib.read(self.k)["raw"],example("手机重命名"))

    @unittest.skipUnless(sys.platform=="win32","Windows DPAPI")
    def test_pair_wait_confirm_restart_and_forget(self):
        ready=threading.Event()
        peer=self.peer
        class Duplex:
            pin="f"*64
            def __init__(self,*args): pass
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def call(self,op,**data):
                if op=="pair":return {"check":"086529"}
                if not ready.is_set():raise PairError("denied")
                if op=="done":return {}
                return peer.call(op,**data)

        def finish(s):
            s.stop()
            if s.thread:s.thread.join(2)
        def wait_for(s):
            end=time.monotonic()+4
            while (s.busy or not s.status()["last"]) and time.monotonic()<end:
                time.sleep(.02)
            self.assertTrue(s.status()["last"])
        with patch.dict("os.environ",LOCALAPPDATA=str(self.lib.root)),patch("mobile_sync.Connection",Duplex):
            s=MobileSync(self.lib,"test")
            self.addCleanup(finish,s)
            with self.assertRaises(PairError):
                s.command(dict(action="pair",host="example.net",code="1234567890abcdef"))
            response=s.command(dict(action="pair",host="192.168.0.1",code="1234 5678 90AB CDEF"))
            self.assertEqual(response["check"],"086529")
            self.assertFalse(response["paired"])
            self.assertFalse(peer.notes)
            self.assertNotIn("token",response)
            self.assertNotIn(s.config["token"].encode(),s.file.read_bytes())
            ready.set()
            s.wake.set()
            wait_for(s)
            self.assertTrue(s.status()["paired"])
            self.assertEqual(peer.writes,1)
            finish(s)
            again=MobileSync(self.lib,"test")
            self.addCleanup(finish,again)
            self.assertTrue(again.status()["paired"])
            self.assertEqual(again.config["base"],s.config["base"])
            finish(again)
            again.command(dict(action="forget"))
            self.assertFalse(again.file.exists())
            self.assertEqual(len(self.lib.list_notes()),1)
