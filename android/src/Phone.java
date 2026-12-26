package local.shouji;

import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import java.math.BigInteger;
import java.net.*;
import java.security.*;
import java.security.cert.X509Certificate;
import java.security.spec.ECGenParameterSpec;
import java.util.*;
import javax.net.ssl.SSLContext;
import org.json.*;

final class Phone implements Receiver.Events {
    private static final String ALIAS="paired-notebook-v1";
    private final SharedPreferences prefs;
    private final Notes notes;
    private final String kind;
    private String pin="", pending="", check="", error="";
    private long window,changed;
    private boolean visible;
    private Receiver receiver;
    private PairTicket ticket;
    private String fingerprint="";
    private boolean ready,pcConfirmed,syncedWhileScanning;

    Phone(Notes notes,SharedPreferences prefs,boolean tablet){
        this.notes=notes;this.prefs=prefs;kind=tablet?"tablet":"phone";
    }
    boolean paired(){return prefs.contains("approved");}
    private boolean enrolling(){return window>System.currentTimeMillis();}
    public synchronized boolean active(){return visible&&(paired()||enrolling());}
    synchronized void visible(boolean value){
        visible=value;
        if(!value){
            window=0;pending=check="";ticket=null;
            close();
        }else start();
    }
    private void close(){
        ready=false;
        if(receiver!=null){
            Receiver r=receiver;
            receiver=null;
            new Thread(r::close).start();
        }
    }

    private void start(){
        if(receiver!=null||!active())return;
        error="";
        final Receiver r=new Receiver(this);
        receiver=r;
        new Thread(()->{
            try{
                KeyStore store=KeyStore.getInstance("AndroidKeyStore");
                store.load(null);
                if(!store.containsAlias(ALIAS)){
                    KeyPairGenerator g=KeyPairGenerator.getInstance("EC","AndroidKeyStore");
                    g.initialize(new KeyGenParameterSpec.Builder(ALIAS,KeyProperties.PURPOSE_SIGN|KeyProperties.PURPOSE_VERIFY)
                        .setAlgorithmParameterSpec(new ECGenParameterSpec("secp256r1"))
                        .setCertificateSerialNumber(BigInteger.ONE)
                        .setCertificateNotAfter(new Date(System.currentTimeMillis()+20L*365*86400000))
                        // Conscrypt can sign a pre-hashed TLS transcript with the hardware key.
                        .setDigests(KeyProperties.DIGEST_NONE,KeyProperties.DIGEST_SHA256,KeyProperties.DIGEST_SHA384,KeyProperties.DIGEST_SHA512)
                        .build());
                    g.generateKeyPair();
                }
                X509Certificate cert=(X509Certificate)store.getCertificate(ALIAS);
                SSLContext tls=Receiver.tls((PrivateKey)store.getKey(ALIAS,null),cert);
                synchronized(Phone.this){
                    if(receiver!=r)return;
                    fingerprint=Receiver.digest(cert.getEncoded());
                    pin=fingerprint.substring(0,16).toUpperCase(Locale.US);
                }
                r.listen(tls,InetAddress.getByName("0.0.0.0"),48739,false);
            }catch(Exception e){
                synchronized(Phone.this){
                    if(receiver==r)error="无法打开接收服务，请检查本地网络权限或稍后重试。";
                }
            }finally{
                synchronized(Phone.this){if(receiver==r){receiver=null;ready=false;}}
            }
        },"notebook-receiver").start();
    }

    public synchronized void listening(Receiver r){
        if(receiver!=r)return;
        ready=true;
        if(ticket!=null)announce(ticket,fingerprint);
    }
    synchronized void scanned(String code){
        try{
            long now=System.currentTimeMillis();
            ticket=new PairTicket(code,now);
            pcConfirmed=false;
            syncedWhileScanning=false;
            window=Math.min(ticket.expires,now+45000);
            check=pending=error="";
            start();
            if(ready)announce(ticket,fingerprint);
        }catch(Exception bad){
            cancel();
            error="二维码无效或已过期，请在电脑上刷新。";
        }
    }
    private void cancel(){
        ticket=null;pcConfirmed=false;
        window=0;check=pending=error="";
        if(!paired())close();
    }
    private void announce(PairTicket t,String cert){
        new Thread(()->{
            try(DatagramSocket socket=new DatagramSocket()){
                byte[] bytes=t.hello(cert);
                DatagramPacket packet=new DatagramPacket(bytes,bytes.length,t.address,t.port);
                for(int n=0;n<36;n++){
                    synchronized(Phone.this){
                        if(ticket!=t||!active()||!pending.isEmpty())return;
                        if(!enrolling())break;
                    }
                    try{socket.send(packet);}catch(java.io.IOException temporarilyOffline){}
                    Thread.sleep(1250);
                }
            }catch(Exception ignored){}
            // Even without UDP keep the scanned ticket until expiry or cancellation.
            // The PC can request its signed hello via the hotspot's TLS connection.
        },"notebook-pair").start();
    }

