"""Declarative layouts, guarded rules, portable drafts and additive field changes."""
import operator,re
from urllib.parse import urlsplit
from .db import APP,check,connect,packed,plan,fingerprint
from .runtime import bump

OPS={"lt":operator.lt,"lte":operator.le,"gt":operator.gt,"gte":operator.ge,"eq":operator.eq}
DEFAULTS={"image":"","video":"","notice":"","rules":[]}

def extensions(view,m):
    for k,value in DEFAULTS.items():
        view.setdefault(k,[] if k=="rules" else value)
    for k in ("image","video"):
        url=view[k]
        check(type(url) is str and len(url)<=1024)
        if url:
            parsed=urlsplit(url)
            check(parsed.scheme=="https" and parsed.hostname and not parsed.username and
                  not parsed.password and not parsed.query and not parsed.fragment and
                  not re.search(r'[\s\\<>"]',url),"use a direct public HTTPS media URL without credentials or query")
    check(type(view["notice"]) is str and len(view["notice"])<=240,"invalid notice")
    rules=view["rules"]
    check(type(rules) is list and len(rules)<=12,"maximum 12 rules")
    numeric={f["name"] for f in m["fields"] if f["kind"] in ("integer","money","stock")}
    for r in rules:
        check(type(r) is dict and set(r)=={"field","op","value","message"} and
            isinstance(r["field"],str) and r["field"] in numeric and isinstance(r["op"],str) and
            r["op"] in OPS and type(r["value"]) is int and 0<=r["value"]<=999999999999999 and
            isinstance(r["message"],str) and 0<len(r["message"].strip())<=160,"invalid business rule")
    return view

def enforce(layout,row):
    for rule in layout.get("rules",[]):
        check(not OPS[rule["op"]](row[rule["field"]],rule["value"]),rule["message"],409)

def preview_model(m,d):
    name=d.get("name")
    kind=d.get("kind")
    check(type(name) is str and re.fullmatch("[a-z][a-z0-9_]{0,39}",name) and
        name not in {"id","revision","rowid","select","from","order","where","group","limit","table","index","returning"}
        and all(f["name"]!=name for f in m["fields"]),"choose a new lowercase column name")
    check(kind in ("integer","money"),"only additive numeric fields are supported")
    field=dict(kind=kind,name=name,unique=False,limit=999999999999999)
    updated=dict(m,fields=[*m["fields"],field])
    sql=plan("add","admin",updated)
    return {"field":field,"statement":sql,"version":fingerprint(packed(m))}

def add_field(resource,user,d):
    from .service import audit
    check(user["role"]=="admin","admin only",403)
    proposed=preview_model(resource.m,d)
    field=proposed["field"]
    check(d.get("confirm")==field["name"] and d.get("version")==proposed["version"],"review field first",409)
    with connect(True) as c:
        saved=c.one("SELECT definition FROM bj_models WHERE app=?",(APP,))
        check(fingerprint(saved["definition"])==proposed["version"],"reload schema",409)
        c.execute(proposed["statement"])
        c.execute("INSERT INTO bj_designs VALUES(?,?,?,?)",(APP,field["name"],packed(field),user["username"]))
        model=dict(resource.m,fields=[*resource.fields,field])
        c.execute("UPDATE bj_models SET definition=? WHERE app=?",(packed(model),APP))
        audit(c,user,"studio.add_field",detail=field)
        bump(c)
    return {"added":field["name"]}

def transfer(resource,user,op,d):
    from .service import check_layout
    check(user["role"]=="admin","admin only",403)
    signature=fingerprint(packed(resource.m))
    if op=="export":
        head=resource.studio(user,"read",{})
        bundle={"format":"bloodjango/v1","schema":signature,"layout":head["layout"]}
        with connect() as c:
            designed={x["field"] for x in c.all("SELECT field FROM bj_designs WHERE app=?",(APP,))}
        if designed:
            fields=[f for f in resource.fields if f["name"] in designed]
            base=dict(resource.m,fields=[f for f in resource.fields if f["name"] not in designed])
            bundle.update(format="bloodjango/v2",base=fingerprint(packed(base)),extensions=fields)
        return bundle
    bundle=d.get("bundle")
    if isinstance(bundle,dict) and bundle.get("format")=="bloodjango/v2":
        check(set(bundle)=={"format","base","schema","layout","extensions"},"invalid transfer")
        with connect() as c:
            designed={x["field"] for x in c.all("SELECT field FROM bj_designs WHERE app=?",(APP,))}
        base=dict(resource.m,fields=[f for f in resource.fields if f["name"] not in designed])
        check(fingerprint(packed(base))==bundle["base"],"different base model",409)
        fields=bundle["extensions"]
        check(type(fields) is list and 0<len(fields)<=64,"invalid extensions")
        model=base
        for field in fields:
            check(isinstance(field,dict),"invalid extension")
            spec=preview_model(model,field)
            check(packed(spec["field"])==packed(field),"invalid column definition")
            model=dict(model,fields=[*model["fields"],field])
        check(fingerprint(packed(model))==bundle["schema"] and model["fields"][:len(resource.fields)]==resource.fields,"different field order or schema",409)
        check_layout(bundle["layout"],model)
        if signature!=bundle["schema"]:
            return {"requires":preview_model(resource.m,model["fields"][len(resource.fields)])}
        bundle={"format":"bloodjango/v1","schema":signature,"layout":bundle["layout"]}
    check(type(bundle) is dict and set(bundle)=={"format","schema","layout"} and
        bundle["format"]=="bloodjango/v1" and bundle["schema"]==signature,"different schema or format",409)
    view=check_layout(bundle["layout"],resource.m)
    return resource.studio(user,"save",dict(version=d.get("version"),layout=view))
