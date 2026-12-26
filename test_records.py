"""Offline round trips with the recorder that ships in the Windows package."""
from pathlib import Path
import json
import importlib.util
import tempfile
import threading
import unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

import dialogue
import records
import server
from library import Library, Conflict

helper=Path(__file__).resolve().parent/"codex"/"conversation-notebook"/"scripts"/"notebook.py"
spec=importlib.util.spec_from_file_location("record_helper",helper)
recorder=importlib.util.module_from_spec(spec)
spec.loader.exec_module(recorder)
installer_path=Path(__file__).resolve().parent/"desktop"/"install_codex.py"
installer_spec=importlib.util.spec_from_file_location("notebook_installer",installer_path)
installer=importlib.util.module_from_spec(installer_spec)
installer_spec.loader.exec_module(installer)


def row(i,text=None):
    return dict(role="user" if i%2 else "assistant",text=text or f"发言 {i}",
                source=f"chat:message-{i}",at=f"2026-12-13T02:00:{i:02}.000Z")


class Records(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.lib=Library(Path(folder.name))
        self.data=dict(title="研究",group="讨论",messages=[row(1),row(2)],apply=True)

    def test_preview_and_duplicate_creation(self):
        self.assertEqual(records.capture(self.lib,dict(self.data,apply=False))["added"],2)
        self.assertEqual(self.lib.list_notes(),[])
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda _:records.capture(self.lib,self.data),range(4)))
        self.assertEqual(sorted(r["added"] for r in results),[0,0,0,2])
        self.assertEqual(len(self.lib.list_notes()),1)
        self.assertFalse(self.lib.history(results[0]["id"]))

    def test_overlap_and_repeated_text(self):
        saved=records.capture(self.lib,self.data)
        additions=dict(id=saved["id"],version=saved["version"],
                       messages=[row(2),row(3,row(1)["text"])],apply=True)
        newer=records.capture(self.lib,additions)
        self.assertEqual((newer["added"],newer["skipped"]),(1,1))
        with self.assertRaises(Conflict):records.capture(self.lib,additions)
        with self.assertRaises(records.Invalid):
            records.capture(self.lib,dict(additions,version=newer["version"],messages=[row(1,"篡改")]))
        self.assertEqual(len(self.lib.history(saved["id"])),1)

    def test_old_event_timestamp_match_only_when_text_coincides(self):
        old=row(1)
        del old["source"]
        old.update(ordinal=100,at="2026-12-13T02:00:01.004Z")
        self.lib.create(dialogue.encode("研究","讨论",[old],[]))
        result=records.capture(self.lib,dict(self.data,messages=[row(1)]))
        self.assertEqual(result["added"],0)
        self.assertFalse(records.same_record(old,row(1,"改过")))
        self.assertFalse(records.same_record(old,row(3,old["text"])))

    def test_edit_and_hide_keep_original_and_source(self):
        saved=records.capture(self.lib,self.data)
        args=dict(id=saved["id"],index=0,version=saved["version"])
        revised=records.change(self.lib,dict(args,action="edit",text="修改\n\n**新内容**\r\n<!-- msg {} -->"))
        with self.assertRaises(Conflict):records.change(self.lib,dict(args,action="hide"))
        hidden=records.change(self.lib,dict(args,version=revised["version"],action="hide"))
        found=records.capture(self.lib,self.data)
        self.assertEqual(found["skipped"],2)
        m=records.get_note(self.lib,saved["id"])["messages"][0]
        self.assertTrue(m["hidden"])
        self.assertIn("**新内容**",m["display"])
        self.assertEqual(m["text"],row(1)["text"])
        self.assertEqual(m["source"],row(1)["source"])
        self.lib.restore(saved["id"],self.lib.history(saved["id"])[-1]["key"],hidden["version"])
        self.assertNotIn("edit",records.get_note(self.lib,saved["id"])["messages"][0])

    def test_marker_fenced_text_and_raw(self):
        tag='\ue200visualize\ue202{"path":"C:/abc.html","mode":"wide"}\ue201'
        body="说明\n\n"+tag+"\n\n"+"\x60"*3+"\n"+tag+"\n"+"\x60"*3
        m=dialogue.decode(dialogue.encode("测试","分组",[row(2,body)],[]))["messages"][0]
        self.assertEqual(m["display"].count(tag),1)
        self.assertEqual(m["text"],body)
        self.assertEqual(dialogue.present("user",body),body)


