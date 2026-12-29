#include <gtk/gtk.h>
#include <webkit2/webkit2.h>
#include <stdlib.h>
#include <string.h>

#define LOCAL "http://127.0.0.1:8877"
static GtkWidget *window, *stack, *address, *hint, *workspace, *domain;
static WebKitWebView *web;
static char *origin;
static gboolean smoke;
static int stage;

static gboolean valid(const char *url) {
    if (!strcmp(url,LOCAL)) return TRUE;
    const char *part = "[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?";
    char *pattern = g_strdup_printf("\\Ahttps://(?:%s\\.)*%s(?::[1-9][0-9]{0,4})?\\z",part,part);
    gboolean matches = strlen(url)<=255 && g_regex_match_simple(pattern,url,0,0);
    g_free(pattern);
    if (!matches) return FALSE;
    GUri *uri=g_uri_parse(url,G_URI_FLAGS_NONE,NULL);
    if (!uri) return FALSE;
    int port=g_uri_get_port(uri);
    g_uri_unref(uri);
    return port==-1 || (port>0 && port<=65535);
}

static void go(const char *route) {
    if (!web) return;
    char *url=g_strconcat(origin,route,NULL);
    webkit_web_view_load_uri(web,url);
    g_free(url);
}
static void inventory(void) { go("/"); }
static void studio(void) { go("/studio/"); }
static void refresh(void) { if(web) webkit_web_view_reload(web); }

static void disconnect_view(void) {
    WebKitWebView *old=web;
    web=NULL;
    if(old) gtk_widget_destroy(GTK_WIDGET(old));
    g_clear_pointer(&origin,g_free);
    gtk_label_set_text(GTK_LABEL(domain),"");
    gtk_entry_set_text(GTK_ENTRY(address),"");
    gtk_label_set_text(GTK_LABEL(hint),"Disconnected. Sign out in the workspace to revoke the server session.");
    gtk_stack_set_visible_child_name(GTK_STACK(stack),"home");
}
static gboolean policy(WebKitWebView *view,WebKitPolicyDecision *decision,
                        WebKitPolicyDecisionType type,gpointer data) {
    if(type==WEBKIT_POLICY_DECISION_TYPE_NAVIGATION_ACTION && view==web && origin) {
        WebKitNavigationAction *action=webkit_navigation_policy_decision_get_navigation_action(WEBKIT_NAVIGATION_POLICY_DECISION(decision));
        const char *url=webkit_uri_request_get_uri(webkit_navigation_action_get_request(action));
        if(url && g_str_has_prefix(url,origin) && url[strlen(origin)]=='/') return FALSE;
    } else if(type==WEBKIT_POLICY_DECISION_TYPE_RESPONSE &&
              webkit_response_policy_decision_is_mime_type_supported(WEBKIT_RESPONSE_POLICY_DECISION(decision))) {
        return FALSE;
    }
    webkit_policy_decision_ignore(decision);
    return TRUE;
}
static gboolean deny(WebKitWebView *view,WebKitPermissionRequest *request,gpointer data) {
    webkit_permission_request_deny(request);
    return TRUE;
}
static void no_download(WebKitWebContext *ctx,WebKitDownload *file,gpointer data) {
    webkit_download_cancel(file);
}
static gboolean failed(WebKitWebView *view,WebKitLoadEvent event,const char *uri,GError *err,gpointer data) {
    if (view!=web || g_error_matches(err,WEBKIT_NETWORK_ERROR,WEBKIT_NETWORK_ERROR_CANCELLED))return TRUE;
    if(smoke)exit(3);
    gtk_label_set_text(GTK_LABEL(domain),"Connection failed. Check the server, then reconnect.");
    return FALSE;
}
static void loaded(WebKitWebView *view,WebKitLoadEvent event,gpointer data) {
    if(!smoke || view!=web || event!=WEBKIT_LOAD_FINISHED) return;
    const char *url=webkit_web_view_get_uri(view);
    if(g_strcmp0(url,stage?LOCAL "/studio/":LOCAL "/")!=0) exit(4);
    if(stage++==0) studio(); else exit(0);
}

