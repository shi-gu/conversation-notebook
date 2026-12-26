package local.shouji;

import java.io.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.*;
import org.json.*;

/** The same per-entry lock and revision check protect screen and network writes. */
final class Notes {
    static final int MAX=24*1024*1024;
    static final class Stale extends Exception {}
    final File dir;
    private final Map<String,String> versions=new TreeMap<>();

    Notes(File folder)throws Exception{
        dir=folder;
        Files.createDirectories(dir.toPath());
        for(File f:files(dir))if(f.getName().endsWith(".json")){
            JSONObject item=read(f);
            String id=item.getString("id");
            if(!file(id).equals(f))throw new IOException();
            versions.put(id,item.getString("version"));
        }
    }

    static File[] files(File d)throws IOException{
        File[] a=d.listFiles();
        if(a==null)throw new IOException();
        return a;
    }
    static String key(){return UUID.randomUUID().toString().replace("-","");}
    static String valid(String id){
        if(!id.matches("[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}"))throw new IllegalArgumentException();
        return id;
    }
    private File file(String id){return new File(dir,valid(id)+".json");}
    private File history(String id){return new File(dir,"old-"+valid(id));}
    private static JSONObject read(File f)throws Exception{
        return new JSONObject(new String(Files.readAllBytes(f.toPath()),StandardCharsets.UTF_8));
    }
    static void write(File f,JSONObject data)throws Exception{
        byte[] bytes=data.toString().getBytes(StandardCharsets.UTF_8);
        if(bytes.length>MAX-4096)throw new IllegalArgumentException("笔记太大，请分篇保存");
        File temp=File.createTempFile("new-",".tmp",f.getParentFile());
        try{
            try(FileOutputStream out=new FileOutputStream(temp)){
                out.write(bytes);
                out.getFD().sync();
            }
            Files.move(temp.toPath(),f.toPath(),StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
        }finally{temp.delete();}
    }

    private JSONObject current(String id,String version)throws Exception{
        String now=versions.get(valid(id));
        if(!Objects.equals(now,version))throw new Stale();
        return now==null?null:read(file(id));
    }

    private static String line(String s){
        s=s.trim();
        if(s.isEmpty()||s.matches("(?s).*[\r\n<>\u0000].*"))throw new IllegalArgumentException("请检查标题和分组");
        return s;
    }

    private JSONObject save(String id,JSONObject data,boolean deleted)throws Exception{
        data.put("title",line(data.getString("title"))).put("group",line(data.getString("group")));
        data.getJSONArray("links");
        JSONArray messages=data.getJSONArray("messages");
        if(messages.length()==0)throw new IllegalArgumentException();
        for(int i=0;i<messages.length();i++){
            JSONObject m=messages.getJSONObject(i);
            if(!m.getString("role").matches("user|assistant|progress")||m.getString("text").trim().isEmpty()
                    ||m.getString("text").indexOf(0)>=0)throw new IllegalArgumentException();
            m.remove("html");
        }
        String rev=(deleted?"!":"")+key();
        String now=Instant.now().toString();
        data.put("id",id).put("version",rev).put("updated",now);
        if(deleted)data.put("deleted",now);
        else data.remove("deleted");
        String old=versions.get(id);
        if(old!=null&&!old.startsWith("!")&&!deleted){
            File h=history(id);
            Files.createDirectories(h.toPath());
            write(new File(h,old+".json"),read(file(id)));
        }
        write(file(id),data);
        versions.put(id,rev);
        return data;
    }

    private JSONObject all(boolean trash)throws Exception{
        JSONArray list=new JSONArray();
        for(Map.Entry<String,String> e:versions.entrySet()){
            if(trash!=e.getValue().startsWith("!"))continue;
            JSONObject n=read(file(e.getKey()));
            if(trash){
                n.put("key",n.getString("version"));
                n.remove("messages");
            }
            list.put(n);
        }
        return new JSONObject().put(trash?"items":"notes",list);
    }

    private JSONObject snapshots(String id)throws Exception{
        File h=history(id);
        JSONArray list=new JSONArray();
        if(h.isDirectory()){
            File[] entries=files(h);
            Arrays.sort(entries,(a,b)->Long.compare(b.lastModified(),a.lastModified()));
            for(File f:entries)if(f.getName().endsWith(".json")){
                JSONObject n=read(f);
                JSONArray rows=n.getJSONArray("messages");
                StringBuilder s=new StringBuilder(n.getString("title")).append("\n");
                for(int i=0;i<rows.length();i++){
                    JSONObject m=rows.getJSONObject(i);
                    s.append("\n").append(m.getString("role").equals("user")?"我":"助手")
                     .append("\n").append(m.optString("edit",m.getString("text"))).append("\n");
                }
                list.put(new JSONObject().put("key",n.getString("version")).put("raw",s.toString())
                        .put("saved",Instant.ofEpochMilli(f.lastModified()).toString()));
            }
        }
        return new JSONObject().put("history",list);
    }

    synchronized JSONObject api(String route,JSONObject arg)throws Exception{
        if(route.equals("dialogues"))return all(false);
        if(route.startsWith("history?id="))return snapshots(route.substring(11));
        if(arg==null&&route.equals("trash"))return all(true);
        String id=arg.has("id")?arg.getString("id"):key();
        boolean recover=route.equals("recover");
        JSONObject n=current(id,arg.optString(recover?"key":"version",null));
        if(n!=null && n.has("deleted")!=recover)throw new Stale();
        if(route.equals("dialogue")){
            if(n==null)n=new JSONObject().put("messages",new JSONArray());
            JSONArray more=arg.getJSONArray("messages");
            for(int i=0;i<more.length();i++){
                JSONObject m=more.getJSONObject(i);
                n.getJSONArray("messages").put(new JSONObject().put("role",m.getString("role"))
                        .put("text",m.getString("text")).put("at",""));
            }
        }else if(n==null)throw new Stale();
        switch(route){
            case "dialogue":
            case "metadata":
                for(String k:new String[]{"title","group","links"})if(arg.has(k))n.put(k,arg.get(k));
                break;
            case "revise":
                JSONObject m=n.getJSONArray("messages").getJSONObject(arg.getInt("index"));
                switch(arg.getString("action")){
                    case "edit":
                        String s=arg.getString("text");
                        if(s.trim().isEmpty()||s.indexOf(0)>=0)throw new IllegalArgumentException();
                        if(s.equals(m.optString("display",m.getString("text"))))m.remove("edit");
                        else m.put("edit",s);
                        break;
                    case "hide":m.put("hidden",true);break;
                    case "show":m.remove("hidden");break;
                    case "reset":m.remove("edit");break;
                    default:throw new IllegalArgumentException();
                }
                break;
            case "restore":
                JSONObject old=read(new File(history(id),valid(arg.getString("key"))+".json"));
                return new JSONObject().put("note",save(id,old,false));
            case "trash":return save(id,n,true);
            case "recover":break;
            default:throw new IllegalArgumentException();
        }
        return save(id,n,false);
    }

    synchronized JSONObject wire(String op,JSONObject arg)throws Exception{
        if(op.equals("list")){
            JSONObject rows=new JSONObject();
            for(Map.Entry<String,String> e:versions.entrySet())rows.put(e.getKey(),e.getValue());
            return rows;
        }
        String id=arg.getString("id");
        JSONObject old=current(id,arg.isNull("version")?null:arg.getString("version"));
        if(op.equals("get")&&old!=null&&!old.has("deleted"))return old;
        if(!op.equals("put"))throw new IllegalArgumentException();
        boolean removed=arg.isNull("note");
        if(removed&&old==null)throw new Stale();
        JSONObject saved=save(id,removed?old:arg.getJSONObject("note"),removed);
        return new JSONObject().put("version",saved.getString("version"));
    }
}
