"use strict";
const extraLabels={
  lost:["Lost your authenticator?","فقدت تطبيق المصادقة؟"],scan:["Scan with your authenticator","امسح الرمز بتطبيق المصادقة"],
  keep:["Store your private recovery key offline. It works once with your password.","احفظ مفتاح الاسترداد في مكان آمن. يُستخدم مرة واحدة مع كلمة المرور."],
  recorded:["I saved my recovery key","حفظت مفتاح الاسترداد"],rotate:["New recovery key","مفتاح استرداد جديد"],close:["Close","إغلاق"],
  coach:["Studio assistant","مساعد الاستوديو"],intro:["Describe a new layout, rule, field or report. Review the proposal before it changes anything.","صف الشكل أو القاعدة أو الحقل أو التقرير المطلوب. راجع الاقتراح قبل تطبيقه."],
  consent:["Share this prompt, field names, types and column order with OpenAI.","أوافق على إرسال الطلب وأسماء الحقول وأنواعها وترتيبها إلى OpenAI."],
  suggest:["Ask for a proposal","اقترح تغييرًا"],provider:["Provider and model","المزوّد والنموذج"],model:["Model","النموذج"],discover:["Load saved provider’s models","تحميل نماذج المزوّد المحفوظ"],forget:["Remove stored key","حذف المفتاح المحفوظ"],
  logic:["Business rules","قواعد العمل"],reject:["Reject writes matching any rule. Money uses minor units.","ارفض أي عملية تطابق قاعدة. القيم المالية بالقروش."],addRule:["Add to draft","إضافة للمسودة"],
  database:["Database fields","حقول قاعدة البيانات"],permanent:["New columns start at zero. Applying a migration is permanent.","يبدأ الحقل الجديد بصفر. الإضافة دائمة."],
  inspect:["Preview migration","معاينة الترحيل"],verify:["Type the field name to confirm","اكتب اسم الحقل للتأكيد"],commit:["Add column","إضافة الحقل"],
  automation:["Background jobs","مهام الخلفية"],runReport:["Queue catalog report","جدولة تقرير المخزون"],reload:["Refresh jobs","تحديث المهام"],
  transfer:["Workspace transfer","نقل بين المساحات"],onlyLayout:["Transfer a saved layout, public media links and rules. Review missing numeric columns one at a time.","انقل التصميم والوسائط والقواعد. راجع كل حقل رقمي ناقص قبل إضافته."],
  export:["Export design","تصدير التصميم"],import:["Import as private draft","استيراد كمسودة خاصة"],
  presentation:["Presentation","المظهر"],notice:["Announcement","إعلان"],image:["Public image URL","رابط صورة عامة"],video:["Public video URL","رابط فيديو عام"],
  review:["Review proposal","مراجعة الاقتراح"],unsavedFirst:["Save your current draft first.","احفظ المسودة الحالية أولًا."],
  stored:["A key is stored securely","يوجد مفتاح محفوظ"],missingKey:["No saved key","لا يوجد مفتاح محفوظ"],working:["Working…","جار العمل…"],
  first:["First sign-in? Leave the code empty to set up your authenticator.","أول دخول؟ اترك خانة الرمز فارغة لإعداد المصادقة."]
};
function loginFlow(){
  let challenge="";
  const form=$("login"), code=form.elements.code, submit=form.querySelector("button");
  $("hint").textContent=t("first");
  form.onsubmit=async e=>{
    e.preventDefault();submit.disabled=true;
    try{
      const data=challenge?{challenge,code:code.value}:Object.fromEntries(new FormData(form));
      const r=await api("/login","POST",data);
      if(r.ok){form.reset();$("qr").removeAttribute("src");$("backup").textContent="";location.replace(location.pathname);return}
      if(r.enroll){
        form.reset();challenge=r.challenge;
        $("credentials").hidden=true;
        for(const n of $("credentials").querySelectorAll("input"))n.disabled=true;
        $("setup").hidden=false;$("qr").src=r.qr;$("backup").textContent=r.recovery;
        $("secured").required=true;
      }
      $("hint").textContent=t("hint"); code.required=true;code.focus();
    }catch(e){toast(e.message)}
    finally{submit.disabled=false}
  };
  window.addEventListener("pagehide",()=>{form.reset();$("backup").textContent="";$("qr").removeAttribute("src")});
}
function keyFlow(){
  $("rotate").onclick=()=>$("keyDialog").showModal();
  $("closeKey").onclick=()=>$("keyDialog").close();
  $("keyDialog").onclose=()=>{$("fresh").value="";$("newKey").hidden=true;$("newKey").textContent="";$("keyError").textContent=""};
  $("keyForm").onsubmit=async e=>{e.preventDefault();try{
    const r=await api("/api/security/recovery","POST",{code:$("fresh").value});
    $("fresh").value="";$("newKey").hidden=false;$("newKey").textContent=r.recovery;
    $("keyError").textContent="";
  }catch(e){$("keyError").textContent=e.message}};
}
function renderMedia(){
 const node=$("hero"), key=JSON.stringify([layout.image,layout.video,layout.notice]);
 if(node.dataset.value===key)return;
 node.dataset.value=key;node.replaceChildren();
 if(layout.notice)node.append(el("p",layout.notice));
 for(const [k,tag] of [["image","img"],["video","video"]]){
   if(!layout[k]||!/^https:\/\//i.test(layout[k]))continue;
   const asset=el(tag);asset.src=layout[k];
   if(tag==="video"){asset.controls=true;asset.preload="none";asset.playsInline=true}else asset.alt=layout.notice||"";
   node.append(asset)
 }
 node.hidden=!node.childElementCount;
}
function drawRules(view){
 const container=$("rules");container.replaceChildren();
 (view.rules||[]).forEach((r,i)=>{
   const item=el("div",undefined,"ruleItem");
   item.append(el("b",r.field+" "+r.op+" "+r.value),el("p",r.message),button(t("delete"),()=>{view.rules.splice(i,1);drawRules(view);updateDraft()},"danger"));
   container.append(item)
 })
}
const control=(op,body={})=>api("/api/control/"+op,"POST",body);
function handle(id,event,fn){
 $(id)[event]=async ev=>{
   ev.preventDefault();const b=ev.target.tagName==="FORM"?ev.target.querySelector("button"):$(id);b.disabled=true;
   try{await fn(ev)}catch(e){toast(e.message)}finally{b.disabled=false}
 }
}
function showPlan(plan){
 $("databaseTools").open=true;$("field").value=plan.field.name;$("kind").value=plan.field.kind;
 $("statement").textContent=plan.statement;$("verify").value="";$("applyColumn").hidden=false;
 $("applyColumn").dataset.version=plan.version;$("applyColumn").scrollIntoView({block:"center"})
}
function renderJobs(rows){
 $("queue").replaceChildren();
 for(const row of rows.slice(0,6)){
    const entry=button(row.kind+" · "+row.status,async()=>{
      try{let job=await control("result",{id:row.job_id});$("result").hidden=false;
        $("result").textContent=JSON.stringify(job.result?.totals||job.result||job.status,null,2)
      }catch(e){toast(e.message)}
    });
    $("queue").append(entry)
 }
}
async function initConsole(){
 const provider=$("provider"); let proposal=null;
 function toggleProvider(){$("consentBox").hidden=provider.value!=="openai";$("secretBox").hidden=provider.value!=="openai";$("consent").checked=false}
 function loadSettings(s){
  provider.value=s.provider;$("model").value=s.model;$("secret").value="";
  $("keyState").textContent=t(s.has_key?"stored":"missingKey");toggleProvider()
 }
 provider.onchange=()=>{$("model").value="";$("secret").value="";$("models").replaceChildren();toggleProvider()};
 handle("settings","onsubmit",async()=>{
   const data={provider:provider.value,model:$("model").value.trim(),key:$("secret").value.trim()};
   $("secret").value="";loadSettings(await control("settings",data));toast(t("saved"))
 });
 handle("forget","onclick",async()=>{if(confirm(t("forget")+"?"))loadSettings(await control("settings",{provider:provider.value,model:$("model").value,clear:true}))});
 handle("discover","onclick",async()=>{
   const data=await control("models");
   $("models").replaceChildren(...data.models.map(id=>new Option(id,id)));
   if(data.models.length)$("model").value=data.models[0];
   $("model").focus()
 });
 handle("ask","onsubmit",async()=>{
    if(dirty)throw Error(t("unsavedFirst"));
    $("proposal").hidden=true;
    const prompt=$("prompt").value;
    $("chatLog").append(el("p",prompt,"mine"));$("send").textContent=t("working");
    try{
     proposal=await control("chat",{prompt,consent:$("consent").checked});
     $("prompt").value="";$("chatLog").append(el("p",proposal.answer));
     if(proposal.kind!=="none"){
       $("patch").textContent=JSON.stringify(proposal.layout||proposal.schema||{report:proposal.state},null,2);
       $("proposal").hidden=false
     }
    }finally{$("send").textContent=t("suggest");$("chatLog").scrollTop=$("chatLog").scrollHeight}
 });
 handle("accept","onclick",async()=>{
   if(dirty||proposal.version!==studioData.version)throw Error(t("unsavedFirst"));
   if(proposal.layout){applyDraft({...studioData,layout:proposal.layout});updateDraft();toast(t("unsaved"))}
   if(proposal.schema)showPlan(proposal.schema);
   if(proposal.kind==="report")await queue(proposal.state);
   $("proposal").hidden=true
 });
 for(const f of schema.fields)if(["integer","money","stock"].includes(f.kind))$("ruleField").add(new Option(f.name,f.name));
 handle("rule","onsubmit",async()=>{
   layout.rules.push({field:$("ruleField").value,op:$("op").value,value:Number($("threshold").value),message:$("message").value});
   drawRules(layout);updateDraft();$("rule").reset()
 });
 $("column").oninput=()=>$("applyColumn").hidden=true;
 handle("column","onsubmit",async()=>showPlan(await control("preview",{name:$("field").value,kind:$("kind").value})));
 handle("applyColumn","onsubmit",async()=>{
   if(dirty)throw Error(t("unsavedFirst"));
   await control("add",{version:$("applyColumn").dataset.version,name:$("field").value,kind:$("kind").value,confirm:$("verify").value});location.reload()
 });
 handle("export","onclick",async()=>{
   if(dirty)throw Error(t("unsavedFirst"));
   const design=await control("export"),a=el("a");a.download="Bloodjango-design.json";a.href=URL.createObjectURL(new Blob([JSON.stringify(design,null,2)],{type:"application/json"}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
 });
 handle("import","onchange",async()=>{
   if(dirty)throw Error(t("unsavedFirst"));const f=$("import").files[0];if(!f||f.size>100000)throw Error("Invalid file");
   const bundle=JSON.parse(await f.text());
   if(!confirm(t("import")+"?\n"+[bundle.layout?.image,bundle.layout?.video].filter(Boolean).join("\n")))return;
   const result=await control("import",{bundle,version:studioData.version});
   if(result.requires){
     showPlan(result.requires);
     toast(ar?"راجع الحقل. بعد إضافته أعد استيراد الملف.":"Review this column. After adding it, import the file again.");
     $("import").value="";return
   }
   applyDraft(result);render()
 });
 async function jobs(){renderJobs((await api("/api/control/status")).jobs)}
 async function queue(state){await control("job",{kind:"report",params:{state}});await jobs();toast(t("saved"))}
 handle("report","onclick",()=>queue("all"));handle("jobs","onclick",jobs);
 try{const state=await api("/api/control/status");loadSettings(state.ai);renderJobs(state.jobs)}catch(e){toast(e.message)}
}
