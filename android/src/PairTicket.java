package local.shouji;

import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Locale;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/** A single local invitation, kept in memory only. Never launch a URI from a QR. */
final class PairTicket {
    final InetAddress address;
    final int port;
    final long expires;
    private final String key;

    PairTicket(String text,long now)throws Exception{
        if(text==null||text.length()>140)throw new IllegalArgumentException();
        String[] p=text.split("\\|",-1);
        if(p.length!=5||!"DNOTE1".equals(p[0])||!p[1].matches("(?:[0-9]{1,3}\\.){3}[0-9]{1,3}")
                ||!p[2].matches("[0-9]{4,5}")||!p[3].matches("[0-9]{10}")||!p[4].matches("[a-f0-9]{64}"))
            throw new IllegalArgumentException();
        String[] parts=p[1].split("\\.");
        byte[] ip=new byte[4];
        for(int i=0;i<ip.length;i++){
            int n=Integer.parseInt(parts[i]);
            if(n>255)throw new IllegalArgumentException();
            ip[i]=(byte)n;
        }
        address=InetAddress.getByAddress(ip);
        port=Integer.parseInt(p[2]);
        expires=Long.parseLong(p[3])*1000L;
        key=p[4];
        if(!address.isSiteLocalAddress()||port<1024||port>65535||expires<=now||expires>now+240000)
            throw new IllegalArgumentException();
    }

    private String mac(String label)throws Exception{
        Mac h=Mac.getInstance("HmacSHA256");
        h.init(new SecretKeySpec(key.getBytes(StandardCharsets.US_ASCII),"HmacSHA256"));
        StringBuilder hex=new StringBuilder();
        for(byte b:h.doFinal(label.getBytes(StandardCharsets.US_ASCII)))
            hex.append(String.format(Locale.US,"%02x",b&255));
        return hex.toString();
    }
    byte[] hello(String pin)throws Exception{
        return ("DNOTE1|"+pin+"|"+mac("phone:"+pin)).getBytes(StandardCharsets.US_ASCII);
    }
    boolean acceptsHello(String pin,String proof)throws Exception{
        return proof.matches("[a-f0-9]{64}")&&MessageDigest.isEqual(
            mac("hello:"+pin).getBytes(StandardCharsets.US_ASCII),proof.getBytes(StandardCharsets.US_ASCII));
    }
    boolean accepts(String pin,String hash,String proof)throws Exception{
        return proof.matches("[a-f0-9]{64}")&&MessageDigest.isEqual(
            mac("pc:"+pin+":"+hash).getBytes(StandardCharsets.US_ASCII),proof.getBytes(StandardCharsets.US_ASCII));
    }
}
