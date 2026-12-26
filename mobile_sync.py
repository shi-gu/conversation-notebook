"""Outgoing TLS sync. Only an explicit QR invitation opens a temporary UDP inbox."""
import ctypes
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import socket
import ssl
import struct
import subprocess
import threading
import time
from pathlib import Path

import dialogue
from library import Conflict, _publish

PORT = 48739
QR_SYNC_INTERVAL = 6
PAIR_DELAYS = (0, .5, 1.25)
LIMIT = 24 * 1024 * 1024
ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}")
PRIVATE = tuple(map(ipaddress.ip_network, ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def valid_host(host):
    try:
        addr = ipaddress.IPv4Address(host)
        return any(addr in n for n in PRIVATE)
    except ValueError:
        return False


def pin_matches(cert, pin):
    return len(pin) in (16,64) and hmac.compare_digest(sha(cert)[:len(pin)],pin)


def _raw(item):
    messages = item["messages"]
    for m in messages:
        if (not isinstance(m,dict) or m.get("role") not in dialogue.LABELS or
            "hidden" in m and not isinstance(m["hidden"],bool) or
            "edit" in m and (not isinstance(m["edit"],str) or not m["edit"].strip()) or
            "source" in m and not isinstance(m["source"],str)):
            raise ValueError("bad message")
    return dialogue.encode(item["title"],item["group"],messages,item["links"])


def _note(row):
    entry = dialogue.decode(row["raw"])
    for m in entry["messages"]:
        # Save an unedited display value even for existing edits, for offline reset.
        m["display"] = dialogue.present(m["role"],m["text"])
        if m["display"] == m["text"]:
            m.pop("display")
    return dict(entry,updated=row["updated"])


def _version(row):
    return sha(row["raw"].encode()) if row else "!"


def _install(lib,k,old,raw):
    with lib.transaction:
        if old:
            if raw is None:
                lib.trash(k,old["version"])
            else:
                lib.update(k,raw,old["version"])
        elif raw is not None:
            # A previous copy can be in the recycle bin. Retain its history.
            prior = next((t for t in lib.trashed() if t["id"]==k),None)
            if prior:
                lib.recover(k,prior["key"])
                lib.update(k,raw,lib.read(k)["version"])
            else:
                lib.import_new(k,raw)


def exchange(lib,peer,base,checkpoint,device_name="手机"):
    """Compare independent revisions to the last acknowledged pair, not wall clocks."""
    remote = peer.call("list")
    with lib.transaction:
        local = {r["id"]:r for r in lib.list_notes() if dialogue.decode(r["raw"]) is not None}
        trash = {r["id"] for r in lib.trashed()}
    pushes = pulls = 0
    warnings = []
    keys = sorted(set(remote) | set(local) | set(base))
    if not all(ID.fullmatch(k) for k in keys):
        raise ValueError("未知的笔记编号")
    for k in keys:
        row = local.get(k)
        prior = base.get(k)
        left = _version(row) if row or k in trash else None
        right = remote.get(k)
        if prior == [left,right]:
            continue
        if not (row or (right and not right.startswith("!"))):
            if prior and left and right:
                base[k]=[left,right]
                checkpoint()
            continue
        # Do not infer a deletion from an empty phone or a missing folder.
        send = bool(row) and not right
        receive = bool(right) and left is None
        if left and right:
            send = bool(prior and prior[1] == right)
            receive = bool(prior and prior[0] == left)
        other = None
        if right and not right.startswith("!") and not send:
            other = _raw(peer.call("get",id=k,version=right))
        if not send and not receive:
            # Also handles an interrupted transfer whose final ACK never arrived.
            if row and other and row["raw"] != other:
                alt = dialogue.decode(other)
                name = alt["title"]+f"（{device_name}冲突副本）"
                alt["title"] = name
                copy_raw = _raw(alt)
                key = sha((k+"\n"+copy_raw).encode())[:32]
                with lib.transaction:
                    try:
                        if lib.read(key)["raw"]!=copy_raw:
                            raise Conflict()
                    except FileNotFoundError:
                        lib.import_new(key,copy_raw)
                warnings.append(name)
                pulls += 1
                send = True
            elif row and not other:
                warnings.append(dialogue.decode(row["raw"])["title"]+"（保留了电脑修改）")
                send = True
            elif other and not row:
                warnings.append(dialogue.decode(other)["title"]+f"（保留了{device_name}修改）")
                receive = True
        if send:
            result=peer.call("put",id=k,version=right,note=_note(row) if row else None)
            right=result["version"]
            pushes+=1
        elif receive:
            _install(lib,k,row,other)
            left=sha(other.encode()) if other else "!"
            pulls+=1
        base[k]=[left,right]
        checkpoint()
    return dict(sent=pushes,received=pulls,warnings=warnings)


class PairError(Exception):
    pass


def _read(s,n):
    data=bytearray()
    while len(data)<n:
        part=s.recv(min(n-len(data),65536))
        if not part:
            raise ConnectionError()
        data.extend(part)
    return bytes(data)


def _tls_socket(host,port):
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    # Android uses a local key. Pairing verifies the certificate at the application layer.
    ctx.check_hostname=False
    ctx.verify_mode=ssl.CERT_NONE
    with socket.create_connection((host,port),timeout=3) as sock:
        return ctx.wrap_socket(sock)


def _frame(sock,raw,limit):
    sock.sendall(struct.pack(">I",len(raw))+raw)
    size,=struct.unpack(">I",_read(sock,4))
    if not 0<size<=limit:
        raise ValueError("invalid frame")
    return json.loads(_read(sock,size))


def _retry_transport(exc,attempt):
    if attempt+1>=len(PAIR_DELAYS) or isinstance(exc,PermissionError):
        return False
    return not isinstance(exc,ssl.SSLError) or isinstance(exc,ssl.SSLEOFError)


def hotspot_hello(ticket):
    # Only after a user explicitly selects their phone's hotspot. Ask just the
    # selected interface's gateway. No pairing token or note goes on this socket.
    for attempt,delay in enumerate(PAIR_DELAYS):
        if delay:time.sleep(delay)
        if ticket.closed or time.monotonic()>=ticket.deadline:
            raise PairError("请刷新二维码。")
        address=next((gw for _,gw,local in routes() if local==ticket.address),None)
        if not address or not valid_host(address):
            raise PairError("网络已改变，请刷新二维码再扫。")
        try:
            return _hotspot_reply(ticket,address)
        except OSError as exc:
            if not _retry_transport(exc,attempt):raise


def _hotspot_reply(ticket,address):
    with _tls_socket(address,PORT) as sock:
        pin=sha(sock.getpeercert(binary_form=True))
        if ticket.closed or time.monotonic()>=ticket.deadline:
            raise PairError("请刷新二维码。")
        request=dict(protocol=1,op="qrHello",proof=ticket.proof("hello:"+pin))
        reply=_frame(sock,json.dumps(request).encode(),2048)
        if "error" in reply:
            raise PairError("请用提供热点的手机扫描当前二维码。")
        hello=reply["result"]["qrHello"].encode("ascii")
        if ticket.verified_pin(hello)!=pin:
            raise PairError("手机扫描的二维码与当前二维码不一致。")
        return hello,address


class Connection:
    """Short fingerprint verified in person on first pair; pin the full cert thereafter."""
    def __init__(self,host,pin,token,port=PORT):
        self.host,self.pin,self.token,self.port=host,pin,token,port

    def __enter__(self):
        self.s=_tls_socket(self.host,self.port)
        self.s.settimeout(18)
        cert=self.s.getpeercert(binary_form=True)
        if not pin_matches(cert,self.pin):
            self.s.close()
            raise PairError("设备身份不符，未发送笔记。请检查地址或重新扫码。")
        self.pin=sha(cert)
        return self

    def __exit__(self,*args):
        self.s.close()

    def call(self,op,**kwargs):
        raw=json.dumps(dict(protocol=1,token=self.token,op=op,**kwargs),
                       ensure_ascii=False,separators=(",",":")).encode()
        if len(raw)>LIMIT:
            raise PairError("单篇过大，本次未同步。请缩小至 24 MB 以内。")
        if op in ("pair","reconnect"):
            # Both operations use a dedicated, single-request connection.
            self.s.settimeout(4)
        reply=_frame(self.s,raw,LIMIT)
        if reply.get("error")=="conflict":
            raise Conflict()
        if reply.get("error")=="denied":
            raise PairError("设备尚未确认，或配对已经解除。请检查设备的配对状态。")
        if "result" not in reply:
            raise PairError("设备未能保存，请检查剩余空间和单篇大小。")
        return reply["result"]


def _vault(raw,seal):
    # Only the Windows logon that paired this notebook can read its pairing state.
    from ctypes import wintypes as w
    class Blob(ctypes.Structure):
        _fields_=[("length",w.DWORD),("data",ctypes.c_void_p)]
    buf=ctypes.create_string_buffer(raw)
    inp,out=Blob(len(raw),ctypes.addressof(buf)),Blob()
    dpapi=ctypes.windll.crypt32
    fn=dpapi.CryptProtectData if seal else dpapi.CryptUnprotectData
    if not fn(ctypes.byref(inp),None,None,None,None,1,ctypes.byref(out)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(out.data,out.length)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(out.data))


def routes():
    raw=subprocess.check_output([str(Path(os.environ["SystemRoot"])/"System32"/"route.exe"),"print","-4"],timeout=5,
                                creationflags=subprocess.CREATE_NO_WINDOW)
    defaults=[]
    for line in raw.decode("ascii","ignore").splitlines():
        cols=line.split()
        if (len(cols)==5 and cols[:2]==["0.0.0.0","0.0.0.0"] and
                valid_host(cols[2]) and valid_host(cols[3]) and cols[-1].isdecimal()):
            defaults.append((int(cols[-1]),cols[2],cols[3]))
    if not defaults:
        raise PairError("没有找到热点或局域网。请检查网络，或手动填写设备地址。")
    return sorted(defaults)


def gateway():
    return routes()[0][1]


class Invitation:
    """A fresh 3-minute capability shown only to the requesting local UI."""
    def __init__(self,address):
        self.id=secrets.token_hex(12)
        self.key=secrets.token_hex(32)
        self.deadline=time.monotonic()+180
        self.expires=int(time.time())+180
        # The same signed hello can arrive through an already authenticated sync.
        self.sync_reply=None
        self.hotspot=False
        self.closed=False
        self.sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        try:
            if hasattr(socket,"SO_EXCLUSIVEADDRUSE"):
                self.sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            self.sock.bind((address,0))
            self.sock.settimeout(.5)
            self.address,self.port=self.sock.getsockname()
        except Exception:
            self.close()
            raise

    def close(self):
        self.closed=True
        self.sock.close()

    def payload(self):
        return f"DNOTE1|{self.address}|{self.port}|{self.expires}|{self.key}"

    def proof(self,context):
        return hmac.new(self.key.encode("ascii"),context.encode("ascii"),"sha256").hexdigest()

    def verified_pin(self,data):
        match=re.fullmatch(rb"DNOTE1\|([a-f0-9]{64})\|([a-f0-9]{64})",data)
        if not match or self.deadline<=time.monotonic():
            return None
        pin=match[1].decode("ascii")
        if hmac.compare_digest(match[2],self.proof("phone:"+pin).encode("ascii")):
            return pin
        return None


class MobileSync:
    """One library, one serialized writer, independent trust and revisions per device."""
    def __init__(self,lib,root_id):
        self.lib=lib
        self.lock=threading.RLock()
        self.wake=threading.Event()
        self.stopped=False
        self.thread=None
        self.file=Path(os.environ.get("LOCALAPPDATA",str(lib.root)))/"ConversationNotebook"/"Pairing"/(root_id+".bin")
        self.devices={}
        self.reports={}
        self.due={}
        self.queue={}
        self.active_id=None
        self.invitation=None
        self.changed=0
        self.report=""
        self.blocked=False
        self.manual=False
        if self.file.is_file():
            try:
                raw=json.loads(_vault(self.file.read_bytes(),False))
                if "pin" in raw:
                    # Read v1 as-is. Its token and *every* revision pair stay intact.
                    records={secrets.token_hex(12):dict(raw,name="手机")}
                elif raw["schema"]==2:
                    records=raw["devices"]
                else:
                    raise ValueError()
                pins=set()
                for key,c in records.items():
                    if (not re.fullmatch(r"[a-f0-9]{24}",key) or not c["name"] or
                            not re.fullmatch(r"[a-f0-9]{64}",c["pin"]) or c["pin"] in pins or
                            not re.fullmatch(r"[a-f0-9]{64}",c["token"]) or not isinstance(c["base"],dict)
                            or (c["host"] and not valid_host(c["host"])) or
                            c.get("check") and not isinstance(c["expires"],(float,int))):
                        raise ValueError()
                    pins.add(c["pin"])
                if sum(bool(c.get("check")) for c in records.values())>1:
                    raise ValueError()
            except (ValueError,TypeError,KeyError,OSError,AttributeError):
                self.blocked=True
                self.report="无法读取原配对信息，已暂停同步以保护原配对。请用原 Windows 用户打开手记。"
                return
            self.devices=records
            self.request_sync()

    @property
    def busy(self):
        return self.active_id is not None

    @property
    def config(self):
        """Compatibility for callers with exactly one device."""
        with self.lock:
            return next(iter(self.devices.values())) if len(self.devices)==1 else {}

    def pending(self):
        return next((k for k,c in self.devices.items() if c.get("check")),None)

    def save(self):
        # Always publish the complete snapshot under self.lock, including other devices.
        if self.blocked:
            raise PairError(self.report)
        if not self.devices:
            self.file.unlink(missing_ok=True)
            return
        self.file.parent.mkdir(parents=True,exist_ok=True)
        raw=json.dumps(dict(schema=2,devices=self.devices),ensure_ascii=False).encode()
        _publish(self.file,_vault(raw,True))

    def commit(self,key,value):
        # Replace a single record atomically. Never discard a working peer on a failed write.
        before=self.devices.copy()
        if value is None:
            self.devices.pop(key)
        else:
            self.devices[key]=value
        try:
            self.save()
        except OSError as exc:
            self.devices=before
            raise PairError("无法保存同步进度，请检查本机可用空间与目录权限。") from exc

    def status(self):
        with self.lock:
            pending=self.pending()
            devices=[]
            for key,c in self.devices.items():
                if key==pending:continue
                devices.append(dict(id=key,name=c["name"],host=c["host"],address=c.get("address",""),
                    busy=key==self.active_id,queued=key in self.queue,last=c.get("last",0),
                    message=self.reports.get(key,"等待同步"),warnings=c.get("warnings",[])))
            c=self.devices.get(pending,{})
            first=devices[0] if devices else {}
            message=self.reports.get(pending,"等待设备确认") if pending else self.report
            return dict(devices=devices,paired=bool(devices),pendingId=pending or "",name=c.get("name",""),
                    host=c.get("host",first.get("host","")),address=c.get("address",first.get("address","")),
                    message=message or first.get("message","未配对"),notice=self.report,
                    last=first.get("last",0),busy=self.busy,blocked=self.blocked,
                    qrAvailable=not self.blocked,qrId=self.invitation.id if self.invitation else "",
                    hotspotBusy=bool(self.invitation and (self.invitation.hotspot or self.invitation.closed)),
                    confirmPC=bool(c.get("confirmPC")),expired=bool(c and time.time()>c["expires"]),
                    warnings=[w for d in devices for w in d["warnings"]],changed=self.changed,
                    check=c.get("check",""),canForget=bool(self.devices))

    def stop(self):
        with self.lock:
            self.stopped=True
            self.cancel_invitation()
            self.wake.set()

    def cancel_invitation(self):
        if self.invitation:
            self.invitation.close()
            self.invitation=None

    def available(self):
        if self.pending() or self.manual or self.stopped:
            raise PairError("请先完成或取消正在进行的配对。")

    def find_pin(self,pin):
        return next((k for k,c in self.devices.items() if c["pin"]==pin),None)

    def enroll(self,address,host,pin,token,reply,qr):
        check=reply.get("check")
        if not isinstance(check,str) or not re.fullmatch(r"[0-9]{6}",check):
            raise PairError("未收到有效的核对码。")
        if self.find_pin(pin):
            raise PairError("这台设备已在列表中，请使用扫码重连。")
        kind="平板" if reply.get("kind")=="tablet" else "手机"
        name=kind
        names={c["name"] for c in self.devices.values()}
        n=1
        while name in names:
            n+=1
            name=f"{kind} {n}"
        key=secrets.token_hex(12)
        self.commit(key,dict(host=host,address=address,pin=pin,name=name,token=token,
                             base={},check=check,confirmPC=qr,expires=time.time()+120))
        self.report=""
        self.reports[key]="请核对两端的 6 位数字。"
        if not qr:self.request_sync(key)

    def invite(self,local,refresh=False):
        self.available()
        self.cancel_invitation()
        try:
            choices=list(dict.fromkeys(row[2] for row in routes()))
            if local and local not in choices:
                if not refresh:
                    raise PairError("网络已改变，请重新生成二维码。")
                # After a network switch, refresh on the new preferred interface.
                local=""
            ticket=Invitation(local or choices[0])
        except (OSError,subprocess.SubprocessError) as exc:
            raise PairError("无法打开临时连接入口。请检查网络，或使用手动方式。") from exc
        self.invitation=ticket
        self.report="等待设备扫码"
        if self.devices:
            # Only wake the existing sync loop. Do not look for other LAN devices.
            soon=time.monotonic()+QR_SYNC_INTERVAL
            for key in self.devices:
                self.due[key]=min(self.due.get(key,soon),soon)
            self.wake.set()
        threading.Thread(target=self.await_phone,args=(ticket,),daemon=True).start()
        return dict(self.status(),qr=ticket.payload(),interfaces=choices,local=ticket.address,expires=ticket.expires)

    def pair_request(self,address,pin,token,*,ticket=None,key=None):
        # Android can repeat a pending pair only with the original token. Do not
        # replay a reconnect after sending it: it consumes the scanned ticket.
        op="reconnect" if key else "pair"
        params={}
        if ticket:
            params["proof"]=ticket.proof("pc:"+pin+":"+sha(token.encode("ascii")))

        def check_current():
            with self.lock:
                if self.stopped:raise PairError("服务已退出。")
                if ticket and (self.invitation is not ticket or time.monotonic()>=ticket.deadline):
                    raise PairError("二维码已取消或过期，请重新显示二维码。")
                if key and self.devices.get(key,{}).get("token")!=token:
                    raise PairError("配对已更改，请重新扫码。")

        for attempt,delay in enumerate(PAIR_DELAYS):
            if delay:time.sleep(delay)
            check_current()
            sent=False
            try:
                with Connection(address,pin,token) as link:
                    check_current()
                    if ticket is None:
                        # Once verified, use the full identity even if the response is lost.
                        pin=link.pin
                        with self.lock:
                            if self.find_pin(pin):
                                raise PairError("设备已配对，请直接扫码重连或修改地址。")
                    sent=True
                    return pin,link.call(op,**params)
            except OSError as exc:
                if (sent and key) or not _retry_transport(exc,attempt):
                    raise
                if ticket:
                    with self.lock:
                        if self.invitation is ticket:
                            self.report="已收到扫码回信，正在重试连接设备…"

    def await_phone(self,ticket):
        message="二维码已过期。请重新显示二维码，或使用手动配对。"
        if self.devices:
            message="二维码已过期，未收到匹配的扫码确认。已配对设备可直接点「立即同步」。"
        try:
            while not self.stopped and time.monotonic()<ticket.deadline:
                with self.lock:
                    if self.invitation is not ticket:return
                    fallback=ticket.sync_reply
                    hotspot=ticket.hotspot
                if fallback:
                    data,address=fallback
                elif hotspot:
                    try:
                        data,address=hotspot_hello(ticket)
                    except (OSError,subprocess.SubprocessError,PairError,KeyError,TypeError,ValueError,AttributeError):
                        with self.lock:
                            if self.invitation is not ticket:return
                            ticket.hotspot=False
                            self.report="未能通过热点核对。请确认电脑连的是本手机热点，手机已扫当前码并停留在前台。也可手动配对。"
                        continue
                else:
                    try:
                        data,(address,_)=ticket.sock.recvfrom(512)
                    except socket.timeout:
                        continue
                    except OSError:
                        break
                pin=ticket.verified_pin(data)
                if not pin or not valid_host(address):continue
                ticket.close()
                with self.lock:
                    if self.invitation is not ticket:return
                    self.report="正在核对设备身份…"
                    key=self.find_pin(pin)
                    if fallback and not key:raise PairError()
                    token=self.devices[key]["token"] if key else secrets.token_hex(32)
                _,reply=self.pair_request(address,pin,token,ticket=ticket,key=key)
                if not fallback:
                    try:
                        automatic=address==gateway()
                    except (PairError,OSError,subprocess.SubprocessError):
                        automatic=False
                    host="" if automatic else address
                with self.lock:
                    if self.stopped or self.invitation is not ticket or time.monotonic()>=ticket.deadline:
                        return
                    if key:
                        # A matching UDP announcement alone must never change the saved route.
                        c=self.devices.get(key)
                        if not c or c["token"]!=token or reply.get("reconnected") is not True:
                            raise PairError()
                        if fallback:
                            # The saved route has already completed a full sync. Keep its mode.
                            self.report=c["name"]+"已通过原配对重连并同步。"
                        else:
                            self.commit(key,dict(c,host=host,address=address))
                            self.report=c["name"]+"已重连，已请求同步。"
                            self.request_sync(key,priority=True)
                    else:
                        self.enroll(address,host,pin,token,reply,True)
                    self.invitation=None
                return
        except OSError:
            message="已收到扫码回信，但电脑未能连上设备。请保持手记在前台，确认两端网络可互访。"
        except (PairError,KeyError,TypeError,ValueError,AttributeError):
            message="连接未完成，原配对已保留。请检查两端版本和网络后重新扫码。"
        finally:
            ticket.close()
            with self.lock:
                if self.invitation is ticket:
                    self.invitation=None
                    self.report=message

    def pair_manual(self,host,code):
        code=re.sub(r"[\s-]","",code).lower()
        if not re.fullmatch(r"[a-f0-9]{16}",code):
            raise PairError("请填写设备显示的 16 位配对码。")
        with self.lock:
            self.available()
            self.cancel_invitation()
            self.manual=True
            self.report=""
        try:
            address=host or gateway()
            token=secrets.token_hex(32)
            pin,reply=self.pair_request(address,code,token)
            with self.lock:
                if self.stopped:raise PairError("服务已退出。")
                self.enroll(address,host,pin,token,reply,False)
                return self.status()
        except (OSError,subprocess.SubprocessError) as exc:
            raise PairError("未能连上设备。请将「手动配对」留在前台，核对地址。若设备已显示核对数字，请在设备取消后重新配对。") from exc
        finally:
            with self.lock:
                self.manual=False

    def command(self,data):
        action=data.get("action")
        if action=="status":
            return self.status()
        if self.blocked:raise PairError(self.report)
        host=data.get("host","").strip()
        if action in ("pair","now") and host and not valid_host(host):
            raise PairError("请填写设备显示的局域网 IPv4 地址，仅热点提供者可留空。")
        if action=="pair":
            return self.pair_manual(host,data.get("code",""))
        with self.lock:
            if action=="hotspot":
                ticket=self.invitation
                if not ticket or ticket.id!=data.get("qrId") or time.monotonic()>=ticket.deadline:
                    raise PairError("请刷新二维码，用提供热点的手机重新扫码。")
                if not ticket.closed:
                    ticket.hotspot=True
                    self.report="正在通过手机热点核对扫码回信…"
                return self.status()
            if action=="cancelQR":
                if self.invitation and self.invitation.id==data.get("qrId"):
                    self.cancel_invitation()
                    self.report=""
                return self.status()
            if action=="qr":
                return self.invite(data.get("local",""),data.get("refresh") is True)
            if action=="all":
                self.request_sync()
                return self.status()
            key=data.get("id")
            if key is None and len(self.devices)==1:
                key=next(iter(self.devices))
            if not key or key not in self.devices:
                raise PairError("请选择一台已配对的设备。")
            c=self.devices[key]
            if action=="forget":
                if key==self.active_id and not c.get("check"):
                    raise PairError("这台设备正在同步，请稍后再解除配对。")
                self.commit(key,None)
                self.due.pop(key,None)
                self.queue.pop(key,None)
                self.reports.pop(key,None)
                self.report="已取消本次配对。" if c.get("check") else "已解除与「"+c["name"]+"」的配对，笔记仍保留。"
            elif action=="confirmPC":
                if not c.get("confirmPC") or c["expires"]<time.time() or c["check"]!=data.get("check"):
                    raise PairError("配对已变化或过期，请取消后重试。")
                self.commit(key,dict(c,confirmPC=False,notifyPC=True))
                self.reports[key]="等待设备确认。"
                self.request_sync(key,priority=True)
            elif c.get("check"):
                raise PairError("请先完成或取消这台设备的配对。")
            elif action=="now":
                if "host" in data:
                    if key==self.active_id:raise PairError("同步中，请稍后再修改地址。")
                    self.commit(key,dict(c,host=host))
                self.request_sync(key,priority=True)
            elif action=="dismiss":
                self.commit(key,dict(c,warnings=[]))
            elif action=="rename":
                name=data.get("name","").strip()
                if not 1<=len(name)<=24 or not name.isprintable():
                    raise PairError("设备名请使用 1 至 24 个可见字符。")
                if any(k!=key and v["name"]==name for k,v in self.devices.items()):
                    raise PairError("已有同名设备，请换个名字。")
                self.commit(key,dict(c,name=name))
                self.report=""
            else:
                raise PairError("未知同步操作。")
            return self.status()

    def request_sync(self,key=None,*,priority=False):
        """Target a device, or wake every peer on a local save. Coalesce duplicate requests."""
        with self.lock:
            if self.stopped:return
            for k in ([key] if key else self.devices):
                if k in self.devices and not self.devices[k].get("confirmPC"):
                    self.queue[k]=None
            if not self.queue:return
            if priority and key in self.queue:
                self.queue={key:None,**self.queue}
            self.wake.set()
            if not self.thread:
                self.thread=threading.Thread(target=self.loop,daemon=True)
                self.thread.start()

    def loop(self):
        while True:
            with self.lock:
                if self.stopped:return
                # External wake-ups also work for older callers that only set the event.
                force=self.wake.is_set() and not self.queue and not self.invitation
                self.wake.clear()
                now=time.monotonic()
                timeout=20
                for key,c in self.devices.items():
                    if c.get("confirmPC") or c.get("check") and time.time()>c["expires"]:
                        self.queue.pop(key,None)
                        continue
                    remaining=self.due.get(key,0)-now
                    if force or remaining<=0:self.queue[key]=None
                    else:timeout=min(timeout,remaining)
                key=next(iter(self.queue),None)
                if key:
                    self.queue.pop(key)
                    self.active_id=key
                    c=self.devices[key]
            if not key:
                self.wake.wait(timeout)
                continue
            try:
                message=self.sync_one(key,c)
            except PairError as exc:
                message=str(exc)
            except Conflict:
                message="同步期间有新修改，稍后自动重试。"
            except (OSError,subprocess.SubprocessError):
                message="暂未连接，稍后自动重试。"
            except Exception:
                message="同步未完成，请检查笔记格式、存储空间及配对状态。"
            with self.lock:
                self.active_id=None
                if key in self.devices:
                    self.reports[key]=message
                    interval=QR_SYNC_INTERVAL if self.invitation else 20
                    self.due[key]=time.monotonic()+(3 if self.devices[key].get("check") else interval)

    def sync_one(self,key,c):
        # Do network I/O outside the lock. Update the current record, never the stale snapshot.
        address=c["address"] if c.get("check") else (c["host"] or gateway())
        with Connection(address,c["pin"],c["token"]) as peer:
            if c.get("notifyPC"):
                peer.call("confirm",check=c["check"])
                with self.lock:
                    if key not in self.devices or self.stopped:return ""
                    self.commit(key,dict(self.devices[key],notifyPC=False))
                    self.request_sync(key,priority=True)
                return "等待设备确认。"
            if c.get("check"):
                try:
                    peer.call("list")
                except PairError:
                    return "请在设备上核对 6 位数字并允许配对。"
                with self.lock:
                    if self.stopped or key not in self.devices or time.time()>c["expires"]:return ""
                    approved=dict(self.devices[key])
                    for flag in ("check","expires","confirmPC","notifyPC"):
                        approved.pop(flag,None)
                    self.commit(key,approved)
                    self.report=approved["name"]+"已配对。"
            tracked=c["base"].copy()

            def checkpoint():
                with self.lock:
                    if self.stopped or key not in self.devices:raise ConnectionError()
                    self.commit(key,dict(self.devices[key],base=tracked.copy()))

            result=exchange(self.lib,peer,tracked,checkpoint,c["name"])
            with self.lock:
                if self.stopped:return ""
                if result["received"]:
                    self.changed+=1
                    # Relay only to other devices. A conflict copy is new to the sender too.
                    for other,record in self.devices.items():
                        if other!=key and not record.get("check"):self.request_sync(other)
                if result["warnings"]:
                    self.request_sync(key)
                    current=self.devices[key]
                    warnings=(current.get("warnings",[])+result["warnings"])[-20:]
                    self.commit(key,dict(current,warnings=warnings))
                ticket=self.invitation
            if ticket:result["wantQr"]=True
            receipt=peer.call("done",**result)
            with self.lock:
                if self.stopped:return ""
                current=self.devices[key]
                if current["host"]==c["host"]:
                    current=dict(current,address=address)
                self.commit(key,dict(current,last=int(time.time()*1000)))
                if ticket and self.invitation is ticket and not ticket.sync_reply:
                    hello=receipt.get("qrHello") if isinstance(receipt,dict) else None
                    if isinstance(hello,str) and len(hello)<=160 and hello.isascii():
                        raw=hello.encode("ascii")
                        if ticket.verified_pin(raw)==current["pin"] and current["host"]==c["host"]:
                            ticket.sync_reply=(raw,address)
            message="已同步"
            if result["received"] or result["sent"]:
                message+=" · 发出 %d 篇，收到 %d 篇"%(result["sent"],result["received"])
            return message
