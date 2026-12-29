"""Database-backed background jobs. Only predefined read operations can run."""
import json,time,secrets
from .db import APP,connect,check,packed,ready,Problem

def enqueue(user,kind,payload):
    check(user["role"]=="admin","admin only",403)
    check(kind in ("low_stock","report","group","check") and type(payload) is dict and len(packed(payload))<=4096)
    key=secrets.token_hex(16)
    now=int(time.time())
    with connect(True) as c:
        check(c.one("SELECT COUNT(*) AS n FROM bj_jobs WHERE app=? AND status IN ('queued','running')",(APP,))["n"]<200,"queue full",429)
        c.execute("INSERT INTO bj_jobs VALUES (?,?,?,?,?,'queued',0,?,NULL,NULL,?)",(key,APP,kind,user["username"],packed(payload),now,now))
    return {"id":key,"status":"queued"}

def inspect(user,key=None):
    check(user["role"]=="admin","admin only",403)
    with connect() as c:
        if key:
            row=c.one("SELECT job_id,kind,status,attempts,result FROM bj_jobs WHERE job_id=? AND app=? AND actor=?",(key,APP,user["username"]))
            check(row,"job missing",404)
            row["result"]=json.loads(row["result"]) if row["result"] else None
            return row
        return c.all("SELECT job_id,kind,status,attempts,created FROM bj_jobs WHERE app=? AND actor=? ORDER BY created DESC LIMIT 30",(APP,user["username"]))

def claim():
    now=int(time.time())
    lease=secrets.token_hex(16)
    with connect(True) as c:
        c.execute("DELETE FROM bj_jobs WHERE app=? AND status IN ('done','failed') AND created<?",(APP,now-86400))
        c.execute("UPDATE bj_jobs SET status='failed',lease=NULL WHERE app=? AND status='running' AND available<=? AND attempts>=3",(APP,now))
        job=c.one("SELECT * FROM bj_jobs WHERE app=? AND status IN ('queued','running') AND available<=? AND attempts<3 ORDER BY created,job_id LIMIT 1",(APP,now))
        if job:
            c.execute("UPDATE bj_jobs SET status='running',attempts=attempts+1,available=?,lease=? WHERE job_id=?",(now+120,lease,job["job_id"]))
            job.update(lease=lease,attempts=job["attempts"]+1)
        return job

def execute(job):
    from .service import Resources
    with connect() as c:
        user=c.one("SELECT username,role FROM bj_users WHERE username=?",(job["actor"],))
    check(user and user["role"]=="admin","owner unavailable",403)
    resource=Resources(ready())
    params=json.loads(job["payload"])
    if job["kind"]=="check":return {"model":resource.m["model"],"ok":True}
    if job["kind"]=="group":
        with resource.snapshot(user) as r:return r.objects.filter(**params.get("where",{})).aggregate(params.get("field"),params.get("group"))
    if job["kind"]=="low_stock":params["state"]="low"
    params["limit"]=min(100,params.get("limit",50))
    return resource.act(user,"query",params)

def once():
    job=claim()
    if not job:return False
    try:
        value=packed(execute(job))
        check(len(value.encode())<=512000)
        status="done"
    except Exception as err:
        value=packed({"error":"request rejected" if isinstance(err,Problem) else "job failed"})
        status="failed" if isinstance(err,Problem) or job["attempts"]>=3 else "queued"
    with connect(True) as c:
        c.execute("UPDATE bj_jobs SET status=?,result=?,available=?,lease=NULL WHERE job_id=? AND lease=? AND status='running'",(status,value,int(time.time())+2**job["attempts"],job["job_id"],job["lease"]))
    return True

def worker(single=False):
    while True:
        found=once()
        if single:return
        if not found:time.sleep(1)
