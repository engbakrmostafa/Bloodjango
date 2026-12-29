"""Bounded, loopback-only comparison. Never accepts a target host or existing database."""
import argparse, asyncio, json, math, os, secrets, shutil, socket, subprocess, sys, tempfile, time
from pathlib import Path
import platform
from contextlib import ExitStack
import aiohttp
import django
import pyotp

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
ROWS=10000
COLUMNS=("id","revision","sku","name","stock","reorder","price")

def sample(i):
    return dict(zip(COLUMNS,(i,1,f"P{i:05d}",f"Part {i}",i%40,3,1200+i)))

def start_django(port):
    from django.conf import settings
    from bloodjango import db
    database={"ENGINE":"django.db.backends.sqlite3","NAME":db.STATE/"local.sqlite3"}
    if db.PG:
        from psycopg.conninfo import conninfo_to_dict
        options=conninfo_to_dict(db.PG)
        database=dict(ENGINE="django.db.backends.postgresql",NAME=options["dbname"],USER=options["user"],PASSWORD=options["password"],HOST=options["host"],PORT=options["port"],OPTIONS={"pool":{"min_size":1,"max_size":12,"timeout":8}})
    settings.configure(SECRET_KEY=secrets.token_urlsafe(48),DEBUG=False,ROOT_URLCONF=__name__,INSTALLED_APPS=[],ALLOWED_HOSTS=["127.0.0.1"],DATABASES={"default":database})
    django.setup()
    from django.db import models,transaction
    from django.db.models import F,Count,Sum
    from django.urls import path
    from django.http import JsonResponse
    from django.core.asgi import get_asgi_application
    import uvicorn
    from bloodjango import auth,cache
    m=db.ready()
    class Product(models.Model):
        revision=models.BigIntegerField()
        sku=models.TextField()
        name=models.TextField()
        stock=models.BigIntegerField()
        reorder=models.BigIntegerField()
        price=models.BigIntegerField()
        class Meta:
            db_table="record_product"
            app_label="sample"
    def report():
        with transaction.atomic():
            rows=Product.objects.filter(stock__lte=F("reorder"))
            agg=rows.aggregate(records=Count("*"),units=Sum("stock"),worth=Sum(F("stock")*F("price")))
            return dict(rows=list(rows.values().order_by("-id")[:50]),related={},limit=50,offset=0,more=agg["records"]>50,totals=dict(records=agg["records"],low=agg["records"],units=str(agg["units"]),worth=str(agg["worth"])))
    def view(req,pk=None):
        try:user=auth.identity(req.COOKIES.get("bj"))
        except db.Problem:return JsonResponse({"error":"login"},status=401)
        if pk is not None:
            result=Product.objects.values().get(pk=pk)
        elif int(os.environ["BJ_CACHE_SECONDS"]):
            with db.connect() as c:result=cache.cached(c,user,m,{"state":"low"},report)
        else:result=report()
        return JsonResponse(result)
    global urlpatterns
    urlpatterns=[path("api/product/<int:pk>",view),path("api/product/query",view)]
    uvicorn.run(get_asgi_application(),host="127.0.0.1",port=port,access_log=False,log_level="error",workers=1)

def seed():
    from bloodjango import db,auth
    db.migrate()
    with db.connect(True) as c:
        sql="INSERT INTO record_product (id,revision,sku,name,stock,reorder,price) VALUES ("+",".join(["%s" if db.PG else "?"]*7)+")"
        c.db.cursor().executemany(sql,[tuple(sample(i).values()) for i in range(1,ROWS+1)])
    key=pyotp.random_base32()
    pwd=secrets.token_urlsafe(32)
    auth.create_user("bench","viewer",pwd,key,-1)
    return auth.login("bench",pwd,pyotp.TOTP(key).now())

async def exercise(port,token,clients,n):
    base=f"http://127.0.0.1:{port}/api/product/"
    low=[sample(i) for i in range(ROWS,0,-1) if i%40<=3]
    reference=dict(rows=low[:50],related={},offset=0,limit=50,more=True,totals=dict(records=len(low),low=len(low),units=str(sum(r["stock"] for r in low)),worth=str(sum(r["price"]*r["stock"] for r in low))))
    errors={}
    elapsed=[]
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=25),connector=aiohttp.TCPConnector(limit=clients),headers={"Cookie":"bj="+token}) as http:
        async def runner(start,end,step):
            for i in range(start,end,step):
                pk=1+((i*71)%ROWS)
                url=base+(str(pk) if i%5 else "query?state=low")
                then=time.perf_counter()
                try:
                    async with http.get(url,allow_redirects=False) as resp:
                        if resp.status!=200:raise RuntimeError(str(resp.status))
                        result=await resp.json()
                        if result!=(sample(pk) if i%5 else reference):raise RuntimeError("mismatch")
                except Exception as e:
                    tag=str(e) if type(e) is RuntimeError else type(e).__name__
                    errors[tag]=errors.get(tag,0)+1
                else:elapsed.append(1000*(time.perf_counter()-then))
        await asyncio.gather(*(runner(i,clients*2,clients) for i in range(clients)))
        if errors:raise RuntimeError(f"warmup errors {errors}")
        elapsed.clear()
        before=time.perf_counter()
        await asyncio.gather(*(runner(i,n,clients) for i in range(clients)))
        duration=time.perf_counter()-before
    elapsed.sort()
    return dict(success=len(elapsed),errors=errors,seconds=round(duration,3),rps=round(len(elapsed)/duration,1),
                **{"p"+str(p):round(elapsed[math.ceil(len(elapsed)*p/100)-1],2) if elapsed else None for p in (50,95,99)})

