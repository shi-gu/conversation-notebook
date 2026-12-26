"""Run on desktop with the JDK and the JVM org.json dependency; no phone or real data."""
import os
import json
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root))
from mobile_sync import Connection, PairError, exchange
from library import Library
from test_sync import example
import dialogue
import mobile_sync

def qr_flow(jdk,cache,src,dir,store,port,cp,flags):
    cp+=os.pathsep+str(cache/"platform"/"android-35"/"android.jar")
    subprocess.run([jdk/"javac.exe","-encoding","UTF-8","-d",dir,"-cp",cp,
                    src.parent/"src"/"PairTicket.java",src.parent/"src"/"Phone.java",src/"PairPeer.java"],check=True,**flags)
    lib=Library(dir/"testqr")
    lib.create(example("扫码同步"))
    route=(1,"127.0.0.1","127.0.0.1")
    with patch.dict(os.environ,LOCALAPPDATA=str(dir)),patch("mobile_sync.routes",return_value=[route]),\
            patch("mobile_sync.valid_host",side_effect=lambda host:host=="127.0.0.1"),\
            patch("mobile_sync.Connection",side_effect=lambda *args:Connection(*args,port=port)):
        s=mobile_sync.MobileSync(lib,"qrfixture")
        p=subprocess.Popen([jdk/"java.exe","-ea","-cp",cp,"local.shouji.PairPeer",store,dir/"qrphone",str(port)],
                           stdout=subprocess.PIPE,stdin=subprocess.PIPE,text=True,**flags)
        try:
            # The first request reached Android but its reply never reached the PC.
            # The repeated request must recover the very same pending approval.
            checks=[]
            real_call=Connection.call
            def lose_reply(peer,op,**kw):
                result=real_call(peer,op,**kw)
                if op=="pair":
                    checks.append(result["check"])
                    if len(checks)==1:raise ConnectionResetError()
                return result
            with patch.object(Connection,"call",lose_reply):
                ticket=s.command({"action":"qr"})
                print(ticket["qr"].replace("127.0.0.1","192.168.43.2"),file=p.stdin,flush=True)
                line=p.stdout.readline().strip()
                assert line.startswith("NEED_PC:"),line
                check=line.split(":")[1]
                end=time.monotonic()+4
                while not s.status()["check"] and time.monotonic()<end:time.sleep(.02)
                assert checks==[check,check]
                assert check==s.status()["check"] and s.status()["confirmPC"] and not s.status()["last"]
            print("OK; lost first pairing reply recovered with the same Android confirmation")
            s.command({"action":"confirmPC","check":check})
            assert p.stdout.readline().strip()=="NEED_PHONE" and not s.status()["paired"]
            print("Y",file=p.stdin,flush=True)
            assert p.stdout.readline().strip()=="ALLOWED"
            # Let the normal approval poll finish. A second forced sync could
            # immediately replace the first receipt's incoming count with zero.
            synced=p.stdout.readline().strip()
            assert synced=="SYNCED",(synced,s.status()["message"])
            assert s.status()["devices"][0]["name"]=="平板"
            lib.create(example("扫码重连自动补发"))
            before=s.config.copy()
            ticket=s.command({"action":"qr"})
            print(ticket["qr"].replace("127.0.0.1","192.168.43.2"),file=p.stdin,flush=True)
            assert p.stdout.readline().strip()=="READY_AGAIN"
            for token in (secrets.token_hex(32),before["token"]):
                try:
                    with Connection("127.0.0.1",before["pin"],token,port) as peer:
                        proof=s.invitation.proof("pc:"+before["pin"]+":"+mobile_sync.sha(token.encode()))
                        peer.call("reconnect",proof=proof if token!=before["token"] else "0"*64)
                    raise AssertionError("reconnect accepted without both approvals")
                except PairError:
                    pass
            print("Y",file=p.stdin,flush=True)
            assert p.stdout.readline().strip()=="RECONNECTED"
            assert len(s.config["base"])==2 and before["token"]==s.config["token"]
            print("OK; UDP, Android Phone state, TLS, dual approval, cancel, trusted QR reconnect and immediate sync")
            ticket=s.command({"action":"qr"})
            print(ticket["qr"].replace("127.0.0.1","192.168.43.2"),file=p.stdin,flush=True)
            assert p.stdout.readline().strip()=="TIMED_OUT"
            with Connection("127.0.0.1",before["pin"],before["token"],port) as peer:
                peer.call("done",sent=0,received=0,warnings=[])
            print("Y",file=p.stdin,flush=True)
            assert p.stdout.readline().strip()=="EXPIRED_BEFORE_POLL"
            with Connection("127.0.0.1",before["pin"],before["token"],port) as peer:
                receipt=peer.call("done",sent=0,received=0,warnings=[],wantQr=True)
                assert "qrHello" not in receipt
            print("Y",file=p.stdin,flush=True)
            assert p.stdout.readline().strip()=="NO_UDP"
            lib.create(example("仅有正常同步连接时的平板修改"))
            # No wake, manual command or UDP response. The QR window shortens the next poll.
            assert p.stdout.readline().strip()=="SYNC_ONLY"
            assert p.wait(timeout=5)==0 and s.status()["paired"]
            assert not s.status()["qrId"] and "原配对重连" in s.status()["notice"]
            assert len(s.config["base"])==3 and s.config["token"]==before["token"]
            print("OK; stale QR warning cleared, TLS-only QR receipt, automatic sync without UDP")
        finally:
            s.stop()
            if s.thread:s.thread.join(3)
            if p.poll() is None:p.terminate()
            p.wait(timeout=5)

        # Fresh device, no UDP, no stored identity, no credentials on the hello socket.
        s=mobile_sync.MobileSync(lib,"hotspotfixture")
        p=subprocess.Popen([jdk/"java.exe","-ea","-cp",cp,"local.shouji.PairPeer",store,dir/"hotspot",str(port),"hotspot"],
                           stdout=subprocess.PIPE,stdin=subprocess.PIPE,stderr=subprocess.PIPE,text=True,**flags)
        try:
            ticket=s.command({"action":"qr"})
            print(ticket["qr"].replace("127.0.0.1","192.168.43.2"),file=p.stdin,flush=True)
            assert p.stdout.readline().strip()=="HOTSPOT_READY"
            with patch("mobile_sync.PORT",port):
                other=mobile_sync.Invitation("127.0.0.1")
                try:
                    try:
                        mobile_sync.hotspot_hello(other)
                    except (KeyError,PairError):pass
                    else:raise AssertionError("unscanned invitation accepted")
                finally:other.close()
                assert not s.devices
                assert not list((dir/"hotspot").glob("*.json"))
                s.command({"action":"hotspot","qrId":ticket["qrId"]})
                line=p.stdout.readline().strip()
                assert line.startswith("NEED_PC:"),line
                check=line.split(":")[1]
                end=time.monotonic()+4
                while not s.status()["check"] and time.monotonic()<end:time.sleep(.02)
                assert check==s.status()["check"] and s.status()["confirmPC"] and not s.status()["last"]
                s.command({"action":"confirmPC","check":check})
                assert p.stdout.readline().strip()=="NEED_PHONE" and not s.status()["paired"]
                assert not list((dir/"hotspot").glob("*.json"))
                print("Y",file=p.stdin,flush=True)
                assert p.stdout.readline().strip()=="ALLOWED"
                synced=p.stdout.readline().strip()
                assert synced=="SYNCED",(synced,p.stderr.read() if p.poll() is not None else s.status())
                assert p.wait(timeout=5)==0 and s.status()["paired"]
            sent={row["id"]:mobile_sync._note(row) for row in lib.list_notes()}
            received={f.stem:json.loads(f.read_text(encoding="utf-8")) for f in (dir/"hotspot").glob("*.json")}
            assert len(sent)==3 and sent.keys()==received.keys()
            for k,note in sent.items():
                for field in ("title","group","links","messages"):
                    assert received[k][field]==note[field],field
            assert s.status()["devices"][0]["name"]=="手机"
            print("OK; no UDP on first pair, wrong QR rejected, dual approval, all 3 notes verified on disk")
        finally:
            s.stop()
            if s.thread:s.thread.join(3)
            if p.poll() is None:p.terminate()
            p.wait(timeout=5)

