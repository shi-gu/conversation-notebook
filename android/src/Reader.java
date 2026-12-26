package local.shouji;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.*;
import android.graphics.Color;
import android.view.*;
import android.webkit.*;
import android.widget.*;
import android.net.Uri;
import java.io.*;
import java.util.*;
import org.json.*;

public final class Reader extends Activity {
    private static final String ORIGIN="https://notebook.invalid";
    private WebView web;
    private FrameLayout root;
    private Phone phone;
    private Notes notes;
    private void systemColors(boolean warm){
        int paper=warm?Color.rgb(250,249,245):Color.rgb(24,24,24);
        getWindow().setStatusBarColor(paper);
        getWindow().setNavigationBarColor(paper);
        View decor=getWindow().getDecorView();
        int darkIcons=View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR|View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
        int flags=decor.getSystemUiVisibility();
        decor.setSystemUiVisibility(warm?flags|darkIcons:flags&~darkIcons);
        if(web!=null)web.setBackgroundColor(paper);
        if(root!=null)root.setBackgroundColor(paper);
    }

    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        boolean warm="claude".equals(getSharedPreferences("reader",MODE_PRIVATE).getString("style","codex"));
        try{
            notes=new Notes(new File(getFilesDir(),"dialogues"));
            phone=new Phone(notes,getSharedPreferences("local-pair",MODE_PRIVATE),
                    getResources().getConfiguration().smallestScreenWidthDp>=600);
        }catch(Exception failure){
            TextView msg=new TextView(this);msg.setPadding(50,120,50,50);
            msg.setText("未能打开手机笔记。为防止覆盖，已暂停同步。请保留应用数据并检查存储空间。");
            setContentView(msg);return;
        }
        root=new FrameLayout(this);
        if(Build.VERSION.SDK_INT>=35){
            root.setOnApplyWindowInsetsListener((v,w)->{
                android.graphics.Insets i=w.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout()|WindowInsets.Type.ime());
                v.setPadding(i.left,i.top,i.right,i.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        web=new WebView(this);
        systemColors(warm);
        root.addView(web,new FrameLayout.LayoutParams(-1,-1));
        setContentView(root);
        WebSettings s=web.getSettings();
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setJavaScriptEnabled(true);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        web.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){
                return !r.getUrl().toString().startsWith(ORIGIN+"/#");
            }
            @Override public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest r){
                String path=r.getUrl().toString();
                if(path.startsWith(ORIGIN+"/")){
                    String name=path.substring(ORIGIN.length()+1);
                    if(name.isEmpty())name="index.html";
                    boolean font=name.matches("katex/fonts/KaTeX_[A-Za-z0-9-]+\\.woff2");
                    if(font||name.matches("index\\.html|style\\.css|app\\.js|mobile\\.js|markdown\\.js|favicon\\.svg|katex/katex\\.min\\.(js|css)")){
                        String type=name.endsWith(".html")?"text/html":name.endsWith(".css")?"text/css":
                                font?"font/woff2":name.endsWith(".svg")?"image/svg+xml":"application/javascript";
                        try{
                            Map<String,String> headers=new HashMap<>();
                            headers.put("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self'; frame-src 'none'; base-uri 'none'; form-action 'none'");
                            headers.put("X-Content-Type-Options","nosniff");
                            return new WebResourceResponse(type,font?null:"UTF-8",200,"OK",headers,getAssets().open(name));
                        }catch(IOException ignored){}
                    }
                }
                return new WebResourceResponse("text/plain","UTF-8",403,"Not available",Collections.emptyMap(),new ByteArrayInputStream(new byte[0]));
            }
        });
        web.addJavascriptInterface(new Bridge(),"Handset");
        web.loadUrl(ORIGIN+"/");
    }
    public final class Bridge {
        @JavascriptInterface public String request(String route,String raw){
            try{
                if(route.equals("appearance")){
                    SharedPreferences prefs=getSharedPreferences("reader",MODE_PRIVATE);
                    String style=new JSONObject(raw).optString("style","");
                    if(style.equals("codex")||style.equals("claude")){
                        prefs.edit().putString("style",style).apply();
                        runOnUiThread(()->systemColors(style.equals("claude")));
                    }
                    return new JSONObject().put("style",prefs.getString("style","codex")).toString();
                }
                if(route.equals("device")){
                    JSONObject arg=new JSONObject(raw);
                    if("scan".equals(arg.optString("action"))){
                        runOnUiThread(()->{
                            if(!isFinishing()&&hasWindowFocus())
                                startActivityForResult(new Intent(Reader.this,ScanActivity.class)
                                        .putExtra("reconnect",phone.paired()),41);
                        });
                        return "{}";
                    }
                    return phone.settings(arg.getString("action"),arg.optString("check")).toString();
                }
                return notes.api(route,raw.isEmpty()?null:new JSONObject(raw)).toString();
            }catch(Notes.Stale e){return "{\"status\":409,\"error\":\"内容已变更，请保留草稿并刷新。\"}";}
            catch(Exception e){return "{\"status\":400,\"error\":\"操作未完成，请检查内容、配对状态或可用空间。\"}";}
        }
    }
    @Override protected void onActivityResult(int request,int result,Intent data){
        super.onActivityResult(request,result,data);
        if(request!=41||data==null||phone==null)return;
        if(result==RESULT_OK)phone.scanned(data.getStringExtra("ticket"));
        if(result==RESULT_FIRST_USER){
            String reason=data.getStringExtra("reason");
            if(reason!=null&&!reason.isEmpty())Toast.makeText(this,reason,Toast.LENGTH_LONG).show();
            if(!phone.paired())try{phone.settings("begin","");}catch(Exception ignored){}
        }
    }
    @Override protected void onStart(){super.onStart();if(phone!=null)phone.visible(true);}
    @Override protected void onStop(){if(phone!=null)phone.visible(false);super.onStop();}
    @Override public void onBackPressed(){
        if(web==null){super.onBackPressed();return;}
        web.evaluateJavascript("typeof mobileBack==='function' && mobileBack()",value->{
            if(!"true".equals(value))moveTaskToBack(true);
        });
    }
    @Override protected void onDestroy(){
        if(web!=null){web.removeJavascriptInterface("Handset");web.destroy();}
        super.onDestroy();
    }
}