static void connect_to(const char *value) {
    if(web)return;
    char *input=g_ascii_strdown(value,-1);
    g_strstrip(input);
    size_t len=strlen(input);
    if(len && input[len-1]=='/')input[len-1]=0;
    if(!valid(input)) {
        g_free(input);
        gtk_label_set_text(GTK_LABEL(hint),"Enter an HTTPS address without a path.");
        return;
    }
    if (g_str_has_suffix(input,":443")) input[strlen(input)-4]=0;
    origin=input;
    WebKitWebContext *context=webkit_web_context_new_ephemeral();
    web=WEBKIT_WEB_VIEW(webkit_web_view_new_with_context(context));
    g_signal_connect(context,"download-started",G_CALLBACK(no_download),NULL);
    g_object_unref(context);
    WebKitSettings *settings=webkit_web_view_get_settings(web);
    webkit_settings_set_enable_developer_extras(settings,FALSE);
    webkit_settings_set_javascript_can_open_windows_automatically(settings,FALSE);
    webkit_settings_set_allow_file_access_from_file_urls(settings,FALSE);
    webkit_settings_set_allow_universal_access_from_file_urls(settings,FALSE);
    g_signal_connect(web,"decide-policy",G_CALLBACK(policy),NULL);
    g_signal_connect(web,"permission-request",G_CALLBACK(deny),NULL);
    g_signal_connect(web,"load-failed",G_CALLBACK(failed),NULL);
    g_signal_connect(web,"load-changed",G_CALLBACK(loaded),NULL);
    gtk_box_pack_start(GTK_BOX(workspace),GTK_WIDGET(web),TRUE,TRUE,0);
    gtk_label_set_text(GTK_LABEL(domain),origin);
    gtk_widget_show(GTK_WIDGET(web));
    gtk_stack_set_visible_child_name(GTK_STACK(stack),"workspace");
    inventory();
}
static void open_address(void){connect_to(gtk_entry_get_text(GTK_ENTRY(address)));}
static void open_local(void){connect_to(LOCAL);}
static GtkWidget *button(GtkWidget *parent,const char *label,GCallback fn) {
    GtkWidget *item=gtk_button_new_with_label(label);
    gtk_box_pack_start(GTK_BOX(parent),item,FALSE,FALSE,0);
    g_signal_connect(item,"clicked",fn,NULL);
    return item;
}
static void style(GtkWidget *item,const char *name) {
    gtk_style_context_add_class(gtk_widget_get_style_context(item),name);
}
int main(int argc,char **argv) {
    if(argc>1 && !strcmp(argv[1],"--check"))
        return !(valid(LOCAL)&&valid("https://inventory.example.org:443") &&
                 !valid("http://example.org")&&!valid("https://u@bad")&&!valid("https://local:65536")&&
                 !valid("https://x.org/path")&&!valid("file:///a")&&!valid("http://127.0.0.1:8878"));
    smoke=argc>1&&!strcmp(argv[1],"--smoke");
    gboolean local=smoke||(argc>1&&!strcmp(argv[1],"--local"));
    gtk_init(NULL,NULL);
    GtkCssProvider *css=gtk_css_provider_new();
    gtk_css_provider_load_from_data(css,
        ".page {background:#f5f8f6;color:#103632;} .bar {background:#103632;color:white;padding:12px;}"
        ".headline {font-size:26px;font-weight:bold;} .brand {font-size:17px;font-weight:bold;}"
        "button {padding:7px 14px;border-radius:7px;} .primary {background:#c9f391;color:#103632;border:0;font-weight:bold;}"
        "entry {padding:8px;}",-1,NULL);
    gtk_style_context_add_provider_for_screen(gdk_screen_get_default(),GTK_STYLE_PROVIDER(css),GTK_STYLE_PROVIDER_PRIORITY_APPLICATION);
    g_object_unref(css);
    window=gtk_window_new(GTK_WINDOW_TOPLEVEL);
    gtk_window_set_title(GTK_WINDOW(window),"Bloodjango Desktop");
    gtk_window_set_icon_name(GTK_WINDOW(window),"bloodjango-desktop");
    gtk_window_set_default_size(GTK_WINDOW(window),1200,780);
    g_signal_connect(window,"destroy",G_CALLBACK(gtk_main_quit),NULL);
    stack=gtk_stack_new();
    style(stack,"page");
    gtk_container_add(GTK_CONTAINER(window),stack);
    GtkWidget *home=gtk_box_new(GTK_ORIENTATION_VERTICAL,14);
    gtk_widget_set_halign(home,GTK_ALIGN_CENTER);
    gtk_widget_set_valign(home,GTK_ALIGN_CENTER);
    gtk_stack_add_named(GTK_STACK(stack),home,"home");
    GtkWidget *title=gtk_label_new("Bloodjango");
    style(title,"headline");
    gtk_box_pack_start(GTK_BOX(home),title,FALSE,FALSE,0);
    hint=gtk_label_new("Connect to your trusted HTTPS workspace or start the local inventory server.");
    gtk_box_pack_start(GTK_BOX(home),hint,FALSE,FALSE,0);
    address=gtk_entry_new();
    gtk_entry_set_placeholder_text(GTK_ENTRY(address),"https://inventory.example.org");
    gtk_entry_set_max_length(GTK_ENTRY(address),256);
    g_signal_connect(address,"activate",G_CALLBACK(open_address),NULL);
    gtk_box_pack_start(GTK_BOX(home),address,FALSE,FALSE,0);
    style(button(home,"Connect",G_CALLBACK(open_address)),"primary");
    button(home,"Local inventory",G_CALLBACK(open_local));
    workspace=gtk_box_new(GTK_ORIENTATION_VERTICAL,0);
    gtk_stack_add_named(GTK_STACK(stack),workspace,"workspace");
    GtkWidget *bar=gtk_box_new(GTK_ORIENTATION_HORIZONTAL,10);
    style(bar,"bar");
    gtk_box_pack_start(GTK_BOX(workspace),bar,FALSE,FALSE,0);
    GtkWidget *logo=gtk_label_new("Bloodjango");
    style(logo,"brand");
    gtk_box_pack_start(GTK_BOX(bar),logo,FALSE,FALSE,0);
    domain=gtk_label_new("");
    gtk_label_set_ellipsize(GTK_LABEL(domain),PANGO_ELLIPSIZE_MIDDLE);
    gtk_box_pack_start(GTK_BOX(bar),domain,TRUE,TRUE,0);
    style(button(bar,"Inventory",G_CALLBACK(inventory)),"primary");
    button(bar,"Studio",G_CALLBACK(studio));
    button(bar,"Reload",G_CALLBACK(refresh));
    button(bar,"Disconnect",G_CALLBACK(disconnect_view));
    gtk_widget_show_all(window);
    if(local)open_local();
    gtk_main();
    return smoke?2:0;
}