class RecordTool(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.skill=self.root/"installed-skill"
        self.skill.mkdir()
        (self.skill/"notebook-root.json").write_text(
            json.dumps({"root":str(self.root)}),encoding="utf-8")
        original_skill=recorder.SKILL
        recorder.SKILL=self.skill
        self.addCleanup(setattr,recorder,"SKILL",original_skill)
        self.thread="00000000-0000-0000-0000-000000000001"
        self.service=server.build_server(self.root,0)
        self.addCleanup(self.service.server_close)
        worker=threading.Thread(target=self.service.serve_forever,args=(.01,))
        worker.start()
        self.addCleanup(worker.join,2)
        self.addCleanup(self.service.shutdown)
        self.client=recorder.Client(self.root,self.service.server_port)

    def prepare_package(self,folder):
        app=folder/"app"
        source=app/"codex"/installer.NAME
        for rel,data in (
            ("runtime/python.exe",b"python"),
            ("runtime/pythonw.exe",b"pythonw"),
            ("server.py",b"server"),
            ("records.py",b"records"),
            ("codex/conversation-notebook/SKILL.md",b"skill"),
            ("codex/conversation-notebook/agents/openai.yaml",b"ui"),
            ("codex/conversation-notebook/scripts/notebook.py",b"script"),
        ):
            target=app/rel
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(data)
        return app

    def test_shared_installer_is_non_destructive_rebindable_and_checks_managed_hashes(self):
        home=self.root/"codex-home"
        package=self.root/"package"
        app=self.prepare_package(package)
        target=installer.install(package,home)
        self.assertEqual(target.resolve(),(home/"skills"/installer.NAME).resolve())
        self.assertEqual(json.loads((target/installer.CONFIG).read_text())["root"],str(package.resolve()))
        (target/"user-file.txt").write_text("keep me",encoding="utf-8")
        self.assertEqual(installer.install(package,home),target)
        moved=self.root/"moved-package"
        moved_app=self.prepare_package(moved)
        result=installer.install(moved,home)
        self.assertEqual(result.resolve(),target.resolve())
        self.assertEqual(json.loads((result/installer.CONFIG).read_text())["root"],str(moved.resolve()))
        self.assertEqual((result/"user-file.txt").read_text(encoding="utf-8"),"keep me")
        (result/"scripts/notebook.py").write_text("user edit",encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"文件有改动"):
            installer.install(moved,home)

    def test_shared_installer_preserves_unmanaged_skill(self):
        home=self.root/"codex-home"
        package=self.root/"package"
        self.prepare_package(package)
        target=home/"skills"/installer.NAME
        target.mkdir(parents=True)
        original=target/"SKILL.md"
        original.write_text("user skill",encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"未覆盖"):
            installer.install(package,home)
        self.assertEqual(original.read_text(encoding="utf-8"),"user skill")

    def test_shared_installer_rejects_a_forged_managed_marker(self):
        home=self.root/"codex-home"
        package=self.root/"package"
        self.prepare_package(package)
        target=home/"skills"/installer.NAME
        target.mkdir(parents=True)
        (target/installer.MARKER).write_text("forged",encoding="utf-8")
        original=target/"personal.md"
        original.write_text("private change",encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"安装记录"):
            installer.install(package,home)
        self.assertEqual(original.read_text(encoding="utf-8"),"private change")

    def write_log(self,part,messages):
        folder=self.root/"sessions"
        folder.mkdir(exist_ok=True)
        path=folder/f"rollout-{part}-{self.thread}.jsonl"
        lines=[dict(type="session_meta",payload=dict(id=self.thread))]
        lines.extend(dict(timestamp=row(n)["at"],type="response_item",payload=m) for n,m in enumerate(messages,1))
        path.write_text("".join(json.dumps(line)+"\n" for line in lines),encoding="utf8")

    def test_scoped_two_file_import_edit_and_replay(self):
        def turn(n,role,text,**kwargs):
            return dict(id=str(n),type="message",role=role,content=[
                dict(type="output_text" if role=="assistant" else "input_text",text=text)],**kwargs)
        self.write_log("1",[
            turn(1,"system","不能收录"),turn(2,"user","<environment_context>不能收录"),
            turn(3,"user","  原问题\r\n换行  "),turn(4,"assistant","公开进度",phase="commentary"),
            turn(5,"assistant","不可见",phase="analysis"),dict(type="function_call_output",output="工具结果")])
        self.write_log("2",[turn(6,"assistant","**回复**",phase="final_answer"),turn(7,"user","追问")])
        with patch.object(recorder,"Client",return_value=self.client),patch.object(recorder,"HOME",self.root):
            call=recorder.main
            flags=["--thread",self.thread]
            scan=call(["scan","--full"]+flags)
            self.assertEqual([m["role"] for m in scan],["user","progress","assistant","user"])
            a,b,c,d=[m["key"] for m in scan]
            empty=call(["catalog"])
            create=["record","--full","--title","样本","--group","研究","--start",a,"--end",c]+flags
            self.assertFalse(call(create)["applied"])
            self.assertEqual(empty,call(["catalog"]))
            first=call(create+["--apply"])
            self.assertEqual(first["verified"],3)
            self.assertEqual(call(create+["--apply"])["added"],0)
            key=first["id"]
            m=call(["show","--note",key,"--number","1"])["message"]
            self.assertEqual(m["text"],"  原问题\r\n换行  ")
            second=call(["record","--note",key,"--version",first["version"],"--start",c,"--end",d,"--keep",c,d,"--apply"]+flags)
            self.assertEqual(second["added"],1)
            with self.assertRaises(ValueError):
                call(["change","--note",key,"--number","1","--version",first["version"],"--hide","--apply"])
            edit=call(["change","--note",key,"--number","1","--version",second["version"],
                       "--replace","原问题","--with-text","编辑内容","--apply"])
            self.assertTrue(edit["verified"])
            self.assertEqual(call(create+["--apply"])["added"],0)
            other=self.service.library.create(dialogue.encode("第二篇","测试",[row(9)],[]))
            meta=call(["meta","--note",key,"--version",edit["version"],"--link",other["id"],"--apply"])
            self.assertEqual(meta["links"],[other["id"]])
            self.assertEqual(call(["show","--note",key,"--number","1"])["message"]["text"],m["text"])
            with self.assertRaises(ValueError):recorder.select(recorder.source_rows(self.thread,self.root),d,b)

    def test_shared_install_reads_only_its_configured_root(self):
        self.assertEqual(recorder.configured_root(),self.root.resolve())
        wrong=self.root/"wrong-folder"
        wrong.mkdir()
        (self.skill/"notebook-root.json").write_text(json.dumps({"root":str(wrong)}),encoding="utf-8")
        self.assertEqual(recorder.Client().root,wrong.resolve())
        with self.assertRaisesRegex(ValueError,"不是指定的手记"):
            recorder.Client(port=self.service.server_port).connect(start=False)
        for invalid in ({},{"root":"relative"}):
            (self.skill/"notebook-root.json").write_text(json.dumps(invalid),encoding="utf-8")
            with self.assertRaises(ValueError):recorder.configured_root()

    def test_discussion_only_create_append_and_verbatim_excerpts(self):
        def turn(n,role,text,phase="final_answer"):
            kind="input_text" if role=="user" else "output_text"
            return dict(id=str(n),type="message",role=role,phase=phase,
                        content=[dict(type=kind,text=text)])
        question="为什么只测 strict 会漏掉普通模式？"
        evidence="两者共用 parse()。\r\n普通模式要兼容。"
        counter="若已分开实现，这个推断就不成立。"
        self.write_log("1",[
            turn(1,"user","帮我改代码。"+question+"再给我打包。"),
            turn(2,"assistant","正在改代码","commentary"),
            turn(3,"assistant",evidence+"\n已完成打包。\n"+counter),
            turn(4,"user","重启一下"),
            turn(5,"assistant","已重启。"),
            turn(6,"user","怎样验证？"),
            turn(7,"assistant","两个模式都需要边界用例。"),
            turn(8,"user","记下来"),
            turn(9,"assistant","手记已整理。")])
        with patch.object(recorder,"Client",return_value=self.client),patch.object(recorder,"HOME",self.root):
            def call(*args):
                return recorder.main([*args,"--thread",self.thread])
            a,b,c,d,e,f,g,h=[m["key"] for m in call("scan")]
            self.assertEqual(call("scan","--key",a)["text"],"帮我改代码。"+question+"再给我打包。")
            create=["record","--title","兼容性","--group","研究","--start",a,"--end",d]
            review=call(*create)
            self.assertEqual((len(review["review"]),review["progress_excluded"]),(4,1))
            with self.assertRaises(ValueError):
                call(*create,"--apply")
            parts=["--quote",b,"若已","不成立。","--quote",a,"为什么","模式？",
                   "--quote",b,"两者","要兼容。"]
            preview=call(*create,*parts)
            self.assertEqual((preview["excerpts"],preview["messages_excluded"]),(3,2))
            self.assertEqual(self.client.call("catalog")["notes"],[])
            saved=call(*create,*parts,"--apply")
            self.assertEqual(saved["verified"],3)
            self.assertEqual(call(*create,*parts,"--apply")["added"],0)
            append=["record","--note",saved["id"],"--version",saved["version"],
                    "--start",c,"--end",h,"--keep",f,e]
            self.assertEqual(call(*append)["messages_excluded"],4)
            self.assertEqual(call(*append,"--apply")["added"],2)
            rows=self.client.entry(saved["id"])["messages"]
            self.assertEqual([m["text"] for m in rows],
                             [question,evidence,counter,"怎样验证？","两个模式都需要边界用例。"])
            self.assertEqual([m["at"] for m in rows],[row(i)["at"] for i in (1,3,3,6,7)])
            self.assertEqual([m["role"] for m in rows],["user","assistant","assistant","user","assistant"])
            self.assertEqual(sum(":excerpt-" in m["source"] for m in rows),3)
            self.assertNotIn("打包",self.service.library.read(saved["id"])["raw"])

    def test_invalid_discussion_boundaries_do_not_expand_selection(self):
        mixed=row(1,"第一次；第二次。")
        key=recorder.handle(mixed)
        progress=dict(row(2),role="progress")
        for keep,quotes in [([],[]),([recorder.handle(progress)],[]),(["unknown"],[]),
                            ([],[(key,"第","。")]),([],[(key,"第二","第一")]),
                            ([],[(key,"不存在","。")]),([key],[(key,"第二","。")]),
                            ([],[(key,"第一","。"),(key,"第二","。")])]:
            with self.subTest(keep=keep,quotes=quotes),self.assertRaises(ValueError):
                recorder.discussion([mixed,progress],keep,quotes)

    def test_one_reply_can_supply_two_distinct_verbatim_passages(self):
        first = "短提示要保留判断依据。"
        second = "长期记忆还需要反例。"
        answer = row(2, first+"\n\n"+second)
        original = [row(1,"策略提示保留什么？长期记忆呢？"), answer, row(3,"再问一句，提示多短合适？")]
        keys = [recorder.handle(m) for m in original]
        p = recorder.discussion(original, [keys[2]], [(keys[0],"策略","什么？"),(keys[1],"短提示","判断依据。")])
        q = recorder.discussion(original, [], [(keys[0],"长期","呢？"),(keys[1],"长期记忆","反例。")])
        lib = self.service.library
        a = records.capture(lib,dict(title="提示词",group="研究",messages=p,apply=True))
        b = records.capture(lib,dict(title="记忆",group="研究",messages=q,links=[a["id"]],apply=True))
        left = records.get_note(lib,a["id"])["messages"]
        right = records.get_note(lib,b["id"])["messages"]
        self.assertEqual([m["text"] for m in left],["策略提示保留什么？",first,original[2]["text"]])
        self.assertEqual([m["text"] for m in right],["长期记忆呢？",second])
        self.assertNotEqual(left[1]["source"],right[1]["source"])
        for segment in [left[1],right[1]]:
            self.assertEqual((segment["at"],segment["role"]),(answer["at"],answer["role"]))

    def test_split_mixed_turn_and_return_to_the_first_question(self):
        def turn(n, role, text):
            kind = "input_text" if role == "user" else "output_text"
            return dict(id=str(n), type="message", role=role, phase="final_answer",
                        content=[dict(type=kind, text=text)])

        first = "策略提示词越短越好吗？"
        answer = "经验可以帮助模型判断。"
        next_question = "那长期记忆该存什么？"
        reply = "应当留下经验成立的条件。"
        correction = "回到提示词，长度不是标准。"
        self.write_log("1", [turn(1, "user", first), turn(2, "assistant", answer),
            turn(3, "user", "帮我改代码。"+next_question), turn(4, "assistant", reply),
            turn(5, "user", correction)])
        with patch.object(recorder,"Client",return_value=self.client), patch.object(recorder,"HOME",self.root):
            def call(*args):
                return recorder.main([*args, "--thread", self.thread])
            a,b,c,d,e = [m["key"] for m in call("scan")]
            create = ["record","--group","讨论","--title","策略提示词的取舍",
                      "--start",a,"--end",e,"--keep",a,b,e]
            self.assertEqual(call(*create)["added"],3)
            one = call(*create,"--apply")
            follow = ["record","--group","讨论","--title","长期记忆的内容","--link",one["id"],
                      "--start",c,"--end",d,"--quote",c,"那长期","什么？","--keep",d]
            self.assertEqual(call(*follow)["excerpts"],1)
            two = call(*follow,"--apply")
            self.assertEqual(two["links"],[one["id"]])
            for key,expected in [(one["id"],[first,answer,correction]),(two["id"],[next_question,reply])]:
                self.assertEqual([m["text"] for m in self.client.entry(key)["messages"]],expected)
            self.assertEqual(call(*follow,"--apply")["added"],0)
            self.assertFalse((self.root/"reviews").exists())


if __name__=="__main__":
    unittest.main()
