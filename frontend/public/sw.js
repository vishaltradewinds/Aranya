const CACHE="aranya-v4"
const APP_SHELL=["/","/manifest.webmanifest"]
self.addEventListener("install",event=>event.waitUntil(caches.open(CACHE).then(c=>c.addAll(APP_SHELL))))
self.addEventListener("activate",event=>event.waitUntil(self.clients.claim()))
self.addEventListener("fetch",event=>{
  const request=event.request
  const url=new URL(request.url)
  // Never substitute public cached HTML for scoped, authenticated or API data.
  if(request.method!=="GET" || request.headers.has("Authorization") || url.origin!==self.location.origin) return
  if(url.pathname!=="/" || url.search || request.mode!=="navigate") return
  event.respondWith(fetch(request).catch(()=>caches.match("/")))
})
