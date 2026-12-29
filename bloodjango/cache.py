"""Report cache, keyed by workspace, committed data version and permission scope."""
import json
import os
import threading
import time
from collections import OrderedDict
from functools import lru_cache

from .db import APP, fingerprint, packed
from .runtime import config,protect,reveal

_local=OrderedDict()
_lock=threading.Lock()
stats={"hits":0,"misses":0,"fallbacks":0}

@lru_cache(maxsize=1)
def remote():
    from redis import Redis
    return Redis.from_url(config("BJ_REDIS"),socket_timeout=0.4,socket_connect_timeout=0.4)

def cached(c,user,model,params,compute):
    ttl=min(300,max(0,int(os.getenv("BJ_CACHE_SECONDS","30"))))
    if not ttl: return compute()
    runtime=c.one("SELECT space,epoch FROM bj_runtime WHERE id=1")
    key="bj:3:"+fingerprint(packed([runtime,APP,model,user["username"],user["role"],params]))
    with _lock:
        hit=_local.get(key)
        if hit and hit[0]>time.monotonic():
            stats["hits"]+=1
            _local.move_to_end(key)
            return json.loads(hit[1])
    shared=bool(config("BJ_REDIS"))
    raw=None
    if shared:
        try:
            blob=remote().get(key)
            if blob:
                item=json.loads(reveal(blob.decode()))
                if item["key"]==key: raw=item["body"]
        except Exception:
            stats["fallbacks"]+=1
            shared=False
    if raw is None:
        stats["misses"]+=1
        result=compute()
        raw=packed(result)
        if len(raw.encode())>262144:return result
        if shared:
            try: remote().setex(key,ttl,protect(packed(dict(key=key,body=raw))))
            except Exception:stats["fallbacks"]+=1
    else:
        stats["hits"]+=1
        result=json.loads(raw)
    with _lock:
        _local[key]=(time.monotonic()+ttl,raw)
        while len(_local)>128:_local.popitem(last=False)
    return result
