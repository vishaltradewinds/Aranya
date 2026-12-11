const CACHE="aranya-v5"
const APP_SHELL=["/","/manifest.webmanifest"]
self.addEventListener("install",event=>event.waitUntil(caches.open(CACHE).then(c=>c.addAll(APP_SHELL))))
self.addEventListener("activate",event=>event.waitUntil((async()=>{for(const key of await caches.keys())if(/^aranya-v\d+$/.test(key)&&key!==CACHE)await caches.delete(key);await self.clients.claim()})()))
self.addEventListener("fetch",event=>{
  const request=event.request
  const url=new URL(request.url)
  // Cache only the neutral public entry, never departmental/economy workspaces or API data.
  if(request.method!=="GET" || request.headers.has("Authorization") || url.origin!==self.location.origin) return
  if(url.pathname!=="/" || url.search || request.mode!=="navigate") return
  event.respondWith(fetch(request).catch(()=>caches.match("/")))
})
