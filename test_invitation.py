"""Pairing uses a loopback-only UDP inbox and temporary library in these tests."""
import hashlib
import hmac
import json
import socket
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from library import Library
import mobile_sync as sync


class InvitationTest(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        for stub in (patch.dict('os.environ',LOCALAPPDATA=root.name),
                     patch('mobile_sync.routes',return_value=[(1,'127.0.0.1','127.0.0.1')]),
                     patch('mobile_sync.valid_host',return_value=True)):
            stub.start()
            self.addCleanup(stub.stop)
        self.s=sync.MobileSync(Library(Path(root.name)),'fixture')
        self.addCleanup(self.s.stop)

    def invite(self):
        return self.s.command(dict(action="qr"))

    def test_refresh_recovers_changed_interface(self):
        with self.assertRaises(sync.PairError):
            self.s.command(dict(action="qr",local="192.168.1.7"))
        response=self.s.command(dict(action="qr",local="192.168.1.7",refresh=True))
        self.assertEqual(response["local"],"127.0.0.1")
        self.assertTrue(response["qr"].startswith("DNOTE1|127.0.0.1|"))

    def test_hotspot_uses_selected_gateway_and_retries_only_network_failures(self):
        self.invite()
        ticket=self.s.invitation
        gw="192.168.43.1"
        routes=[(1,"192.168.1.1","192.168.1.4"),(2,gw,ticket.address)]
        with patch("mobile_sync.routes",return_value=routes),patch("mobile_sync.PAIR_DELAYS",(0,0,0)), \
                patch("mobile_sync._hotspot_reply",side_effect=[TimeoutError(),(b"ok",gw)]) as reply:
            self.assertEqual(sync.hotspot_hello(ticket),(b"ok",gw))
            self.assertEqual(reply.call_count,2)
            self.assertTrue(all(c.args==(ticket,gw) for c in reply.call_args_list))
        with patch("mobile_sync._hotspot_reply",side_effect=sync.PairError("mismatch")) as reply:
            with self.assertRaisesRegex(sync.PairError,"mismatch"):sync.hotspot_hello(ticket)
            self.assertEqual(reply.call_count,1)

    def test_old_hotspot_click_and_cancelled_ticket_never_contact_gateway(self):
        old=self.invite()
        ticket=self.s.invitation
        current=self.invite()
        with patch("mobile_sync._tls_socket") as connect:
            with self.assertRaises(sync.PairError):
                self.s.command(dict(action="hotspot",qrId=old["qrId"]))
            with self.assertRaises(sync.PairError):sync.hotspot_hello(ticket)
            connect.assert_not_called()
        self.assertEqual(self.s.status()["qrId"],current["qrId"])
        self.assertFalse(self.s.status()["hotspotBusy"])

    def test_expiration_and_cancel(self):
        a=self.invite()
        self.assertNotIn('qr',self.s.status())
        self.assertNotIn(a["qr"].split('|')[-1],json.dumps(self.s.status()))
        first=self.s.invitation
        b=self.invite()
        self.assertEqual(first.sock.fileno(),-1)
        self.s.command(dict(action='cancelQR',qrId=a['qrId']))
        self.assertEqual(self.s.status()['qrId'],b['qrId'])
        self.s.command(dict(action='cancelQR',qrId=b['qrId']))
        self.assertIsNone(self.s.invitation)
        self.invite()
        ticket=self.s.invitation
        ticket.deadline=time.monotonic()-1
        proof=ticket.proof('phone:'+'f'*64)
        self.assertIsNone(ticket.verified_pin(('DNOTE1|'+'f'*64+'|'+proof).encode()))
        self.wait(lambda:not self.s.invitation)
        self.assertEqual(ticket.sock.fileno(),-1)

    def wait(self,test):
        end=time.monotonic()+4
        while time.monotonic()<end and not test():time.sleep(.02)
        self.assertTrue(test())

    def test_proof_single_use_and_both_confirmations(self):
        invite=self.invite()
        ticket=self.s.invitation
        pin='a'*64
        def sign(text):
            return hmac.new(ticket.key.encode(),text.encode(),'sha256').hexdigest()
        sent=[]
        allowed=False
        class Client:
            def __init__(self,ip,peer_pin,token):
                self.token=token
                assert peer_pin==pin
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def call(self,op,**kw):
                sent.append(op)
                if op=='pair':
                    assert kw['proof']==sign('pc:'+pin+':'+hashlib.sha256(self.token.encode()).hexdigest())
                    return {'check':'000234'}
                if op=='confirm':
                    assert kw['check']=='000234'
                    return {}
                if not allowed:raise sync.PairError('waiting')
                return {}
        with patch('mobile_sync.Connection',Client),patch.object(self.s,'save'),socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as udp:
            endpoint=(ticket.address,ticket.port)
            good=('DNOTE1|'+pin+'|'+sign('phone:'+pin)).encode()
            self.assertIsNone(ticket.verified_pin(b'invalid'))
            self.assertIsNone(ticket.verified_pin(good.replace(b'a'*64,b'b'*64)))
            udp.sendto(good,endpoint)
            self.wait(lambda:self.s.status()['confirmPC'])
            self.assertEqual(ticket.sock.fileno(),-1)
            self.assertFalse(self.s.status()['paired'])
            self.assertEqual(sent,['pair'])
            with self.assertRaises(sync.PairError):
                self.s.command({'action':'now'})
            with self.assertRaises(sync.PairError):
                self.s.command({'action':'confirmPC','check':'123456'})
            self.s.command({'action':'confirmPC','check':'000234'})
            self.wait(lambda:'list' in sent and not self.s.busy)
            self.assertEqual(sent[:3],['pair','confirm','list'])
            self.assertFalse(self.s.status()['paired'])
            self.assertNotIn('done',sent)
            allowed=True
            self.s.wake.set()
            self.wait(lambda:not self.s.busy and self.s.status()['last'])
            self.assertTrue(self.s.status()['paired'])
            self.assertEqual(sent.count('pair'),1)
            self.assertNotIn(ticket.key,json.dumps(self.s.config))
            self.s.stop()
            self.s.thread.join(2)
        self.assertFalse(self.s.file.exists())