    public synchronized JSONObject request(String op,String hash,JSONObject packet)throws Exception{
        if(!active())throw new SecurityException();
        if(op.equals("qrHello")){
            if(ticket==null||!enrolling()||!pending.isEmpty()||
                    !ticket.acceptsHello(fingerprint,packet.optString("proof","")))throw new SecurityException();
            return new JSONObject().put("qrHello",new String(ticket.hello(fingerprint),"US-ASCII"));
        }
        if(op.equals("confirm")){
            if(paired()&&hash.equals(prefs.getString("approved","")))return new JSONObject();
            if(!enrolling()||ticket==null||pending.isEmpty()||!pending.equals(hash)
                    ||!check.equals(packet.optString("check","")))throw new SecurityException();
            pcConfirmed=true;
            return new JSONObject();
        }
        if(op.equals("pair")){
            if(paired()||!enrolling()||!pending.isEmpty()&&!pending.equals(hash))throw new SecurityException();
            if(ticket!=null?!ticket.accepts(fingerprint,hash,packet.optString("proof","")):packet.has("proof"))
                throw new SecurityException();
            if(pending.isEmpty()){
                pending=hash;
                check=String.format(Locale.US,"%06d",new SecureRandom().nextInt(1000000));
                window=System.currentTimeMillis()+120000;
            }
            return new JSONObject().put("check",check).put("kind",kind);
        }
        if(!paired()||!MessageDigest.isEqual(hash.getBytes("UTF-8"),prefs.getString("approved","").getBytes("UTF-8")))
            throw new SecurityException();
        if(op.equals("reconnect")){
            // Both the existing approval and the fresh, locally scanned ticket must match.
            if(ticket==null||!enrolling()||!ticket.accepts(fingerprint,hash,packet.optString("proof","")))
                throw new SecurityException();
            cancel();
            return new JSONObject().put("reconnected",true);
        }
        if(op.equals("done")){
            JSONArray w=packet.getJSONArray("warnings");
            SharedPreferences.Editor edit=prefs.edit().putLong("last",System.currentTimeMillis())
                    .putInt("incoming",packet.getInt("sent")).putInt("outgoing",packet.getInt("received"));
            if(w.length()>0)edit.putString("warning","有同时修改的笔记。两端修改已保留，详情请看电脑端。");
            edit.apply();
            error="";
            JSONObject receipt=new JSONObject();
            // A sync can finish after expiry but before the next UI poll. Clear the
            // timeout in that case, but never send a receipt for an expired QR.
            if(ticket!=null){
                syncedWhileScanning=true;
                if(enrolling()&&packet.optBoolean("wantQr",false)){
                    receipt.put("qrHello",new String(ticket.hello(fingerprint),"US-ASCII"));
                }
            }
            return receipt;
        }
        JSONObject result=notes.wire(op,packet);
        if(op.equals("put"))changed++;
        return result;
    }

    private JSONArray addresses(){
        JSONArray result=new JSONArray();
        try{
            for(NetworkInterface iface:Collections.list(NetworkInterface.getNetworkInterfaces())){
                for(InetAddress addr:Collections.list(iface.getInetAddresses())){
                    if(addr instanceof Inet4Address&&addr.isSiteLocalAddress())result.put(addr.getHostAddress());
                }
            }
        }catch(Exception ignored){}
        return result;
    }

    synchronized JSONObject settings(String action,String value)throws Exception{
        switch(action){
            case "begin":
                if(paired())throw new IllegalStateException();
                ticket=null;error="";
                window=System.currentTimeMillis()+180000;
                pending=check="";
                start();break;
            case "allow":
                if(!enrolling()||pending.isEmpty()||!check.equals(value)||(ticket!=null&&!pcConfirmed))throw new SecurityException();
                if(!prefs.edit().putString("approved",pending).commit())throw new java.io.IOException();
                pending=check="";window=0;ticket=null;break;
            case "cancel":cancel();break;
            case "forget":
                if(!prefs.edit().clear().commit())throw new java.io.IOException();
                cancel();break;
            case "listen":start();break;
            case "dismiss":prefs.edit().remove("warning").apply();break;
            case "state":case "details":break;
            default:throw new IllegalArgumentException();
        }
        if(window!=0&&!enrolling()){
            boolean waitingForPC=ticket!=null&&pending.isEmpty();
            cancel();
            if(!paired())error=waitingForPC?"未收到电脑确认。换网后请刷新二维码再扫，也可在两端选择「手动配对」。":"配对已超时，请重新开始。";
            else if(!syncedWhileScanning)error="未收到电脑确认，原配对仍保留。请在电脑上点「立即同步」，并核对下方地址。";
        }
        JSONObject status=new JSONObject().put("paired",paired()).put("listening",ready)
                .put("syncedWhileScanning",ticket!=null&&paired()&&syncedWhileScanning)
                .put("pcConfirmed",ticket!=null&&pcConfirmed)
                .put("qr",ticket!=null).put("enrolling",enrolling()).put("code",enrolling()&&ready&&ticket==null?pin:"")
                .put("check",enrolling()?check:"").put("last",prefs.getLong("last",0))
                .put("warning",prefs.getString("warning","")).put("error",error).put("changed",changed)
                .put("incoming",prefs.getInt("incoming",0)).put("outgoing",prefs.getInt("outgoing",0));
        if(!action.equals("state"))status.put("addresses",addresses());
        return status;
    }
}
