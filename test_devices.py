"""Independent synthetic devices. No connection to a real service or notebook."""
import json
import os
import socket
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import mobile_sync as sync
from library import Library
from test_sync import example, Peer


class Endpoint(Peer):
    def __init__(self,kind,digit):
        super().__init__()
        self.kind=kind
        self.pin=digit*64
        self.online=True
        self.approved=False
        self.token=None
        self.ops=[]
        self.qr_hello=None


class DevicesTest(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.lib=Library(Path(folder.name))
        self.note=self.lib.create(example("首次"))["id"]
        self.phone=Endpoint("phone","a")
        self.pad=Endpoint("tablet","b")
        self.routes={"192.168.43.1":self.phone,"192.168.43.8":self.pad}
        devices=self.routes
        class Link:
            def __init__(link,address,pin,token):
                peer=devices[address]
                if not peer.online:raise OSError()
                if not peer.pin.startswith(pin):raise sync.PairError("wrong pin")
                link.pin=peer.pin
                link.peer=peer
                link.token=token

            def __enter__(link):return link
            def __exit__(link,*args):pass
            def call(link,op,**data):
                p=link.peer
                p.ops.append(op)
                if op=="pair":
                    if p.approved:raise sync.PairError("already paired")
                    p.token=link.token
                    return dict(kind=p.kind,check="000005")
                if p.token!=link.token:raise sync.PairError("wrong device token")
                if op=="confirm":return {}
                if not p.approved:raise sync.PairError("not approved")
                if op=="reconnect":return {"reconnected":True}
                if op=="done":
                    return {"qrHello":p.qr_hello} if data.get("wantQr") and p.qr_hello else {}
                return p.call(op,**data)

        for stub in (patch.dict(os.environ,LOCALAPPDATA=folder.name),
                     patch("mobile_sync.Connection",Link),
                     patch("mobile_sync.routes",return_value=[(1,"192.168.43.1","127.0.0.1")]),
                     patch("mobile_sync.valid_host",return_value=True)):
            stub.start()
            self.addCleanup(stub.stop)
        if os.name!="nt":
            stub=patch("mobile_sync._vault",side_effect=lambda raw,_:raw)
            stub.start()
            self.addCleanup(stub.stop)
        self.restart()

    def restart(self):
        if hasattr(self,"s"):self.finish(self.s)
        self.s=sync.MobileSync(self.lib,"test-devices")
        self.addCleanup(self.finish,self.s)

    @staticmethod
    def finish(s):
        s.stop()
        if s.thread:s.thread.join(2)

    def wait(self,test=lambda:True):
        end=time.monotonic()+4
        while time.monotonic()<end:
            with self.s.lock:
                if not self.s.busy and not self.s.queue and test():return
            time.sleep(.01)
        self.fail("timed out: "+str(self.s.status()))

    def add(self,peer):
        host=next(addr for addr,value in self.routes.items() if value is peer)
        p=self.s.command(dict(action="pair",host=host,code=peer.pin[:16]))
        self.assertEqual(p["check"],"000005")
        key=p["pendingId"]
        peer.approved=True
        self.s.request_sync(key)
        self.wait(lambda:not self.s.pending())
        self.assertEqual(self.s.devices[key]["token"],peer.token)
        return key

    def scan(self,peer):
        self.routes["127.0.0.1"]=peer
        q=self.s.command(dict(action="qr"))
        ticket=self.s.invitation
        payload="DNOTE1|"+peer.pin+"|"+ticket.proof("phone:"+peer.pin)
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as udp:
            udp.sendto(payload.encode(),(ticket.address,ticket.port))
        self.wait(lambda:self.s.invitation is None)
        self.assertNotIn(q["qr"].split("|")[-1],json.dumps(self.s.status()))

    def pair_both(self):
        first=self.add(self.phone)
        second=self.add(self.pad)
        self.assertNotEqual(self.phone.token,self.pad.token)
        self.assertEqual([d["name"] for d in self.s.status()["devices"]],["手机","平板"])
        return first,second

    def test_manual_one_click_recovers_transient_connection_and_lost_reply(self):
        original=sync.Connection
        attempts=[]
        class Flaky(original):
            def __init__(link,address,pin,token):
                attempts.append((address,token))
                if len(attempts)==1:raise TimeoutError()
                super().__init__(address,pin,token)
            def call(link,op,**data):
                reply=super().call(op,**data)
                if op=="pair" and len(attempts)==2:raise ConnectionResetError()
                return reply
        with patch("mobile_sync.Connection",Flaky):
            result=self.s.command(dict(action="pair",host="192.168.43.1",code=self.phone.pin[:16]))
        self.assertEqual(result["check"],"000005")
        self.assertFalse(result["paired"])
        self.assertEqual(len(attempts[:3]),3)
        self.assertEqual(len(set(attempts[:3])),1)
        self.assertFalse(self.phone.notes)
        self.assertEqual(len(self.s.devices),1)

    def test_qr_one_hello_survives_first_connect_failure(self):
        original=sync.Connection
        attempts=[]
        def cold_start(*args):
            attempts.append(args)
            if len(attempts)==1:raise ConnectionRefusedError()
            return original(*args)
        with patch("mobile_sync.Connection",side_effect=cold_start):
            self.scan(self.phone)
        self.assertTrue(self.s.status()["confirmPC"])
        self.assertEqual(len(attempts),2)
        self.assertEqual(attempts[0],attempts[1])
        self.assertEqual(self.phone.ops,["pair"])

    def test_identity_rejection_is_final(self):
        with patch("mobile_sync.Connection",wraps=sync.Connection) as connect:
            with self.assertRaisesRegex(sync.PairError,"wrong pin"):
                self.s.command(dict(action="pair",host="192.168.43.1",code=self.pad.pin[:16]))
            self.assertEqual(connect.call_count,1)
        self.assertFalse(self.s.devices)
        self.assertFalse(self.phone.ops)

    def test_offline_retry_limit_and_manual_recovery(self):
        with patch("mobile_sync.Connection",side_effect=TimeoutError()) as connect, \
                patch("mobile_sync.PAIR_DELAYS",(0,0,0)):
            with self.assertRaisesRegex(sync.PairError,"未能连上"):
                self.s.command(dict(action="pair",host="192.168.43.1",code=self.phone.pin[:16]))
            self.assertEqual(connect.call_count,3)
        self.assertFalse(self.s.devices)
        self.assertFalse(self.s.manual)
        self.add(self.phone)

    def test_cancelling_during_qr_retry_prevents_enrollment(self):
        qr=self.s.command(dict(action="qr"))
        ticket=self.s.invitation
        pin=self.phone.pin
        def cancel(*args):
            self.s.command(dict(action="cancelQR",qrId=qr["qrId"]))
            raise TimeoutError()
        with patch("mobile_sync.Connection",side_effect=cancel) as connect, \
                patch("mobile_sync.PAIR_DELAYS",(0,0,0)):
            with self.assertRaises(sync.PairError):
                self.s.pair_request("192.168.43.1",pin,"1"*64,ticket=ticket)
            self.assertEqual(connect.call_count,1)
        self.assertFalse(self.s.devices)

    def test_existing_single_peer_upgrades_without_repair(self):
        first=self.add(self.phone)
        c=self.s.devices[first].copy()
        c.pop("name")
        self.finish(self.s)
        self.s.file.write_bytes(sync._vault(json.dumps(c).encode(),True))
        self.restart()
        self.wait()
        self.assertEqual(self.s.config["base"],c["base"])
        self.assertEqual(self.phone.ops.count("pair"),1)
        pad=self.add(self.pad)
        self.s.command(dict(action="rename",id=pad,name="书房平板"))
        self.restart()
        self.wait()
        self.assertEqual(self.s.devices[pad]["name"],"书房平板")
        self.assertEqual(len(self.s.devices),2)
        self.assertEqual(self.phone.writes,1)
        for secret in (c["pin"],self.phone.token,self.pad.token,"base"):
            self.assertNotIn(secret,json.dumps(self.s.status()))

    def test_offline_then_catch_up_and_relay_in_both_directions(self):
        phone,pad=self.pair_both()
        self.phone.online=False
        self.pad.notes[self.note].update(version="p1",title="平板编辑")
        self.s.command(dict(action="all"))
        self.wait()
        self.assertIn("暂未连接",self.s.reports[phone])
        self.assertEqual(self.lib.read(self.note)["raw"],example("平板编辑"))
        self.phone.online=True
        self.s.command(dict(action="now",id=phone))
        self.wait()
        self.assertEqual(self.phone.notes[self.note]["title"],"平板编辑")
        self.phone.notes[self.note].update(version="m1",title="手机编辑")
        self.s.command(dict(action="now",id=phone))
        self.wait()
        self.assertEqual(self.pad.notes[self.note]["title"],"手机编辑")
        self.pad.notes[self.note]["version"]="!deleted"
        self.s.command(dict(action="now",id=pad))
        self.wait()
        self.assertTrue(self.phone.notes[self.note]["version"].startswith("!"))
        self.assertFalse(self.lib.list_notes())

    def test_conflict_keeps_two_copies_and_converges(self):
        self.pair_both()
        self.phone.notes[self.note].update(version="a1",title="手机内容")
        self.pad.notes[self.note].update(version="b1",title="平板内容")
        self.s.command(dict(action="all"))
        self.wait()
        self.assertEqual({n["title"] for n in self.phone.notes.values()},{"手机内容","平板内容（平板冲突副本）"})
        self.assertEqual(self.pad.notes.keys(),self.phone.notes.keys())
        self.assertEqual(len(self.lib.list_notes()),2)
        writes=(self.phone.writes,self.pad.writes)
        self.s.request_sync()
        self.wait()
        self.assertEqual((self.phone.writes,self.pad.writes),writes)

    def test_qr_add_cancel_then_reconnect_only_selected_peer(self):
        phone=self.add(self.phone)
        self.scan(self.pad)
        self.assertEqual(self.pad.ops,["pair"])
        self.assertTrue(self.s.status()["confirmPC"])
        self.assertTrue(self.s.status()["paired"])
        self.assertEqual(len(self.s.status()["devices"]),1)
        self.s.command(dict(action="forget",id=self.s.pending()))
        self.assertEqual(list(self.s.devices),[phone])
        self.scan(self.pad)
        pad=self.s.pending()
        self.s.command(dict(action="confirmPC",id=pad,check="000005"))
        self.wait()
        self.assertFalse(self.pad.notes)
        self.pad.approved=True
        self.s.request_sync(pad)
        self.wait()
        self.assertTrue(self.pad.notes)
        self.assertEqual(self.pad.ops.count("confirm"),1)
        before=self.s.devices[phone].copy()
        self.scan(self.pad)
        self.assertFalse(self.s.status()["check"])
        self.assertEqual(self.pad.ops.count("reconnect"),1)
        self.assertEqual(self.pad.ops.count("pair"),2)
        self.assertEqual(self.s.devices[phone],before)

    def test_only_matching_device_and_current_scan_can_use_the_sync_route(self):
        phone,pad=self.pair_both()
        before={k:(v["host"],v["token"],v["base"].copy()) for k,v in self.s.devices.items()}
        def tablet_receipt():
            return "DNOTE1|"+self.pad.pin+"|"+self.s.invitation.proof("phone:"+self.pad.pin)
        self.s.command(dict(action="qr"))
        old=tablet_receipt()
        qr=self.s.command(dict(action="qr"))
        ticket=self.s.invitation
        good=tablet_receipt()
        # A phone syncing normally should not consume the tablet's invitation.
        self.s.request_sync(phone)
        self.wait()
        self.assertIsNone(ticket.sync_reply)
        self.assertEqual(self.s.status()["qrId"],qr["qrId"])
        # Neither the wrong connection nor a cancelled QR may confirm this scan.
        self.phone.qr_hello=good
        self.pad.qr_hello=old
        self.s.request_sync()
        self.wait()
        self.assertIsNone(ticket.sync_reply)
        self.assertEqual(self.s.status()["qrId"],qr["qrId"])
        self.pad.qr_hello=good
        self.s.request_sync(pad)
        self.wait(lambda:self.s.invitation is None)
        self.assertIn("平板已通过原配对重连并同步",self.s.status()["notice"])
        self.assertNotIn("reconnect",self.phone.ops)
        self.assertEqual(self.pad.ops.count("reconnect"),1)
        for key,device in ((phone,self.phone),(pad,self.pad)):
            self.assertEqual(device.ops.count("pair"),1)
            c=self.s.devices[key]
            self.assertEqual((c["host"],c["token"],c["base"]),before[key])

    def test_expired_scan_does_not_prevent_normal_sync(self):
        pad=self.add(self.pad)
        self.s.command(dict(action="qr"))
        ticket=self.s.invitation
        self.pad.qr_hello="DNOTE1|"+self.pad.pin+"|"+ticket.proof("phone:"+self.pad.pin)
        ticket.deadline=time.monotonic()-1
        note=self.lib.create(example("照常同步"))["id"]
        self.s.request_sync(pad)
        self.wait(lambda:self.s.invitation is None)
        self.assertIn(note,self.pad.notes)
        self.assertNotIn("reconnect",self.pad.ops)
        self.assertIn("已过期",self.s.status()["notice"])

    def test_route_changes_only_after_authenticated_reconnect(self):
        phone,pad=self.pair_both()
        token=self.pad.token
        self.pad.token=None
        self.scan(self.pad)
        self.assertEqual(self.s.devices[pad]["host"],"192.168.43.8")
        self.pad.token=token
        prev=self.s.devices[pad]["base"]
        self.scan(self.pad)
        self.assertEqual(self.s.devices[pad]["host"],"127.0.0.1")
        self.assertEqual(self.s.devices[pad]["base"],prev)
        self.assertEqual(self.s.devices[phone]["host"],"192.168.43.1")
        self.assertEqual(self.pad.ops.count("pair"),1)

    def test_unlink_is_scoped_and_write_failures_roll_back(self):
        phone,pad=self.pair_both()
        with self.assertRaises(sync.PairError):
            self.s.command(dict(action="forget"))
        with patch.object(self.s,"save",side_effect=OSError()):
            with self.assertRaises(sync.PairError):
                self.s.command(dict(action="forget",id=pad))
        self.assertEqual(len(self.s.devices),2)
        self.s.command(dict(action="forget",id=pad))
        self.restart()
        self.wait()
        self.assertEqual(list(self.s.devices),[phone])
        self.assertEqual(len(self.lib.list_notes()),1)

    def test_unreadable_state_cannot_be_overwritten(self):
        self.s.file.parent.mkdir(parents=True,exist_ok=True)
        self.s.file.write_bytes(b"not a pairing")
        self.restart()
        self.assertTrue(self.s.status()["blocked"])
        with self.assertRaises(sync.PairError):
            self.s.command(dict(action="qr"))
        self.assertEqual(self.s.file.read_bytes(),b"not a pairing")
