"""Opt-in comparison measurements with generated assets in a disposable browser."""
import argparse
import json
from pathlib import Path
import platform
import statistics
import tempfile
import threading

from playwright.sync_api import sync_playwright
from server import LocalServer
from test_viewer_compare import setup
from test_gallery import EDGE, OUT

# Measure browser frame intervals while the camera moves and clips play.
SAMPLE = """async frames => {
  const pane=document.querySelector('.compareWhole:not([hidden])')||document.querySelector('.comparePane');
  const rect=pane.getBoundingClientRect(), times=[];
  for(let i=0;i<frames+4;i++){
    await new Promise(done=>requestAnimationFrame(done));
    times.push(performance.now());
    pane.dispatchEvent(new WheelEvent('wheel',{clientX:rect.x+rect.width/2,
      clientY:rect.y+rect.height/2,deltaY:i%2?-15:15,bubbles:true,cancelable:true}));
  }
  return times.slice(4).map((v,i)=>v-times[i+3]);
}"""


def measure(page, hardware=False):
    session=page.context.new_cdp_session(page)
    def heap():
        session.send("HeapProfiler.collectGarbage")
        usage=session.send("Runtime.getHeapUsage")
        return round((usage["usedSize"]+usage.get("backingStorageSize",0))/2**20,1)
    page.wait_for_function("()=>document.querySelectorAll('.tile img[src]').length===3")
    page.wait_for_timeout(600)
    result={"beforeMiB":heap(),"samples":[],"cpu":platform.processor(),
            "renderer":page.evaluate("""()=>{
              const gl=document.querySelector('#model').getContext('webgl2');
              const ext=gl.getExtension('WEBGL_debug_renderer_info');
              return ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER)
            }""")}
    if hardware and any(name in result["renderer"].lower() for name in ("swiftshader","basic render","llvmpipe")):
        raise RuntimeError("Hardware acceleration unavailable: "+result["renderer"])
    for count in [1,2,3,3,3]:
        marks=page.locator(".compareMark")
        if page.locator(".picked").count()<count:
            marks.nth(count-1).click()
        timing=page.evaluate("""async count=>{
          const t=performance.now();
          document.querySelector('#compareOpen').click();
          let first;
          while(true){
            await new Promise(done=>requestAnimationFrame(done));
            const left=document.querySelectorAll('.compareInfo .download span').length;
            if(left<count && first===undefined){
              await new Promise(done=>requestAnimationFrame(done));
              first=performance.now()-t;
            }
            if(!left)break;
            if(performance.now()-t>30000)throw Error('Models timed out');
          }
          await new Promise(done=>requestAnimationFrame(done));
          return {firstMs:Math.round(first),readyMs:Math.round(performance.now()-t)};
        }""",count)
        assert not page.locator(".missingMap").count()
        timing.update(count=count,liveMiB=heap())
        if len(result["samples"])<3:
            play=page.locator(".comparePlayback:not([hidden]) button").first
            if play.count():
                play.click()
            elif page.locator(".clipStrip").count():
                page.locator(".clipStrip button").first.click()
            modes=["surface","wire"]
            if hardware and count==3:
                modes.extend(["sharedWire","sharedSurface"])
            for name in modes:
                if name=="sharedWire":
                    page.get_by_role("button",name="Shared scene",exact=True).click()
                if name in ("wire","sharedSurface"):
                    page.locator('#comparison [aria-label="Wireframe"]').click()
                intervals=page.evaluate(SAMPLE,120 if hardware else 21)
                timing[name+"FPS"]=round(1000/statistics.mean(intervals),1)
                timing[name+"MedianMs"]=round(statistics.median(intervals),1)
                timing[name+"P95Ms"]=round(sorted(intervals)[int((len(intervals)-1)*.95)],1)
                if name=="wire":
                    timing["wireMiB"]=heap()
        else:
            page.locator('#comparison [aria-label="Wireframe"]').click()
            page.wait_for_timeout(500)
            timing["wireMiB"]=heap()
        page.keyboard.press("Escape")
        page.wait_for_function("()=>!document.querySelector('#comparison canvas')")
        page.wait_for_timeout(300)
        timing["afterMiB"]=heap()
        result["samples"].append(timing)
        print(timing,flush=True)
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--gpu",action="store_true",help="Use the default GPU at 1920 × 1080.")
    args=parser.parse_args()
    width,height=(1920,1080) if args.gpu else (1280,720)
    with tempfile.TemporaryDirectory() as t,sync_playwright() as pw:
        root=Path(t)/"test"
        setup(root/"assets",384)
        with LocalServer(root,0,profile=Path(t)/"settings") as server:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            browser=pw.chromium.launch(executable_path=str(EDGE),headless=True,
                    args=[] if args.gpu else ["--enable-unsafe-swiftshader","--use-angle=swiftshader"])
            try:
                page=browser.new_page(viewport={"width":width,"height":height})
                page.goto(server.url)
                data=measure(page,args.gpu)
                data.update(trianglesPerMesh=384**2,viewport=f"{width}x{height}")
                OUT.mkdir(exist_ok=True,parents=True)
                name="compare-perf-gpu.json" if args.gpu else "compare-perf.json"
                (OUT/name).write_text(json.dumps(data,indent=2))
                print(data["renderer"])
            finally:
                browser.close()
                server.shutdown()