def serve(framework,token,args):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    cmd=[sys.executable,"manage.py","runserver","--port",str(port)] if framework=="bloodjango" else [sys.executable,__file__,"--child",str(port)]
    child=subprocess.Popen(cmd,cwd=ROOT,stdout=subprocess.DEVNULL)
    try:
        for _ in range(300):
            if child.poll() is not None:raise RuntimeError("server failed")
            try:
                with socket.create_connection(("127.0.0.1",port),timeout=.3):break
            except OSError:time.sleep(.1)
        return asyncio.run(exercise(port,token,args.clients,args.requests))
    finally:
        child.terminate()
        child.wait(timeout=10)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--child",type=int,help=argparse.SUPPRESS)
    p.add_argument("--clients",type=int,choices=(8,32,64,128),default=64)
    p.add_argument("--requests",type=int,default=2048)
    backend=p.add_mutually_exclusive_group()
    backend.add_argument("--postgres",action="store_true")
    backend.add_argument("--local-postgres",action="store_true",help="launch a disposable server with initdb and pg_ctl")
    p.add_argument("--cached",action="store_true")
    p.add_argument("--reverse",action="store_true")
    args=p.parse_args()
    if args.child:
        if not os.environ.get("BJ_LOAD_CHILD"):p.error("internal only")
        return start_django(args.child)
    if not args.clients<=args.requests<=20000:p.error("invalid request count")
    for key in list(os.environ):
        if key.startswith("BJ_"):del os.environ[key]
    from cryptography.fernet import Fernet
    with ExitStack() as cleanup:
        tmp=cleanup.enter_context(tempfile.TemporaryDirectory())
        shutil.copytree(ROOT/"inventory",Path(tmp)/"inventory")
        os.environ.update(BJ_PROJECT=tmp,BJ_APP="inventory",BJ_LOAD_CHILD="1",BJ_MASTER_KEY=Fernet.generate_key().decode(),BJ_CACHE_SECONDS="60" if args.cached else "0")
        container=None
        database_dir=None
        try:
            if args.local_postgres:
                with socket.socket() as sock:
                    sock.bind(("127.0.0.1",0))
                    port=sock.getsockname()[1]
                password=secrets.token_hex(24)
                tmpdir=Path(tmp)
                if os.name=="nt" and os.getenv("GITHUB_ACTIONS")=="true":
                    # initdb drops the administrator token on Windows. Inherit the
                    # runner checkout ACL instead of Python's admin-only temp ACL.
                    tmpdir=ROOT/(".pg-ci-"+secrets.token_hex(10))
                    tmpdir.mkdir(mode=0o755)
                    cleanup.callback(shutil.rmtree,tmpdir)
                pw=tmpdir/"password"
                pw.write_text(password,encoding="ascii")
                directory=str(tmpdir/"pgdata")
                subprocess.run(["initdb","-D",directory,"-U","postgres","--auth=scram-sha-256","--encoding=UTF8","--locale=C","--pwfile="+str(pw)],check=True,stdout=subprocess.DEVNULL)
                pw.unlink()
                options=f"-h 127.0.0.1 -p {port}" + ("" if os.name=="nt" else " -c unix_socket_directories=")
                subprocess.run(["pg_ctl","-D",directory,"-l",str(tmpdir/"pg.log"),"-o",options,"-w","start"],check=True,stdout=subprocess.DEVNULL)
                database_dir=directory
                os.environ["BJ_POSTGRES_DSN"]=f"dbname=postgres user=postgres password={password} host=127.0.0.1 port={port}"
            elif args.postgres:
                password=secrets.token_hex(22)
                docker_env={**os.environ,"POSTGRES_PASSWORD":password}
                name="bj-load-"+secrets.token_hex(8)
                container=subprocess.check_output(["docker","run","--rm","-d","--name",name,"--memory=1g","--cpus=4","-e","POSTGRES_PASSWORD","-p","127.0.0.1::5432","postgres:16-alpine"],env=docker_env,text=True).strip()
                port=int(subprocess.check_output(["docker","port",container,"5432/tcp"],text=True).strip().split(":")[-1])
                os.environ["BJ_POSTGRES_DSN"]=f"dbname=postgres user=postgres password={password} host=127.0.0.1 port={port}"
                import psycopg
                for i in range(60):
                    try:
                        with psycopg.connect(os.environ["BJ_POSTGRES_DSN"],connect_timeout=2):break
                    except psycopg.OperationalError:time.sleep(.5)
                else:raise RuntimeError("test database not ready")
            token=seed()
            from bloodjango import VERSION,db
            out=dict(host=platform.system(),python=platform.python_version(),django=django.get_version(),bloodjango=VERSION,clients=args.clients,requests=args.requests,cached=args.cached,db=db.DIALECT)
            order=["bloodjango","django"]
            if args.reverse:order.reverse()
            for engine in order:
                out[engine+"_http"]=serve(engine,token,args)
            print(json.dumps(out),flush=True)
            if any(out[key+"_http"]["errors"] for key in order):raise SystemExit(1)
        finally:
            if container or database_dir:
                if "bloodjango.db" in sys.modules:
                    from bloodjango import db
                    if db.pool.cache_info().currsize:db.pool().close()
            if database_dir:
                subprocess.run(["pg_ctl","-D",database_dir,"-m","fast","-w","stop"],check=True,stdout=subprocess.DEVNULL)
            if container:
                subprocess.run(["docker","stop","-t","3",container],check=True,stdout=subprocess.DEVNULL)

if __name__=="__main__":main()