def test():
    jdk=Path(os.environ["JAVA_HOME"])/"bin"
    cache=Path(os.environ["LOCALAPPDATA"])/"ConversationNotebook"/"AndroidBuild"
    src=Path(__file__).parent
    flags={"creationflags":subprocess.CREATE_NO_WINDOW}
    with tempfile.TemporaryDirectory(prefix="notebook-interoperability-") as tmp:
        dir=Path(tmp)
        store=dir/"fixture.p12"
        cp=str(cache/"json.jar")+os.pathsep+tmp
        subprocess.run([jdk/"javac.exe","-encoding","UTF-8","-d",dir,"-cp",cp,
                        src.parent/"src"/"Notes.java",src.parent/"src"/"Receiver.java",src/"PeerTest.java",src/"StoreTest.java"],check=True,**flags)
        subprocess.run([jdk/"java.exe","-ea","-cp",cp,"local.shouji.StoreTest"],check=True,**flags)
        subprocess.run([jdk/"keytool.exe","-genkeypair","-alias","fixture","-keyalg","EC","-groupname","secp256r1",
                        "-dname","CN=Temporary","-keystore",store,"-storepass","fixture-only","-validity","1"],check=True,**flags)
        ip="127.0.0.1"
        with socket.socket() as sock:
            sock.bind((ip,0))
            port=sock.getsockname()[1]
        process=subprocess.Popen([jdk/"java.exe","-cp",cp,"local.shouji.PeerTest",store,dir/"phone",str(port)],stdout=subprocess.PIPE,**flags)
        try:
            pin=process.stdout.readline().decode().strip()
            token=secrets.token_hex(32)
            for _ in range(50):
                try:
                    with Connection(ip,pin[:16],token,port) as peer:
                        assert peer.call("pair")["check"]=="123456"
                    break
                except ConnectionRefusedError:
                    time.sleep(.1)
            for p,t in (("0"*64,token),(pin,"1"*64)):
                try:
                    with Connection(ip,p,t,port) as peer:
                        peer.call("list")
                    raise AssertionError("accepted unauthorized connection")
                except PairError:
                    pass
            lib=Library(dir/"windows")
            k=lib.create(example("跨端🚀"))["id"]
            state={}
            def sync():
                with Connection(ip,pin,token,port) as peer:
                    return exchange(lib,peer,state,lambda:None)
            def call(op,**args):
                with Connection(ip,pin,token,port) as peer:
                    return peer.call(op,**args)
            assert sync()["sent"]==1 and sync()["sent"]==0
            remote=call("get",id=k,version=state[k][1])
            assert remote["title"]=="跨端🚀" and remote["messages"][0]["edit"]=="编辑稿"
            call("simulate",route="dialogue",args=dict(id=k,version=remote["version"],group="学习",links=["linked"],
                 title="手机追加",messages=[dict(role="assistant",text="读一遍\n\n**追加**")]))
            assert sync()["received"]==1
            row=lib.read(k)
            assert dialogue.decode(row["raw"])["messages"][1]["text"]=="读一遍\n\n**追加**"
            lib.trash(k,row["version"])
            assert sync()["sent"]==1
            remote=call("list")
            assert remote[k].startswith("!")
            call("simulate",route="recover",args={"id":k,"key":remote[k]})
            assert sync()["received"]==1 and lib.read(k)["raw"]==row["raw"]
            print("OK; pinned TLS, authorization, seed, no-op, mobile edit, delete and recovery")
        finally:
            process.terminate()
            process.wait(timeout=8)
        qr_flow(jdk,cache,src,dir,store,port,cp,flags)

if __name__=="__main__":
    test()
