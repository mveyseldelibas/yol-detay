"""Yol Detay tanitim videosu: basliksiz Chrome (CDP), 1280x720 kareler -> MP4 (H.264, 15 fps) ve GIF.
Kullanim: python video.py URL KARE_KLASORU CIKTI_KLASORU
Sayfa yerel sunucudan acilir (python -m http.server -d web)."""
import asyncio, base64, glob, json, os, subprocess, sys

import aiohttp
import cv2
import numpy as np
from PIL import Image

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9341
URL, OUT, SON = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(OUT, exist_ok=True); os.makedirs(SON, exist_ok=True)
for f in glob.glob(os.path.join(OUT, "k*.png")): os.remove(f)
ud = os.path.join(os.path.dirname(os.path.abspath(OUT)), "chrome_profil_yd")
p = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={PORT}", f"--user-data-dir={ud}", "--window-size=1280,720",
                      "--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist", "--no-first-run", "about:blank"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
FPS = 15


async def ana():
    async with aiohttp.ClientSession() as s:
        for _ in range(50):
            try:
                h = await (await s.get(f"http://127.0.0.1:{PORT}/json")).json(); break
            except Exception:
                await asyncio.sleep(0.3)
        ws_url = [x for x in h if x["type"] == "page"][0]["webSocketDebuggerUrl"]
        async with s.ws_connect(ws_url, max_msg_size=0) as ws:
            n = [0]

            async def cmd(m, **pr):
                n[0] += 1; i = n[0]; await ws.send_str(json.dumps({"id": i, "method": m, "params": pr}))
                async for msg in ws:
                    d = json.loads(msg.data)
                    if d.get("id") == i: return d

            async def ev(js):
                d = await cmd("Runtime.evaluate", expression=js, awaitPromise=True, returnByValue=True)
                return d.get("result", {}).get("result", {}).get("value")
            k = [0]

            async def kare(tekrar=1, bekle=0.05):
                await asyncio.sleep(bekle)
                await ev("new Promise(r=>{let t=0;const f=()=>(harita.loaded()&&harita.areTilesLoaded())||t++>60?r(1):setTimeout(f,80);f()})")
                for deneme in range(6):
                    d = await cmd("Page.captureScreenshot", format="png")
                    if "result" in d:
                        break
                    print("kare hatasi", k[0], str(d.get("error"))[:200], flush=True); await asyncio.sleep(1 + deneme)
                else:
                    raise RuntimeError("ekran goruntusu alinamadi")
                for _ in range(tekrar):
                    open(os.path.join(OUT, f"k{k[0]:04d}.png"), "wb").write(base64.b64decode(d["result"]["data"])); k[0] += 1

            async def git(hedef, adim, tut=0):
                """Kameradan hedefe dogrusal (zoom logaritmik zaten) adimlarla gecis; her adim bir kare."""
                bas = await ev("({c:harita.getCenter().toArray(),z:harita.getZoom(),b:harita.getBearing(),p:harita.getPitch()})")
                for i in range(1, adim + 1):
                    t = i / adim; t = t * t * (3 - 2 * t)
                    c = [bas["c"][j] + (hedef.get("c", bas["c"])[j] - bas["c"][j]) * t for j in range(2)]
                    z = bas["z"] + (hedef.get("z", bas["z"]) - bas["z"]) * t
                    b = bas["b"] + (hedef.get("b", bas["b"]) - bas["b"]) * t
                    pi = bas["p"] + (hedef.get("p", bas["p"]) - bas["p"]) * t
                    await ev(f"harita.jumpTo({{center:{json.dumps(c)},zoom:{z},bearing:{b},pitch:{pi}}})")
                    await kare(1)
                if tut: await kare(tut)

            async def alan(ad, kip="cizim"):
                await ev(f'(async()=>{{document.getElementById("alan").value="{ad}";await alanYukle("{ad}");'
                         f'kipSec("{kip}");}})()')

            await cmd("Page.enable"); await cmd("Runtime.enable")
            await cmd("Emulation.setDeviceMetricsOverride", width=1280, height=720, deviceScaleFactor=1, mobile=False)
            await cmd("Page.navigate", url=URL); await asyncio.sleep(3)
            await ev("new Promise(r=>{const f=()=>window.hazir?r(1):setTimeout(f,300);f()})"); await asyncio.sleep(2)
            # 1) Istanbul: genel gorunus -> Vatan/15 Temmuz Sehitler caddesi gecitlerine yaklas
            await ev("harita.jumpTo({center:[28.9585,41.0115],zoom:15.2,bearing:0,pitch:0})")
            await kare(int(FPS * 2.2), 1.5)
            await git({"c": [28.9532, 41.0163], "z": 18.45}, int(FPS * 3.5), int(FPS * 1.3))
            await git({"b": -28, "p": 48, "c": [28.9530, 41.0160]}, int(FPS * 2.2), int(FPS * 1.0))
            # 2) ayni yer, kaynaga gore renk
            await ev('kipSec("kaynak")'); await kare(int(FPS * 2.2), 0.6)
            # 3) bilgi penceresi
            # panelin (sol 360 px) disinda, pencerenin sigacagi bir noktadaki en genis yolu sec
            print("popup", await ev('(()=>{const fs=harita.queryRenderedFeatures({layers:["asfalt"]}).sort((a,b)=>b.properties.w-a.properties.w);'
                                    'const ic=p=>p.x>560&&p.x<1100&&p.y>330&&p.y<620;let c=null;'
                                    'for(const f of fs){const gs=f.geometry.type=="LineString"?[f.geometry.coordinates]:f.geometry.coordinates;'
                                    'for(const g of gs){for(let i=1;i<g.length&&!c;i++){const m=[(g[i-1][0]+g[i][0])/2,(g[i-1][1]+g[i][1])/2];'
                                    'if(ic(harita.project(m)))c=m;}}if(c)break;}'
                                    'harita.fire("click",{point:harita.project(c),lngLat:{lng:c[0],lat:c[1]}});'
                                    'return document.querySelector(".maplibregl-popup")?.innerText.slice(0,90)})()'))
            await kare(int(FPS * 2.8), 0.5)
            await ev("pop.remove()")
            # 4) Ankara Kizilay, cizim
            await alan("ankara"); await ev("harita.jumpTo({center:[32.8543,39.9208],zoom:17.0,bearing:0,pitch:0})")
            await kare(int(FPS * 0.6), 1.5)
            await git({"z": 18.1, "b": 20, "p": 40}, int(FPS * 2.4), int(FPS * 0.8))
            # 5) Izmir
            await alan("izmir"); await ev("harita.jumpTo({center:[27.1405,38.4325],zoom:17.3,bearing:-15,pitch:35})")
            await kare(int(FPS * 2.4), 1.5)
            # 6) Trabzon, kaynaga gore renk (cogu model tahmini)
            await alan("trabzon", "kaynak"); await ev("harita.jumpTo({center:[39.7225,41.0035],zoom:16.4,bearing:0,pitch:0})")
            await kare(int(FPS * 2.6), 1.5)
            print("kare", k[0], "sure", round(k[0] / FPS, 1), "sn")


try:
    asyncio.run(ana())
finally:
    p.terminate()

kareler = sorted(glob.glob(os.path.join(OUT, "k*.png")))
v = cv2.VideoWriter(os.path.join(SON, "yol-detay.mp4"), cv2.VideoWriter_fourcc(*"avc1"), FPS, (1280, 720))
for f in kareler:
    v.write(cv2.imread(f))
v.release()
# GIF: 640x360, 7.5 fps (her ikinci kare), tek palet
gif = [Image.open(f).convert("RGB").resize((640, 360), Image.LANCZOS) for f in kareler[::2]]
pal = gif[len(gif) // 3].quantize(colors=128, method=Image.Quantize.MEDIANCUT)
g2 = [im.quantize(palette=pal, dither=Image.Dither.NONE) for im in gif]
g2[0].save(os.path.join(SON, "yol-detay.gif"), save_all=True, append_images=g2[1:], duration=int(2000 / FPS), loop=0, optimize=True)
print("tamam", len(kareler))
