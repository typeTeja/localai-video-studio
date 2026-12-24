import json
import re
import subprocess
from pathlib import Path
from typing import List, Optional

import httpx

from ..config import API_DIR, EMBED_MODEL, OLLAMA_FALLBACK_URL, OLLAMA_URL, SHARED_DIR


def extract_html(text: str) -> str:
    text = text.strip()
    fence = re.search(r"```(?:html)?\s*(<!doctype html.*?</html\s*>|<html.*?</html\s*>)\s*```", text, re.S | re.I)
    if fence:
        return fence.group(1).strip()
    raw = re.search(r"(<!doctype html.*?</html\s*>|<html.*?</html\s*>)", text, re.S | re.I)
    if raw:
        return raw.group(1).strip()
    return text


def is_remote_ollama() -> bool:
    return "127.0.0.1" not in OLLAMA_URL and "localhost" not in OLLAMA_URL


async def ollama_chat(model: str, messages: list, fmt: Optional[str] = None, temperature: float = 0.6, timeout: float = 120.0, num_ctx: Optional[int] = None) -> str:
    options: dict = {"temperature": temperature}
    if num_ctx:
        options["num_ctx"] = num_ctx
    payload: dict = {"model": model, "messages": messages, "stream": False, "options": options}
    if fmt:
        payload["format"] = fmt
    urls = [OLLAMA_URL]
    if OLLAMA_FALLBACK_URL and OLLAMA_FALLBACK_URL != OLLAMA_URL:
        urls.append(OLLAMA_FALLBACK_URL)
    last_err: Optional[Exception] = None
    for base in urls:
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(f"{base}/api/chat", json=payload)
                resp.raise_for_status()
                return resp.json().get("message", {}).get("content", "")
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"All Ollama nodes failed: {last_err}")


async def ollama_embed(text: str, model: str = EMBED_MODEL) -> Optional[List[float]]:
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.post(f"{OLLAMA_URL}/api/embed", json={"model": model, "input": text[:2000]})
            if r.status_code == 200:
                embs = r.json().get("embeddings") or []
                if embs and len(embs[0]) == 768:
                    return embs[0]
    except Exception:
        pass
    return None


async def generate_custom_threejs_html(prompt: str, storyboard: dict, width: int, height: int, duration: float, model: str, prev_error: Optional[str] = None, prev_code: Optional[str] = None) -> str:
    beats_json = json.dumps(storyboard.get("beats", []))
    title = storyboard.get("title", "3D Explainer")
    system_msg = f"""You are an expert Three.js WebGL developer. Write a single complete self-contained HTML file that renders a unique 3D animated scene matching the user's topic.
RULES:
1. Return ONLY raw HTML starting with <!doctype html> and ending with </html>.
2. Import Three.js as ES module: import * as THREE from '/three/three.module.js';
3. NO external CDN URLs, fonts, images, or OrbitControls.
4. Set renderer.setSize({width}, {height}) with preserveDrawingBuffer: true.
5. Expose deterministic window.renderAt = function(t) {{ ... }} calling renderer.render(scene, camera) and call window.renderAt(0); at the end.
Beats: {beats_json}
Title: {json.dumps(title)}"""
    if prev_error and prev_code:
        messages = [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": f"Topic: {prompt}"},
            {"role": "assistant", "content": prev_code},
            {"role": "user", "content": f"Fix this browser error and return only the corrected HTML:\n{prev_error}"},
        ]
    else:
        messages = [{"role": "system", "content": system_msg}, {"role": "user", "content": f"Topic: {prompt}\nDuration: {duration}s\nViewport: {width}x{height}"}]
    return extract_html(await ollama_chat(model, messages, temperature=0.45, timeout=150.0))


