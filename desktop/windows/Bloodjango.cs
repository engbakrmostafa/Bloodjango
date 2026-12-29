using System;
using System.Drawing;
using System.IO;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal sealed class Bloodjango : Form {
    const string Local = "http://127.0.0.1:8877";
    readonly FlowLayoutPanel bar = new FlowLayoutPanel();
    readonly TextBox address = new TextBox();
    readonly Label hint = new Label();
    readonly Panel body = new Panel();
    readonly bool smoke;
    WebView2 web;
    string origin;
    int stage;
    public static bool Valid(string s) {
        Uri u;
        return s == Local || (s.Length <= 255 &&
            Regex.IsMatch(s, @"\Ahttps://(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)*[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?::[1-9][0-9]{0,4})?\z") &&
            Uri.TryCreate(s, UriKind.Absolute, out u) && u.Port > 0);
    }
    bool Allowed(string destination) {
        Uri u;
        return Uri.TryCreate(destination, UriKind.Absolute, out u) && u.UserInfo.Length == 0 &&
               u.GetLeftPart(UriPartial.Authority).Equals(origin,StringComparison.OrdinalIgnoreCase);
    }
    Button ActionButton(string title, Action action, bool primary = false) {
        var b = new Button { Text=title, AutoSize=true, Height=36, FlatStyle=FlatStyle.Flat,
            BackColor=primary?Color.FromArgb(201,243,145):Color.FromArgb(31,76,68),
            ForeColor=primary?Color.FromArgb(16,54,50):Color.White, Cursor=Cursors.Hand,
            Padding=new Padding(7,1,7,1), Margin=new Padding(4,0,0,0) };
        b.FlatAppearance.BorderSize=0;
        b.Click += delegate { action(); };
        bar.Controls.Add(b);
        return b;
    }
    void Toolbar() {
        bar.Controls.Clear();
        bar.Controls.Add(new Label { Text="Bloodjango", AutoSize=true, Font=new Font("Segoe UI",14,FontStyle.Bold),
            ForeColor=Color.White, Margin=new Padding(1,4,20,3) });
    }
    void Home(string detail) {
        if (web!=null) { web.Dispose(); web=null; }
        origin=null;
        Toolbar();
        address.Text = "";
        address.Margin=new Padding(1,5,4,0);
        bar.Controls.Add(address);
        AcceptButton=ActionButton("Connect",delegate { Connect(address.Text); },true);
        ActionButton("Local inventory", delegate { Connect(Local); });
        hint.Text=detail;
        hint.Visible=true;
        address.Focus();
    }
    void Go(string path) {
        if(web!=null && web.CoreWebView2!=null) web.CoreWebView2.Navigate(origin+path);
    }
    async void Connect(string value) {
        value=value.Trim();
        if(value.EndsWith("/"))value=value.Substring(0,value.Length-1);
        if(!Valid(value)) { hint.Text="Enter an HTTPS workspace without a path, such as https://inventory.example.org"; return; }
        origin=new Uri(value).GetLeftPart(UriPartial.Authority);
        AcceptButton=null;
        Toolbar();
        var host=new Label {Text=origin, ForeColor=Color.White, AutoEllipsis=true, Width=280, Height=32,
            Margin=new Padding(0,7,12,0)};
        bar.Controls.Add(host);
        ActionButton("Inventory",delegate { Go("/"); },true);
        ActionButton("Studio",delegate { Go("/studio/"); });
        ActionButton("Reload",delegate { if(web!=null && web.CoreWebView2!=null)web.Reload(); });
        ActionButton("Disconnect",delegate { Home("Disconnected. Sign out inside the workspace to revoke the server session."); });
        var current=new WebView2 { Dock=DockStyle.Fill };
        web=current;
        current.CreationProperties=new CoreWebView2CreationProperties {
            UserDataFolder=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Bloodjango","WebView2"),
            ProfileName="Session"+Guid.NewGuid().ToString("N"), IsInPrivateModeEnabled=true
        };
        body.Controls.Add(current);
        hint.Visible=false;
        try {
            await current.EnsureCoreWebView2Async(null);
            if(web!=current) return;
            var core=current.CoreWebView2;
            core.Settings.AreDevToolsEnabled=false;
            core.Settings.AreHostObjectsAllowed=false;
            core.Settings.IsWebMessageEnabled=false;
            core.Settings.IsPasswordAutosaveEnabled=false;
            core.Settings.IsGeneralAutofillEnabled=false;
            core.Settings.AreDefaultContextMenusEnabled=false;
            core.Settings.IsBuiltInErrorPageEnabled=false;
            core.NavigationStarting += (s,e)=> {e.Cancel=web!=current || !Allowed(e.Uri);};
            core.FrameNavigationStarting += (s,e)=> {e.Cancel=true;};
            core.NewWindowRequested += (s,e)=> {e.Handled=true;};
            core.PermissionRequested += (s,e)=> {e.State=CoreWebView2PermissionState.Deny;};
            core.DownloadStarting += (s,e)=> {e.Cancel=true;};
            core.NavigationCompleted += (s,e)=> {
                if(web!=current)return;
                if(!e.IsSuccess) {
                    if(smoke)Environment.Exit(3);
                    if(e.WebErrorStatus!=CoreWebView2WebErrorStatus.OperationCanceled)
                        Home("Unable to connect. Check the address, certificate or local server.");
                } else if(smoke) {
                    if(core.DocumentTitle!="Bloodjango Desktop Test")Environment.Exit(4);
                    if(stage++==0)Go("/studio/"); else Environment.Exit(0);
                }
            };
            Go("/");
        } catch(Exception) {
            if(smoke)Environment.Exit(5);
            if(web==current)Home("Could not initialize the Microsoft Edge WebView2 runtime.");
        }
    }
    Bloodjango(string mode) {
        smoke=mode=="--smoke";
        Text="Bloodjango Desktop";
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        Font=new Font("Segoe UI",10);
        StartPosition=FormStartPosition.CenterScreen;
        ClientSize=new Size(1200,780);
        MinimumSize=new Size(965,540);
        bar.BackColor=Color.FromArgb(16,54,50);
        bar.Dock=DockStyle.Top;
        bar.Padding=new Padding(16,12,12,12);
        bar.Height=62;
        bar.WrapContents=false;
        address.Width=400;
        body.Dock=DockStyle.Fill;
        body.BackColor=Color.FromArgb(245,248,246);
        hint.TextAlign=ContentAlignment.MiddleCenter;
        hint.Dock=DockStyle.Fill;
        hint.Font=new Font("Segoe UI",15);
        hint.ForeColor=bar.BackColor;
        body.Controls.Add(hint);
        Controls.Add(body); Controls.Add(bar);
        Shown+=delegate {
            Home("Open your workspace\n\nEnter a trusted HTTPS address above, or start the local server and choose Local inventory.");
            if(smoke || mode=="--local")Connect(Local);
        };
    }
    [STAThread] static int Main(string[] args) {
        var mode=args.Length>0?args[0]:"";
        if(mode=="--check") {
            foreach(var url in new[]{"http://example.org","https://bad@host","file:///a","http://127.0.0.1:8878","https://a.org/abc","https://test.org:65536","https://x?key=a"})
                if(Valid(url))return 1;
            return Valid(Local)&&Valid("https://test.example.org:8443")?0:1;
        }
        Application.EnableVisualStyles();
        Application.Run(new Bloodjango(mode));
        return mode=="--smoke"?2:0;
    }
}
