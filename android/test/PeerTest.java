package local.shouji;

import java.io.*;
import java.net.*;
import java.security.*;
import java.security.cert.X509Certificate;
import org.json.*;

/** JVM interoperability fixture: exercise the Android wire + disk code on loopback only. */
public final class PeerTest {
    public static void main(String[] args)throws Exception{
        KeyStore ks=KeyStore.getInstance("PKCS12");
        char[] pass="fixture-only".toCharArray();
        try(InputStream in=new FileInputStream(args[0])){ks.load(in,pass);}
        PrivateKey key=(PrivateKey)ks.getKey("fixture",pass);
        X509Certificate cert=(X509Certificate)ks.getCertificate("fixture");
        Notes notes=new Notes(new File(args[1]));
        Receiver r=new Receiver(new Receiver.Events(){
            String approved;
            public boolean active(){return true;}
            public JSONObject request(String op,String hash,JSONObject m)throws Exception{
                if("pair".equals(op)&&approved==null){
                    approved=hash;
                    return new JSONObject().put("check","123456");
                }
                if(!hash.equals(approved))throw new SecurityException();
                if("simulate".equals(op))return notes.api(m.getString("route"),m.getJSONObject("args"));
                if("done".equals(op))return new JSONObject();
                return notes.wire(op,m);
            }
        });
        System.out.println(Receiver.digest(cert.getEncoded())); System.out.flush();
        r.listen(Receiver.tls(key,cert),InetAddress.getByName("127.0.0.1"),Integer.parseInt(args[2]),true);
    }
}