async def generate_custom_hyperframes_html(prompt: str, storyboard: dict, width: int, height: int, duration: float, model: str, prev_error: Optional[str] = None, prev_code: Optional[str] = None) -> str:
    beats_json = json.dumps(storyboard.get("beats", []))
    title = storyboard.get("title", "Motion Explainer")
    system_msg = f"""You are a motion graphics developer. Write a single self-contained HTML file rendering a kinetic motion-graphics video matching the topic.
RULES:
1. Return ONLY raw HTML starting with <!doctype html> and ending with </html>.
2. NO external CDN URLs or libraries. Pure HTML, CSS, inline SVG, vanilla JS.
3. Viewport exactly {width}x{height} (overflow: hidden).
4. Expose deterministic window.renderAt = function(t) {{ ... }} and call window.renderAt(0); at the end.
Beats: {beats_json}
Title: {json.dumps(title)}"""
    if prev_error and prev_code:
        messages = [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": f"Topic: {prompt}"},
            {"role": "assistant", "content": prev_code},
            {"role": "user", "content": f"Fix this browser error and return only the corrected HTML:\n{prev_error}"},
        ]
    else:
        messages = [{"role": "system", "content": system_msg}, {"role": "user", "content": f"Topic: {prompt}\nDuration: {duration}s\nViewport: {width}x{height}"}]
    return extract_html(await ollama_chat(model, messages, temperature=0.45, timeout=150.0))


def build_comfy_story_html(storyboard: dict, image_names: List[str], width: int, height: int, duration: float, beat_durations: Optional[List[float]] = None) -> str:
    safe_data = json.dumps(storyboard)
    safe_imgs = json.dumps(image_names)
    safe_durs = json.dumps(beat_durations or [])
    return f"""<!doctype html><html><head><meta charset="utf-8" /><style>
*{{box-sizing:border-box}}html,body{{margin:0;padding:0;width:{width}px;height:{height}px;overflow:hidden;background:#000;font-family:sans-serif}}
.slide{{position:fixed;inset:0;opacity:0;overflow:hidden}}.slide img{{width:100%;height:100%;object-fit:cover;transform-origin:center center}}
#vignette{{position:fixed;inset:0;pointer-events:none;background:linear-gradient(to bottom,rgba(0,0,0,.42) 0%,transparent 22%,transparent 60%,rgba(0,0,0,.78) 100%)}}
#hud{{position:fixed;inset:0;pointer-events:none;display:flex;flex-direction:column;justify-content:space-between;align-items:center;padding:54px 40px 104px}}
#badge{{background:rgba(15,23,42,.72);color:#fff;font-weight:800;font-size:26px;padding:10px 24px;border-radius:999px;text-transform:uppercase}}
#barWrap{{position:fixed;left:40px;right:40px;bottom:44px;height:7px;background:rgba(255,255,255,.28);border-radius:99px;overflow:hidden}}#bar{{height:100%;width:0%;background:#fff}}
</style></head><body><div id="slides"></div><div id="vignette"></div><div id="hud"><div id="badge"></div></div><div id="barWrap"><div id="bar"></div></div><script>
const DATA={safe_data},IMGS={safe_imgs},DURS={safe_durs},DURATION={duration},beats=DATA.beats||[];
const wrap=document.getElementById('slides'),badgeEl=document.getElementById('badge'),barEl=document.getElementById('bar');
const slideEls=IMGS.map((n,i)=>{{const d=document.createElement('div');d.className='slide';const im=document.createElement('img');im.src='/'+n;d.appendChild(im);wrap.appendChild(d);return{{div:d,img:im,dir:i%2===0?1:-1}}}});
const bounds=[];let acc=0;
for(let i=0;i<slideEls.length;i++){{const d=(DURS[i]&&DURS[i]>0)?DURS[i]:(DURATION/Math.max(1,slideEls.length));bounds.push([acc,acc+d,d]);acc+=d;}}
window.renderAt=function(t){{const p=Math.min(1,Math.max(0,t/DURATION));let idx=bounds.findIndex(b=>t>=b[0]&&t<b[1]);if(idx<0)idx=slideEls.length-1;
const [st,en,bd]=bounds[idx]||[0,DURATION,DURATION];const lt=Math.max(0,t-st),lp=Math.min(1,lt/Math.max(.1,bd));
slideEls.forEach((s,i)=>{{if(i===idx){{s.div.style.opacity='1';const sc=s.dir>0?1.02+.12*lp:1.14-.12*lp;const tx=s.dir*(-14+28*lp);s.img.style.transform=`scale(${{sc.toFixed(4)}}) translateX(${{tx.toFixed(1)}}px)`}}else if(i===idx-1&&lt<.35){{s.div.style.opacity=String(Math.max(0,1-lt/.35))}}else{{s.div.style.opacity='0'}}}});
const b=beats[idx]||{{heading:DATA.title,color:'#f97316'}};badgeEl.textContent=b.heading||DATA.title||'';barEl.style.width=`${{(p*100).toFixed(2)}}%`;barEl.style.background=b.color||'#f97316'}};window.renderAt(0);
</script></body></html>"""


