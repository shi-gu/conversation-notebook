package local.shouji;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.*;
import android.hardware.Camera;
import android.os.Bundle;
import android.view.*;
import android.widget.*;
import com.google.zxing.*;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;
import java.util.List;
import java.util.concurrent.*;

/** A private, foreground-only preview. No image files, third-party apps or network. */
@SuppressWarnings("deprecation")
public final class ScanActivity extends Activity implements TextureView.SurfaceTextureListener {
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private TextureView preview;
    private Camera camera;
    private boolean resumed;
    private int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    private TextView label(String value,int size){
        TextView text=new TextView(this);
        text.setText(value);
        text.setTextSize(size);
        text.setTextColor(Color.WHITE);
        text.setGravity(Gravity.CENTER);
        text.setPadding(dp(14),dp(12),dp(14),dp(12));
        return text;
    }
    private void fallback(String reason){
        if(getIntent().getBooleanExtra("reconnect",false))
            reason="原配对仍有效。请在电脑「设备同步 → 管理」中填写本机地址。";
        setResult(RESULT_FIRST_USER,new Intent().putExtra("reason",reason));
        finish();
    }
    @Override public void onCreate(Bundle saved){
        super.onCreate(saved);
        FrameLayout root=new FrameLayout(this);
        root.setBackgroundColor(Color.rgb(24,24,24));
        preview=new TextureView(this);
        root.addView(preview);
        root.addView(new View(this){
            final Paint pen=new Paint(Paint.ANTI_ALIAS_FLAG);
            @Override protected void onDraw(Canvas canvas){
                float x=getWidth()/2f,y=getHeight()/2f;
                float r=Math.min(Math.min(x,y)*.73f,y-dp(88));
                if(r<=0)return;
                RectF box=new RectF(x-r,y-r,x+r,y+r);
                Path path=new Path();
                path.addRoundRect(box,dp(19),dp(19),Path.Direction.CW);
                canvas.save();canvas.clipOutPath(path);canvas.drawColor(0x99000000);canvas.restore();
                pen.setColor(0xddffffff);pen.setStyle(Paint.Style.STROKE);pen.setStrokeWidth(dp(2));
                canvas.drawPath(path,pen);
            }
        });
        FrameLayout.LayoutParams head=new FrameLayout.LayoutParams(-1,-2,Gravity.TOP);
        head.topMargin=dp(32);
        root.addView(label("对准电脑手记上的二维码",17),head);
        LinearLayout actions=new LinearLayout(this);
        actions.setGravity(Gravity.CENTER);
        TextView back=label("取消",16),manual=label("手动配对",16);
        back.setOnClickListener(v->finish());
        manual.setOnClickListener(v->fallback(""));
        actions.addView(back);
        if(!getIntent().getBooleanExtra("reconnect",false))actions.addView(manual);
        FrameLayout.LayoutParams bottom=new FrameLayout.LayoutParams(-1,-2,Gravity.BOTTOM);
        bottom.bottomMargin=dp(36);root.addView(actions,bottom);
        setContentView(root);
        preview.setSurfaceTextureListener(this);
        if(!allowed())requestPermissions(new String[]{Manifest.permission.CAMERA},1);
    }
    private boolean allowed(){
        return checkSelfPermission(Manifest.permission.CAMERA)==PackageManager.PERMISSION_GRANTED;
    }
    @Override public void onRequestPermissionsResult(int code,String[] permissions,int[] results){
        super.onRequestPermissionsResult(code,permissions,results);
        if(!allowed())fallback("未开启相机权限，已切换为手动配对。");else start();
    }
    @Override protected void onResume(){super.onResume();resumed=true;start();}
    @Override protected void onPause(){resumed=false;release();super.onPause();}
    @Override protected void onDestroy(){worker.shutdownNow();super.onDestroy();}
    @Override public void onSurfaceTextureAvailable(SurfaceTexture texture,int w,int h){start();}
    @Override public boolean onSurfaceTextureDestroyed(SurfaceTexture texture){release();return true;}
    @Override public void onSurfaceTextureSizeChanged(SurfaceTexture texture,int w,int h){}
    @Override public void onSurfaceTextureUpdated(SurfaceTexture texture){}
    private void release(){
        if(camera==null)return;
        Camera c=camera;camera=null;
        try{c.setOneShotPreviewCallback(null);c.stopPreview();}catch(RuntimeException ignored){}
        c.release();
    }
    private void start(){
        if(!resumed||isFinishing()||camera!=null||!preview.isAvailable()||!allowed())return;
        try{
            int id=0;
            Camera.CameraInfo info=new Camera.CameraInfo();
            for(;id<Camera.getNumberOfCameras();id++){
                Camera.getCameraInfo(id,info);
                if(info.facing==Camera.CameraInfo.CAMERA_FACING_BACK)break;
            }
            if(id==Camera.getNumberOfCameras()){fallback("没有可用的后置摄像头，已切换为手动配对。");return;}
            camera=Camera.open(id);
            Camera.Parameters params=camera.getParameters();
            List<String> modes=params.getSupportedFocusModes();
            if(modes.contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE))
                params.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE);
            else if(modes.contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_VIDEO))
                params.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_VIDEO);
            Camera.Size size=params.getPreviewSize();
            for(Camera.Size candidate:params.getSupportedPreviewSizes()){
                if(Math.abs(candidate.width-1280)<Math.abs(size.width-1280))size=candidate;
            }
            params.setPreviewFormat(ImageFormat.NV21);
            params.setPreviewSize(size.width,size.height);
            camera.setParameters(params);
            int rotate=(info.orientation-90*getWindowManager().getDefaultDisplay().getRotation()+360)%360;
            camera.setDisplayOrientation(rotate);
            // Center crop the live preview instead of stretching the QR to screen shape.
            float ratio=rotate%180==0?(float)size.width/size.height:(float)size.height/size.width;
            float w=preview.getWidth(),h=preview.getHeight();
            Matrix matrix=new Matrix();
            matrix.setScale(Math.max(1,ratio*h/w),Math.max(1,w/(ratio*h)),w/2,h/2);
            preview.setTransform(matrix);
            camera.setPreviewTexture(preview.getSurfaceTexture());
            camera.startPreview();
            frame(camera,size);
        }catch(Exception unavailable){
            release();fallback("相机暂不可用，已切换为手动配对。");
        }
    }
    private void frame(Camera c,Camera.Size size){
        if(c!=camera||!resumed||isFinishing())return;
        c.setOneShotPreviewCallback((bytes,source)->{
            if(source!=camera||worker.isShutdown())return;
            worker.execute(()->{
                String result=null;
                try{
                    LuminanceSource image=new PlanarYUVLuminanceSource(bytes,size.width,size.height,
                        0,0,size.width,size.height,false);
                    result=new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(image))).getText();
                }catch(ReaderException|RuntimeException ignored){}
                final String text=result;
                runOnUiThread(()->{
                    if(source!=camera||!resumed||isFinishing())return;
                    if(text==null){preview.postDelayed(()->frame(c,size),90);return;}
                    if(text.length()>140||!text.startsWith("DNOTE1|")){
                        Toast.makeText(this,"请扫描电脑「设备同步」中的二维码",Toast.LENGTH_SHORT).show();
                        preview.postDelayed(()->frame(c,size),1800);
                        return;
                    }
                    setResult(RESULT_OK,new Intent().putExtra("ticket",text));finish();
                });
            });
        });
    }
}
