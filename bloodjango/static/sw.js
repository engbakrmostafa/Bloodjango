// Cache only static resources. Auth, QR, chat and inventory are never stored here.
const NAME="bj-public-v4";
const files=["/static/icon-192.png","/static/console.css","/static/site.css","/static/console.js","/static/app.js"];
self.addEventListener("install",e=>e.waitUntil(caches.open(NAME).then(c=>c.addAll(files)).then(()=>self.skipWaiting())));
self.addEventListener("activate",e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith("bj-public-")&&k!==NAME).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener("fetch",e=>{
 if(e.request.method!=="GET")return;
 const u=new URL(e.request.url);if(u.origin!==location.origin)return;
 if(files.includes(u.pathname))e.respondWith(fetch(e.request).catch(()=>caches.match(e.request)));
 else if(e.request.mode==="navigate")e.respondWith(fetch(e.request).catch(()=>new Response("<!doctype html><meta name=viewport content='width=device-width'><title>Bloodjango</title><h2>Bloodjango</h2><p>Offline. Reconnect to view private records.</p><p dir=rtl>أعد الاتصال لعرض السجلات الخاصة.</p><a href='/'>Retry</a>",{headers:{"Content-Type":"text/html; charset=utf-8","Cache-Control":"no-store"}})));
});
