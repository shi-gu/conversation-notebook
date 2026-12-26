using System;
using System.IO;
using System.Text;
using System.Diagnostics;
using System.Net;
using System.Drawing;
using System.Threading.Tasks;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

sealed class Notebook : Form {
    const string Home = "http://127.0.0.1:48731/";
    readonly string root = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
    readonly WebView2 view = new WebView2();
    readonly bool test;
    bool closing;
    bool confirmed;
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr mode);
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr window,int key,ref int value,int size);

    [STAThread] static int Main(string[] args) {
        try { SetProcessDpiAwarenessContext(new IntPtr(-4)); } catch (EntryPointNotFoundException) {}
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        bool smoke = Array.IndexOf(args,"--smoke-test") >= 0;
        if(smoke) Environment.ExitCode=2;
        using(var app=new Notebook(smoke)) Application.Run(app);
        return Environment.ExitCode;
    }

    Notebook(bool smoke){
        test=smoke;
        Text="对话手记";
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        StartPosition=FormStartPosition.CenterScreen;
        var bounds=Screen.PrimaryScreen.WorkingArea;
        Size=new Size((int)(bounds.Width*.92),(int)(bounds.Height*.91));
        MinimumSize=new Size(550,430);
        BackColor=Color.FromArgb(24,24,24);
        view.Dock=DockStyle.Fill;
        view.DefaultBackgroundColor=BackColor;
        Controls.Add(view);
        if(test){ShowInTaskbar=false; Opacity=0;}
        Shown+=LoadReader;
        FormClosing+=OnClosing;
    }

    bool Running(){
        using(var client=new WebClient()){
            client.Proxy=null;
            try{
                var health=client.DownloadString(Home+"api/health");
                using(var sha=SHA256.Create()){
                    var id=BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(root.ToLowerInvariant()))).Replace("-","").ToLowerInvariant();
                    if(!health.Contains("dialogue-notes") || !health.Contains(id))
                        throw new Exception("本机手记端口由另一份程序使用。请先关闭另一份手记服务。");
                }
                return true;
            }catch(WebException ex){
                if(ex.Status==WebExceptionStatus.ConnectFailure)return false;
                throw;
            }
        }
    }

    void StartService(){
        if(Running())return;
        var start=new ProcessStartInfo("pythonw.exe","-B \""+Path.Combine(root,"start.pyw")+"\" --no-browser");
        start.UseShellExecute=false;
        start.CreateNoWindow=true;
        start.WorkingDirectory=root;
        using(var child=Process.Start(start)){
            for(int n=0;n<25;n++){
                System.Threading.Thread.Sleep(180);
                if(Running())return;
                if(child.HasExited)break;
            }
        }
        throw new Exception("本地手记服务未启动，请检查 Python 和 markdown-it-py。");
    }

    async void LoadReader(object sender,EventArgs e){
        try{
            int dark=1;
            DwmSetWindowAttribute(Handle,20,ref dark,4);
            await Task.Run((Action)StartService);
            string profile=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"ConversationNotebook","WebView2");
            var env=await CoreWebView2Environment.CreateAsync(null,profile);
            if(IsDisposed)return;
            await view.EnsureCoreWebView2Async(env);
            var core=view.CoreWebView2;
            core.Settings.IsStatusBarEnabled=false;
            core.Settings.AreDevToolsEnabled=false;
            core.Settings.IsZoomControlEnabled=true;
            core.Settings.IsGeneralAutofillEnabled=false;
            core.Settings.IsPasswordAutosaveEnabled=false;
            core.Settings.AreHostObjectsAllowed=false;
            core.NavigationStarting+=(s,a)=>{if(!a.Uri.StartsWith(Home,StringComparison.Ordinal))a.Cancel=true;};
            core.NewWindowRequested+=(s,a)=>{
                a.Handled=true;
                Uri dest;
                if(a.IsUserInitiated && Uri.TryCreate(a.Uri,UriKind.Absolute,out dest)
                   && (dest.Scheme=="https"||dest.Scheme=="http")){
                    try{Process.Start(new ProcessStartInfo(dest.AbsoluteUri){UseShellExecute=true});}catch{}
                }
            };
            core.ContextMenuRequested+=(s,a)=>{
                if(!a.ContextMenuTarget.IsEditable && !a.ContextMenuTarget.HasSelection)a.Handled=true;
            };
            core.DocumentTitleChanged+=(s,a)=>{Text=core.DocumentTitle;};
            core.Navigate(Home+"?desktop=1");
            if(test){
                for(int i=0;i<60;i++){
                    await Task.Delay(150);
                    var ready=await core.ExecuteScriptAsync(@"(()=>{
                       const b=document.querySelector('#list button[data-id]');
                       if(!b||!document.querySelector('.turn .prose'))return false;
                       b.dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true,clientX:20,clientY:20}));
                       const menu=document.getElementById('contextActions');
                       const ok=menu.matches(':popover-open')&&menu.textContent.includes('重命名')&&!!document.querySelector('.turn [aria-label=编辑正文]');
                       menu.hidePopover();
                       return ok;
                     })()");
                    if(ready=="true"){Environment.ExitCode=0;break;}
                }
                confirmed=true;
                Close();
            }
        }catch(Exception ex){
            if(!test && !IsDisposed)MessageBox.Show(this,ex.Message,"打开手记失败",MessageBoxButtons.OK,MessageBoxIcon.Error);
            Environment.ExitCode=1;
            confirmed=true;
            if(!IsDisposed)Close();
        }
    }

    async void OnClosing(object sender,FormClosingEventArgs e){
        if(confirmed||test||view.CoreWebView2==null||e.CloseReason!=CloseReason.UserClosing)return;
        e.Cancel=true;
        if(closing)return;
        closing=true;
        try{
            string check=await view.CoreWebView2.ExecuteScriptAsync("typeof state === 'object' && !!(state.busy || state.dialogDirty || state.editor?.dirty)");
            if(check=="true" && MessageBox.Show(this,"还有未保存的编辑，确定关闭窗口吗？","对话手记",
                MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return;
        }catch(Exception){}
        finally{closing=false;}
        confirmed=true;
        BeginInvoke((Action)Close);
    }
}
