package local.shouji;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.security.cert.X509Certificate;
import java.util.*;
import javax.net.ssl.*;
import org.json.*;

/** Foreground only. Each wire operation is authenticated, including after revocation. */
final class Receiver {
    interface Events {
        boolean active();
        default void listening(Receiver receiver){}
        JSONObject request(String op,String presentedHash,JSONObject packet)throws Exception;
    }
    private final Events events;
    private volatile SSLServerSocket listener;
    private volatile SSLSocket connection;
    private volatile boolean stopped;
    Receiver(Events events){this.events=events;}

    static String digest(byte[] bytes)throws Exception{
        StringBuilder hex=new StringBuilder();
        for(byte b:MessageDigest.getInstance("SHA-256").digest(bytes))
            hex.append(String.format(Locale.US,"%02x",b&255));
        return hex.toString();
    }

    static SSLContext tls(PrivateKey key, X509Certificate cert)throws Exception{
        X509ExtendedKeyManager km=new X509ExtendedKeyManager(){
            public String[] getClientAliases(String type,Principal[] p){return null;}
            public String chooseClientAlias(String[] types,Principal[] p,Socket s){return null;}
            public String[] getServerAliases(String type,Principal[] p){
                return key.getAlgorithm().equalsIgnoreCase(type)?new String[]{"notebook"}:null;
            }
            public String chooseServerAlias(String type,Principal[] p,Socket s){
                return getServerAliases(type,p)==null?null:"notebook";
            }
            public String chooseEngineServerAlias(String type,Principal[] p,SSLEngine engine){
                return chooseServerAlias(type,p,null);
            }
            public PrivateKey getPrivateKey(String alias){return key;}
            public X509Certificate[] getCertificateChain(String alias){return new X509Certificate[]{cert};}
        };
        SSLContext context=SSLContext.getInstance("TLS");
        context.init(new KeyManager[]{km},null,new SecureRandom());
        return context;
    }

    void close(){
        stopped=true;
        try{if(listener!=null)listener.close();}catch(Exception ignored){}
        try{if(connection!=null)connection.close();}catch(Exception ignored){}
    }

    void listen(SSLContext ctx,InetAddress address,int port,boolean test)throws Exception{
        try(SSLServerSocket server=(SSLServerSocket)ctx.getServerSocketFactory().createServerSocket()){
            listener=server;
            if(stopped)return;
            server.setReuseAddress(true);
            server.setEnabledProtocols(new String[]{"TLSv1.2"});
            server.bind(new InetSocketAddress(address,port),3);
            events.listening(this);
            server.setSoTimeout(1500);
            while(!stopped&&events.active()){
                try(SSLSocket client=(SSLSocket)server.accept()){
                    connection=client;
                    InetAddress ip=client.getInetAddress();
                    if(test?!ip.isLoopbackAddress():!ip.isSiteLocalAddress())continue;
                    client.setSoTimeout(8000);
                    client.startHandshake();
                    exchange(client);
                }catch(SocketTimeoutException ignored){
                }catch(IOException e){if(server.isClosed())return;}
                finally{connection=null;}
            }
        }
    }

    private void exchange(SSLSocket sock)throws IOException{
        DataInputStream in=new DataInputStream(sock.getInputStream());
        DataOutputStream out=new DataOutputStream(sock.getOutputStream());
        boolean authenticated=false;
        while(!stopped&&events.active()){
            int size=in.readInt();
            if(size<=0||size>(authenticated?Notes.MAX:2048))return;
            byte[] raw=new byte[size];in.readFully(raw);
            String response;
            try{
                JSONObject packet=new JSONObject(new String(raw,StandardCharsets.UTF_8));
                String op=packet.getString("op");
                if(packet.getInt("protocol")!=1)return;
                String hash="";
                if(!op.equals("qrHello")){
                    String token=packet.getString("token");
                    if(!token.matches("[a-f0-9]{64}"))return;
                    hash=digest(token.getBytes(StandardCharsets.UTF_8));
                }
                JSONObject result=events.request(op,hash,packet);
                authenticated=!op.equals("qrHello")&&!op.equals("pair")&&!op.equals("confirm")&&!op.equals("reconnect");
                response=new JSONObject().put("result",result).toString();
            }catch(Notes.Stale e){response="{\"error\":\"conflict\"}";}
            catch(SecurityException e){response="{\"error\":\"denied\"}";authenticated=false;}
            catch(Exception e){response="{\"error\":\"save\"}";}
            byte[] bytes=response.getBytes(StandardCharsets.UTF_8);
            if(bytes.length>Notes.MAX)bytes="{\"error\":\"size\"}".getBytes(StandardCharsets.UTF_8);
            out.writeInt(bytes.length);out.write(bytes);out.flush();
            if(!authenticated)return;
        }
    }
}
