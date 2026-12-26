package local.shouji;

import java.io.File;
import java.nio.file.Files;
import org.json.*;

public class StoreTest {
    public static void main(String[] args) throws Exception {
        File dir=Files.createTempDirectory("notebook-fixture").toFile();
        Notes notes=new Notes(dir);
        JSONObject initial=new JSONObject().put("title","离线").put("group","学习").put("links",new JSONArray())
            .put("messages",new JSONArray().put(new JSONObject().put("role","user").put("text","🚀 原话")));
        String id=notes.api("dialogue",initial).getString("id");
        notes=new Notes(dir);
        JSONObject row=notes.api("dialogues",null).getJSONArray("notes").getJSONObject(0);
        JSONObject edit=new JSONObject().put("id",id).put("version",row.getString("version"))
             .put("action","edit").put("text","修改稿").put("index",0);
        JSONObject changed=notes.api("revise",edit);
        try {notes.api("revise",edit);throw new AssertionError("stale edit");}catch(Notes.Stale expected){}
        JSONObject message=changed.getJSONArray("messages").getJSONObject(0);
        assert message.getString("text").equals("🚀 原话") && message.getString("edit").equals("修改稿");
        assert notes.api("history?id="+id,null).getJSONArray("history").length()==1;
        notes.api("trash",changed);
        assert notes.api("dialogues",null).getJSONArray("notes").length()==0;
        JSONObject deleted=notes.api("trash",null).getJSONArray("items").getJSONObject(0);
        notes.api("recover",deleted);
        assert notes.api("dialogues",null).getJSONArray("notes").length()==1;
        try {notes.api("recover",deleted);throw new AssertionError("reuse stale deletion");}catch(Notes.Stale expected){}
        System.out.println("OK; offline create, restart, edit, stale write, history, trash and recover");
    }
}
