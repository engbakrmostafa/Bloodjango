package org.bloodjango.mobile;

import android.app.Activity;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.view.*;
import android.webkit.*;
import android.widget.*;
import java.io.*;
import java.net.URL;
import javax.net.ssl.HttpsURLConnection;
import org.json.*;

public final class MainActivity extends Activity {
    private LinearLayout root;
    private WebView web;
    private ScrollView list;
    private String origin;
    private int generation;

    private TextView text(String value, int size) {
        TextView t = new TextView(this);
        t.setText(value); t.setTextSize(size);
        t.setTextColor(Color.rgb(17,54,47)); t.setPadding(28,16,28,16);
        return t;
    }
    private Button action(String name, View.OnClickListener listener) {
        Button button = new Button(this);
        button.setText(name); button.setAllCaps(false); button.setOnClickListener(listener);
        return button;
    }
    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        getWindow().setFlags(WindowManager.LayoutParams.FLAG_SECURE,WindowManager.LayoutParams.FLAG_SECURE);
        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setFitsSystemWindows(true);root.setBackgroundColor(0xfff3f7f5);
        setContentView(root);
        root.addView(text("Bloodjango",31));
        root.addView(text("Enter your trusted workspace HTTPS origin. Check the domain before signing in.",16));
        EditText field = new EditText(this);
        field.setHint("https://inventory.example.org");
        field.setSingleLine(true);field.setInputType(17);
        root.addView(field);
        root.addView(action("Connect", v -> {
            String value = field.getText().toString().trim().replaceFirst("/$","");
            if (!value.matches("https://[a-z0-9][a-z0-9.-]+(:[0-9]{2,5})?")) {
                field.setError("Use an HTTPS origin without a path");return;
            }
            origin=value;
            CookieManager.getInstance().removeAllCookies(done -> openWorkspace());
        }));
    }

    private void openWorkspace() {
        root.removeAllViews();
        web=new WebView(this);
        WebSettings settings=web.getSettings();
        settings.setJavaScriptEnabled(true);settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);settings.setAllowContentAccess(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web,false);
        web.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView view,WebResourceRequest request) {
                return !request.getUrl().toString().startsWith(origin+"/");
            }
        });
        LinearLayout bar=new LinearLayout(this);
        bar.addView(action("Workspace",v->showWeb("/")));
        bar.addView(action("Native list",v->refreshList()));
        bar.addView(action("Studio",v->showWeb("/studio/")));
        root.addView(bar);
        root.addView(web,new LinearLayout.LayoutParams(-1,0,1));
        list=new ScrollView(this);
        root.addView(list,new LinearLayout.LayoutParams(-1,0,1));
        showWeb("/");
    }

    private void showWeb(String path) {
        generation++;list.removeAllViews();list.setVisibility(View.GONE);
        web.setVisibility(View.VISIBLE);web.loadUrl(origin+path);
    }
    private void refreshList() {
        final int request=++generation;
        final String cookies=CookieManager.getInstance().getCookie(origin+"/");
        if(cookies==null){showWeb("/");return;}
        web.setVisibility(View.GONE);list.setVisibility(View.VISIBLE);list.removeAllViews();
        list.addView(text("Loading…",18));
        new Thread(()->{
            HttpsURLConnection conn=null;
            try {
                conn=(HttpsURLConnection)new URL(origin+"/api/screen").openConnection();
                conn.setRequestProperty("Cookie",cookies);
                conn.setInstanceFollowRedirects(false);conn.setUseCaches(false);
                conn.setReadTimeout(12000);conn.setConnectTimeout(6000);
                if(conn.getResponseCode()!=200)throw new IOException();
                StringBuilder data=new StringBuilder();
                try(BufferedReader reader=new BufferedReader(new InputStreamReader(conn.getInputStream(),"UTF-8"))){
                    char[] buf=new char[4096];int count;
                    while((count=reader.read(buf))!=-1){
                        data.append(buf,0,count);if(data.length()>2000000)throw new IOException();
                    }
                }
                JSONObject response=new JSONObject(data.toString());
                if(!"bloodjango.screen/1".equals(response.optString("format")))throw new IOException();
                JSONObject layout=response.getJSONObject("screen").getJSONObject("layout");
                JSONArray rows=response.getJSONObject("items").getJSONArray("rows");
                JSONArray columns=layout.getJSONArray("columns");
                boolean rtl=getResources().getConfiguration().getLayoutDirection()==View.LAYOUT_DIRECTION_RTL;
                String[] cards=new String[rows.length()];
                for(int i=0;i<rows.length();i++){
                    JSONObject row=rows.getJSONObject(i);
                    StringBuilder card=new StringBuilder();
                    for(int j=0;j<columns.length();j++){
                        String field=columns.getString(j);
                        JSONArray labels=layout.getJSONObject("labels").optJSONArray(field);
                        String label=labels==null?"":labels.optString(rtl?1:0);
                        String value=row.getString(field);
                        JSONArray fields=response.getJSONObject("screen").getJSONArray("fields");
                        for(int k=0;k<fields.length();k++){
                            JSONObject f=fields.getJSONObject(k);
                            if(f.getString("name").equals(field)&&f.getString("kind").equals("money"))
                                value=new java.math.BigDecimal(value).movePointLeft(2).toPlainString();
                        }
                        if(j>0)card.append("\n");
                        card.append(label.isEmpty()?field:label).append("  ").append(value);
                    }
                    cards[i]=card.toString();
                }
                runOnUiThread(()->{
                    if(generation!=request)return;
                    list.removeAllViews();
                    LinearLayout panel=new LinearLayout(this);panel.setOrientation(LinearLayout.VERTICAL);
                    panel.addView(text(layout.optString(rtl?"title_ar":"title"),26));
                    panel.addView(text("Showing "+cards.length+" records · read only",14));
                    for(String value:cards){
                        TextView t=text(value,16);t.setBackgroundColor(Color.WHITE);
                        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.setMargins(18,8,18,8);panel.addView(t,lp);
                    }
                    list.addView(panel);
                });
            } catch(Exception e){
                runOnUiThread(()->{if(generation==request)showWeb("/");});
            } finally{if(conn!=null)conn.disconnect();}
        }).start();
    }
    @Override protected void onStop(){
        super.onStop();if(list!=null&&list.getVisibility()==View.VISIBLE)showWeb("/");
    }
    @Override protected void onDestroy(){
        generation++;if(web!=null)web.destroy();super.onDestroy();
    }
}
