package local.shouji;

import com.google.zxing.*;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;
import java.awt.image.BufferedImage;
import java.io.*;
import javax.imageio.ImageIO;

/** Decode a synthetic, locally rendered desktop invitation via the APK decoder. */
public class ReadCode {
    public static void main(String[] args)throws Exception{
        BufferedImage image=ImageIO.read(new File(args[0]));
        int w=image.getWidth(),h=image.getHeight();
        byte[] pixels=new byte[w*h];
        for(int y=0;y<h;y++)for(int x=0;x<w;x++)pixels[y*w+x]=(byte)image.getRGB(x,y);
        LuminanceSource src=new PlanarYUVLuminanceSource(pixels,w,h,0,0,w,h,false);
        String content=new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(src))).getText();
        long now=Long.parseLong(content.split("\\|")[3])*1000L-179000;
        PairTicket t=new PairTicket(content,now);
        if(!t.address.getHostAddress().equals("192.168.43.2")||t.port!=55671)throw new AssertionError();
        for(String bad:new String[]{"https://example.org/",content.replace("192.168.43.2","127.0.0.1"),
                content.replace("192.168.43.2","8.8.8.8"),content.replace("55671","65536"),content+"|test"}){
            try{new PairTicket(bad,now);throw new AssertionError();}catch(IllegalArgumentException ok){}
        }
        try{new PairTicket(content,now+180000);throw new AssertionError();}catch(IllegalArgumentException ok){}
        String pin=args[1],hash=args[2],proof=args[3];
        if(!t.accepts(pin,hash,proof)||t.accepts(pin,hash,""))throw new AssertionError();
        System.out.println(new String(t.hello(pin),"US-ASCII"));
    }
}