def build_fallback_html(preset: str, storyboard: dict, width: int, height: int, duration: float) -> str:
    safe_data = json.dumps(storyboard)
    if preset == "zach-d-films":
        return f"""<!doctype html><html><head><meta charset="utf-8" /><style>html,body{{margin:0;overflow:hidden;background:#5da9f6;width:{width}px;height:{height}px;font-family:sans-serif}}canvas{{display:block}}#b{{position:fixed;top:54px;left:50%;transform:translateX(-50%);background:rgba(15,23,42,.75);color:#fff;font-weight:800;font-size:26px;padding:10px 24px;border-radius:999px}}</style></head><body><div id="b"></div><script type="module">
import * as THREE from '/three/three.module.js';
const DATA={safe_data},D={duration},beats=DATA.beats||[],r=new THREE.WebGLRenderer({{antialias:true,preserveDrawingBuffer:true}});r.setSize({width},{height});document.body.prepend(r.domElement);
const s=new THREE.Scene();s.background=new THREE.Color('#5da9f6');const c=new THREE.PerspectiveCamera(42,{width}/{height},.1,100);s.add(new THREE.AmbientLight(0xffffff,.8));const sun=new THREE.DirectionalLight(0xffffff,1.1);sun.position.set(6,10,8);s.add(sun);
const g=new THREE.Group();const body=new THREE.Mesh(new THREE.CylinderGeometry(.9,1.1,2.2,24),new THREE.MeshStandardMaterial({{color:'#f97316'}}));const head=new THREE.Mesh(new THREE.SphereGeometry(.75,24,24),new THREE.MeshStandardMaterial({{color:'#fde68a'}}));head.position.y=1.8;g.add(body,head);s.add(g);const bEl=document.getElementById('b');
window.renderAt=function(t){{const p=Math.min(1,Math.max(0,t/D)),i=Math.min(beats.length-1,Math.floor(p*beats.length)),bt=beats[i]||{{}};bEl.textContent=bt.heading||DATA.title||'';c.position.set(Math.sin(p*4)*5,1.6,6.2);c.lookAt(0,.5,0);g.rotation.y=p*Math.PI*2;r.render(s,c)}};window.renderAt(0);
</script></body></html>"""
    return f"""<!doctype html><html><head><meta charset="utf-8" /><style>*{{box-sizing:border-box}}html,body{{margin:0;width:{width}px;height:{height}px;overflow:hidden;font-family:sans-serif;background:#0b0a0a;color:#f8fafc}}#s{{display:flex;align-items:center;justify-content:center;width:100%;height:100%;padding:64px}}#c{{width:88%;padding:56px;border-radius:28px;background:#141211;border:2px solid #2a2420}}#t{{font-size:20px;font-weight:700;color:#f97316;margin-bottom:16px}}h1{{font-size:58px;margin:0 0 18px}}p{{font-size:30px;color:#d6d3d1;margin:0}}</style></head><body><div id="s"><div id="c"><div id="t"></div><h1 id="h"></h1><p id="p"></p></div></div><script>
const D={duration},DATA={safe_data},beats=DATA.beats||[];const tEl=document.getElementById('t'),hEl=document.getElementById('h'),pEl=document.getElementById('p');
window.renderAt=function(t){{const bd=D/Math.max(1,beats.length),i=Math.min(beats.length-1,Math.floor(t/bd)),b=beats[i]||{{}};tEl.textContent=DATA.title||'';hEl.textContent=b.heading||'';pEl.textContent=b.caption||''}};window.renderAt(0);
</script></body></html>"""


def run_render_sync(html_path: Path, out_mp4: Path, width: int, height: int, fps: int, duration: float):
    return subprocess.run(
        ["node", str(API_DIR / "render.mjs"), str(html_path), str(out_mp4), str(width), str(height), str(fps), f"{duration:.2f}"],
        cwd=str(SHARED_DIR), capture_output=True, text=True, timeout=360,
    )
