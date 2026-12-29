"""Version 3 release gates. Only synthetic data, secrets and fake cloud responses."""
import os
from pathlib import Path
import secrets,sys,shutil,tempfile,json,unittest,asyncio,time
from unittest.mock import patch
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
sandbox=tempfile.TemporaryDirectory()
for key in list(os.environ):
    if key.startswith("BJ_"):os.environ.pop(key)
os.environ["BJ_PROJECT"]=sandbox.name
shutil.copytree(root/"inventory",Path(sandbox.name)/"inventory")
import pyotp
from bloodjango import auth,cache,db,jobs,assistant,runtime,studio,web
from bloodjango.service import Resources
from aiohttp.test_utils import TestClient,TestServer

admin=dict(username="tester",role="admin")
reader=dict(username="reader",role="viewer")
db.migrate()
auth.create_user("tester","admin",secrets.token_urlsafe(25),pyotp.random_base32(),-1)

def put(resource,**values):
    return resource.act(admin,"create",{"fields":dict({"name":"Cable","sku":secrets.token_hex(6),"stock":9,"reorder":10,"price":25},**values)})

class Gates(unittest.TestCase):
    def setUp(self):self.resource=Resources(db.ready())

    def test_first_login_recovery_and_session_revocation(self):
        creds=dict(username="owner",password=secrets.token_urlsafe(22))
        auth.create_user("owner","admin",creds["password"],"",-1)
        with self.assertRaises(db.Problem):auth.browser_login(dict(creds,password="wrong"))
        first=auth.browser_login(creds)
        self.assertTrue(first["qr"].startswith("data:image/png;base64,"))
        def finish(body):
            with db.connect() as c:
                row=c.one("SELECT * FROM bj_challenges WHERE username='owner'")
                self.assertNotIn(body["recovery"],json.dumps(row))
            seed=runtime.reveal(row["secret"])
            code=pyotp.TOTP(seed).now()
            token=auth.confirm(body["challenge"],code)
            with self.assertRaises(db.Problem):auth.confirm(body["challenge"],code)
            with self.assertRaises(db.Problem):auth.login(**creds,code=code)
            return token
        t=finish(first)
        self.assertEqual(auth.browser_login(creds),{"otp":True})
        second=auth.browser_login(dict(creds,recovery=first["recovery"]))
        self.assertEqual(auth.identity(t)["username"],"owner")
        new=finish(second)
        self.assertNotEqual(first["recovery"],second["recovery"])
        with self.assertRaises(db.Problem):auth.identity(t)
        with self.assertRaises(db.Problem):auth.browser_login(dict(creds,recovery=first["recovery"]))
        self.assertEqual(auth.identity(new)["role"],"admin")

    def test_challenge_expiry_and_attempts(self):
        password=secrets.token_urlsafe(32)
        auth.create_user("waiting","viewer",password,"",-1)
        data=dict(username="waiting",password=password)
        body=auth.browser_login(data)
        for _ in range(5):
            with self.assertRaises(db.Problem):auth.confirm(body["challenge"],"invalid")
        with self.assertRaisesRegex(db.Problem,"expired"):auth.confirm(body["challenge"],"invalid")
        fresh=auth.browser_login(data)
        with patch("bloodjango.auth.time.time",return_value=time.time()+315):
            with self.assertRaisesRegex(db.Problem,"expired"):auth.confirm(fresh["challenge"],"123456")

    def test_encryption_and_upgrade(self):
        raw=pyotp.random_base32()
        with db.connect(True) as c:c.execute("UPDATE bj_users SET seed=? WHERE username='tester'",(raw,))
        db.migrate()
        with db.connect() as c:
            stored=c.one("SELECT seed FROM bj_users WHERE username='tester'")["seed"]
        self.assertNotIn(raw,stored)
        self.assertEqual(runtime.reveal(stored),raw)

    def test_query_orm_cache_invalidation(self):
        app=self.resource
        row=put(app)
        q=dict(q=row["sku"])
        a=app.act(reader,"query",q)
        count=cache.stats["hits"]
        self.assertEqual(a,app.act(reader,"query",q))
        self.assertGreater(cache.stats["hits"],count)
        app.act(admin,"adjust",dict(row,delta=3))
        self.assertEqual(app.act(reader,"query",q)["rows"][0]["stock"],12)
        with app.snapshot(reader) as r:
            query=r.objects.filter(stock__gte=1,sku__in=[row["sku"]])
            self.assertEqual(query.after(row["id"]-1).values("id").all(),[{"id":row["id"]}])
            self.assertEqual(query.aggregate("stock","name")[0]["total"],"12")
            with self.assertRaises(db.Problem):query.order_by("fake").all()
            with self.assertRaises(db.Problem):query.filter(unknown=1).all()
        self.assertEqual(app.act(reader,"objects",{"where":{"sku":row["sku"]},"sum":"stock"})[0]["total"],"12")

    def test_rules_rollback_transfer_and_media(self):
        r=self.resource
        row=put(r)
        head=r.studio(admin,"read",{})
        rule=dict(field="stock",op="lt",value=4,message="Minimum 4")
        invalid=dict(head["layout"],image="javascript:alert(1)")
        with self.assertRaises(db.Problem):r.studio(admin,"save",dict(head,layout=invalid))
        view=dict(head["layout"],image="https://example.org/logo.png",rules=[rule])
        draft=r.studio(admin,"save",dict(head,layout=view))
        bundle=studio.transfer(r,admin,"export",{})
        self.assertEqual(set(bundle),{"layout","format","schema"})
        with self.assertRaises(db.Problem):studio.transfer(r,admin,"import",dict(bundle=dict(bundle,schema="other"),version=draft["version"]))
        copied=studio.transfer(r,admin,"import",dict(bundle=bundle,version=draft["version"]))
        self.assertEqual(copied["state"],"draft")
        published=r.studio(admin,"publish",copied)
        with self.assertRaisesRegex(db.Problem,"Minimum"):put(r,stock=1)
        with self.assertRaisesRegex(db.Problem,"Minimum"):r.act(admin,"adjust",dict(row,delta=-7))
        with self.assertRaisesRegex(db.Problem,"Minimum"):
            r.act(admin,"batch.apply",dict(request_id=secrets.token_hex(12),reason="test",lines=[dict(id=row["id"],revision=1,delta=-7)]))
        self.assertEqual(r.act(reader,"get",row),row)
        r.studio(admin,"publish",r.studio(admin,"save",dict(published,layout=head["layout"])))

    def test_worker_claim_fencing_and_retry(self):
        with self.assertRaises(db.Problem):jobs.enqueue(reader,"check",{})
        key=jobs.enqueue(admin,"check",{})["id"]
        claim=jobs.claim()
        self.assertEqual(claim["job_id"],key)
        self.assertIsNone(jobs.claim())
        with db.connect(True) as c:c.execute("UPDATE bj_jobs SET available=0 WHERE job_id=?",(key,))
        self.assertTrue(jobs.once())
        self.assertEqual(jobs.inspect(admin,key)["attempts"],2)
        self.assertEqual(jobs.inspect(admin,key)["status"],"done")
        key=jobs.enqueue(admin,"report",{})["id"]
        with patch("bloodjango.jobs.execute",side_effect=RuntimeError("temporary")):jobs.once()
        self.assertEqual(jobs.inspect(admin,key)["status"],"queued")
        with db.connect(True) as c:c.execute("UPDATE bj_jobs SET available=0 WHERE job_id=?",(key,))
        jobs.once()
        self.assertEqual(jobs.inspect(admin,key)["status"],"done")

    def test_ai_secret_and_preview_only(self):
        key=secrets.token_hex(32)
        saved=assistant.save(admin,dict(provider="openai",key=key,model="fixture"))
        self.assertNotIn(key,repr(saved)+repr(assistant.current()))
        self.assertEqual(runtime.reveal(assistant.current()["secret"]),key)
        r=self.resource
        before=r.studio(admin,"read",{})
        text=json.dumps({"answer":"Proposed","change":{"kind":"layout","patch":{"accent":"blue"}}})
        async def fake(cfg,body):
            self.assertFalse(body["store"])
            self.assertNotIn(key,json.dumps(body))
            self.assertNotIn("username",body["input"])
            return {"output":[{"content":[{"type":"output_text","text":text}]}]}
        with patch("bloodjango.assistant.request",fake):
            with self.assertRaises(db.Problem):asyncio.run(assistant.assist(r,admin,"chat",dict(prompt="Blue")))
            result=asyncio.run(assistant.assist(r,admin,"chat",dict(prompt="Blue",consent=True)))
            self.assertEqual(result["layout"]["accent"],"blue")
        self.assertEqual(r.studio(admin,"read",{}),before)
        with self.assertRaises(db.Problem):assistant.proposal(r,before["layout"],'{"answer":"x","change":{"kind":"sql"}}')
        with self.assertRaises(db.Problem):assistant.save(reader,{"provider":"ollama"})
        assistant.save(admin,dict(provider="ollama",clear=True))

    def test_deploy_validation(self):
        with self.assertRaises(db.Problem):runtime.validate()
        with patch.dict(os.environ,BJ_ENV="production",BJ_ORIGIN="http://invalid"):
            with self.assertRaises(db.Problem):web.make_app(8877)

    def test_z_schema_approval_and_persistence(self):
        r=self.resource
        row=put(r)
        data=dict(name="cost",kind="money")
        preview=studio.preview_model(r.m,data)
        with self.assertRaises(db.Problem):studio.add_field(r,admin,data)
        with self.assertRaises(db.Problem):studio.add_field(r,reader,dict(data,confirm="cost",version=preview["version"]))
        studio.add_field(r,admin,dict(data,confirm="cost",version=preview["version"]))
        db.migrate()
        self.assertEqual(Resources(db.ready()).act(reader,"get",row)["cost"],0)
        with self.assertRaises(db.Problem):studio.add_field(r,admin,dict(data,confirm="cost",version=preview["version"]))

    def test_zz_portable_fields_require_review(self):
        r=self.resource
        if not any(f["name"]=="cost" for f in r.fields):
            cost=studio.preview_model(r.m,dict(name="cost",kind="money"))
            studio.add_field(r,admin,dict(cost["field"],confirm="cost",version=cost["version"]))
            r=Resources(db.ready())
        plan=studio.preview_model(r.m,dict(name="aisle",kind="integer"))
        studio.add_field(r,admin,dict(plan["field"],confirm="aisle",version=plan["version"]))
        r=Resources(db.ready())
        bundle=studio.transfer(r,admin,"export",{})
        self.assertEqual([item["name"] for item in bundle["extensions"]],["cost","aisle"])
        db.migrate()
        self.assertEqual(db.ready(),r.m)
        # A fresh destination has only the base columns. Preview must not change it.
        with tempfile.TemporaryDirectory() as dst:
            with patch.object(db,"STATE",Path(dst)):
                db.migrate()
                dest=Resources(db.ready())
                for name in ("cost","aisle"):
                    head=dest.studio(admin,"read",{})
                    body=dict(bundle=bundle,version=head["version"])
                    spec=studio.transfer(dest,admin,"import",body)["requires"]
                    self.assertEqual(spec["field"]["name"],name)
                    self.assertEqual(dest.m,db.ready())
                    studio.add_field(dest,admin,dict(spec["field"],confirm=name,version=spec["version"]))
                    dest=Resources(db.ready())
                self.assertEqual(studio.transfer(dest,admin,"import",body)["state"],"draft")
                self.assertEqual(dest.act(reader,"list",{}),[])
                with db.connect() as c:
                    for table in ("bj_users","bj_ai","bj_recovery","bj_sessions"):
                        self.assertEqual(c.all("SELECT * FROM "+table),[])
                bundle["extensions"][0]["kind"]="text"
                with self.assertRaises(db.Problem):studio.transfer(dest,admin,"import",body)

class WebGuards(unittest.IsolatedAsyncioTestCase):
    async def test_viewer_screen_and_403(self):
        client=TestClient(TestServer(web.make_app(8877)))
        await client.start_server()
        try:
            name="observer"
            secret=pyotp.random_base32()
            password=secrets.token_urlsafe(32)
            auth.create_user(name,"viewer",password,secret,-1)
            token=auth.login(name,password,pyotp.TOTP(secret).now())
            h={"Host":"127.0.0.1:8877","Origin":"http://127.0.0.1:8877","Cookie":"bj="+token,"X-CSRF":auth.csrf(token)}
            r=await client.get("/api/screen",headers=h)
            self.assertEqual((await r.json())["format"],"bloodjango.screen/1")
            for op in ("settings","add","chat","export","job"):
                self.assertEqual((await client.post("/api/control/"+op,headers=h,json={})).status,403)
        finally:await client.close()

if __name__=="__main__":unittest.main(verbosity=2)
