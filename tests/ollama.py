"""Live disposable Ollama adapter smoke test. No OpenAI key or real data."""
import asyncio,os,sys,shutil,tempfile,secrets
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
for key in list(os.environ):
    if key.startswith("BJ_"):os.environ.pop(key)
with tempfile.TemporaryDirectory() as project:
    os.environ["BJ_PROJECT"]=project
    shutil.copytree(root/"inventory",Path(project)/"inventory")
    from bloodjango import assistant,db,auth
    from bloodjango.service import Resources
    db.migrate()
    user=dict(username="fixture",role="admin")
    auth.create_user("fixture","admin",secrets.token_urlsafe(24),"",-1)
    app=Resources(db.ready())
    model="qwen3:0.6b"
    assistant.save(user,dict(provider="ollama",model=model))
    async def run():
        assert model in (await assistant.assist(app,user,"models",{}))["models"]
        before=app.studio(user,"read",{})
        reply=await assistant.assist(app,user,"chat",{"prompt":'Change only the accent to blue. Return {"answer":"Blue","change":{"kind":"layout","patch":{"accent":"blue"}}}.'})
        assert reply["layout"]["accent"]=="blue" and reply["version"]==before["version"]
        assert before==app.studio(user,"read",{})
        print("Local Qwen returned a validated layout proposal. The published layout is unchanged.")
    asyncio.run(run())
