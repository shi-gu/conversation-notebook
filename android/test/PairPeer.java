package local.shouji;

import android.content.SharedPreferences;
import java.io.*;
import java.lang.reflect.*;
import java.net.*;
import java.security.*;
import java.security.cert.X509Certificate;
import java.util.*;
import org.json.JSONObject;

/** JVM test only. Stand in for the Android keystore, preferences, camera and LAN. */
public final class PairPeer {
    private static void field(Phone p,String name,Object value)throws Exception{
        Field f=Phone.class.getDeclaredField(name);
        f.setAccessible(true);
        f.set(p,value);
    }
    private static SharedPreferences memory(){
        Map<String,Object> map=new HashMap<>();
        return (SharedPreferences)java.lang.reflect.Proxy.newProxyInstance(PairPeer.class.getClassLoader(),
            new Class[]{SharedPreferences.class},(proxy,method,args)->{
                switch(method.getName()){
                    case "contains":return map.containsKey(args[0]);
                    case "getString":case "getLong":case "getInt":return map.getOrDefault(args[0],args[1]);
                    case "edit":return java.lang.reflect.Proxy.newProxyInstance(PairPeer.class.getClassLoader(),
                        new Class[]{SharedPreferences.Editor.class},(e,m,a)->{
                            if(m.getName().equals("commit"))return true;
                            if(m.getName().equals("apply"))return null;
                            map.put((String)a[0],a[1]);
                            return e;
                        });
                    default:throw new AssertionError(method.getName());
                }
            });
    }
    public static void main(String[] args)throws Exception{
        KeyStore store=KeyStore.getInstance("PKCS12");
        char[] pass="fixture-only".toCharArray();
        try(InputStream f=new FileInputStream(args[0])){store.load(f,pass);}
        X509Certificate cert=(X509Certificate)store.getCertificate("fixture");
        String pin=Receiver.digest(cert.getEncoded());
        boolean hotspot=args.length>3&&"hotspot".equals(args[3]);
        Phone phone=new Phone(new Notes(new File(args[1])),memory(),!hotspot);
        Receiver peer=new Receiver(phone);
        BufferedReader input=new BufferedReader(new InputStreamReader(System.in));
        String payload=input.readLine();
        // Parse a private test address but deliver only to the test's loopback socket.
        PairTicket ticket=new PairTicket(payload,System.currentTimeMillis());
        field(phone,"ticket",ticket);
        field(phone,"visible",true);
        field(phone,"fingerprint",pin);
        field(phone,"window",ticket.expires);
        int port=Integer.parseInt(args[2]);
        javax.net.ssl.SSLContext tls=Receiver.tls((PrivateKey)store.getKey("fixture",pass),cert);
        Thread t=new Thread(()->{
            try{peer.listen(tls,InetAddress.getByName("127.0.0.1"),port,true);}
            catch(Exception ex){throw new RuntimeException(ex);}
        });
        t.setDaemon(true);
        t.start();
        try(DatagramSocket udp=new DatagramSocket()){
            byte[] packet=ticket.hello(pin);
            long deadline=System.currentTimeMillis()+12000;
            if(hotspot){
                while(!started(peer)&&System.currentTimeMillis()<deadline)Thread.sleep(20);
                System.out.println("HOTSPOT_READY");
            }
            while(System.currentTimeMillis()<deadline){
                JSONObject s=phone.settings("state","");
                if(!s.getString("check").isEmpty()){
                    try{phone.settings("allow",s.getString("check"));throw new AssertionError("premature phone acceptance");}
                    catch(SecurityException correct){}
                    System.out.println("NEED_PC:"+s.getString("check"));
                    break;
                }
                if(!hotspot&&started(peer))udp.send(new DatagramPacket(packet,packet.length,InetAddress.getByName("127.0.0.1"),ticket.port));
                Thread.sleep(100);
            }
            while(System.currentTimeMillis()<deadline){
                JSONObject s=phone.settings("state","");
                if(s.getBoolean("pcConfirmed")){
                    System.out.println("NEED_PHONE");
                    if(!"Y".equals(input.readLine()))throw new AssertionError();
                    phone.settings("allow",s.getString("check"));
                    System.out.println("ALLOWED");
                    break;
                }
                Thread.sleep(50);
            }
            while(System.currentTimeMillis()<deadline){
                JSONObject s=phone.settings("state","");
                if(s.getLong("last")>0&&s.getInt("incoming")== (hotspot?3:1)){
                    System.out.println("SYNCED");
                    if(hotspot)return;
                    long last=s.getLong("last");
                    // Pre-set a receiver with ready=false: manual UDP delivery stays on loopback.
                    field(phone,"receiver",peer);
                    payload=input.readLine();
                    phone.scanned(payload);
                    if(!phone.settings("state","").getBoolean("qr"))throw new AssertionError();
                    phone.settings("cancel","");
                    if(!phone.paired()||!phone.active())throw new AssertionError("cancel revoked device");
                    phone.scanned(payload);
                    ticket=new PairTicket(payload,System.currentTimeMillis());
                    packet=ticket.hello(pin);
                    System.out.println("READY_AGAIN");
                    if(!"Y".equals(input.readLine()))throw new AssertionError();
                    deadline=System.currentTimeMillis()+10000;
                    while(System.currentTimeMillis()<deadline){
                        s=phone.settings("state","");
                        if(!s.getBoolean("paired")||!s.getString("check").isEmpty())throw new AssertionError();
                        if(s.getBoolean("qr"))
                            udp.send(new DatagramPacket(packet,packet.length,InetAddress.getByName("127.0.0.1"),ticket.port));
                        else if(s.getLong("last")>last&&s.getInt("incoming")==1){
                            System.out.println("RECONNECTED");
                            last=s.getLong("last");
                            // A paired tablet that can receive TLS but not send UDP to the PC.
                            // ready=false skips announce(); do not send any datagrams here.
                            String third=input.readLine();
                            phone.scanned(third);
                            field(phone,"window",System.currentTimeMillis()-1);
                            if(phone.settings("state","").getString("error").isEmpty())throw new AssertionError();
                            System.out.println("TIMED_OUT");
                            if(!"Y".equals(input.readLine()))throw new AssertionError();
                            s=phone.settings("state","");
                            if(!s.getString("error").isEmpty()||s.getLong("last")<=last)
                                throw new AssertionError("stale timeout after a successful normal sync");
                            // Now let a successful sync beat the UI's first poll after expiry.
                            phone.scanned(third);
                            field(phone,"window",System.currentTimeMillis()-1);
                            System.out.println("EXPIRED_BEFORE_POLL");
                            if(!"Y".equals(input.readLine()))throw new AssertionError();
                            s=phone.settings("state","");
                            if(!s.getString("error").isEmpty()||s.getBoolean("qr"))
                                throw new AssertionError("late UI timeout replaced a successful sync");
                            last=s.getLong("last");
                            phone.scanned(third);
                            System.out.println("NO_UDP");
                            deadline=System.currentTimeMillis()+16000;
                            while(System.currentTimeMillis()<deadline){
                                s=phone.settings("state","");
                                if(!s.getBoolean("paired")||!s.getString("error").isEmpty())throw new AssertionError();
                                if(!s.getBoolean("qr")&&s.getLong("last")>last&&s.getInt("incoming")==1){
                                    System.out.println("SYNC_ONLY");
                                    return;
                                }
                                Thread.sleep(50);
                            }
                            throw new AssertionError("no authenticated fallback");
                        }
                        Thread.sleep(50);
                    }
                    throw new AssertionError("no reconnect");
                }
                Thread.sleep(50);
            }
            throw new AssertionError("no sync");
        }finally{peer.close();}
    }
    private static boolean started(Receiver r)throws Exception{
        Field field=Receiver.class.getDeclaredField("listener");field.setAccessible(true);
        ServerSocket s=(ServerSocket)field.get(r);
        return s!=null&&s.isBound();
    }
}
