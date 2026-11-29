"""Actual browser review proof, no deployment or native/mobile device claim."""
import json,shutil,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
out=Path(sys.argv[1]);manifest=json.loads((out/"manifest.json").read_text());rows=manifest["rows"]
assert len(rows)>=50 and len({r["experiment"] for r in rows})==7
assert all(r["source"]["archive_sha256"] and r["original"] for r in rows)
assert any(r["kind"]=="voxel" for r in rows) and any(r["kind"]=="held" for r in rows)
checks=[];errors=[]
with sync_playwright() as p:
    exe=shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
    browser=p.chromium.launch(executable_path=exe,args=["--no-sandbox","--enable-unsafe-swiftshader","--use-angle=swiftshader","--enable-webgl"])
    page=browser.new_page(viewport={"width":1536,"height":900},device_scale_factor=1)
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto((out/"viewer.html").resolve().as_uri(),wait_until="load",timeout=90000)
    page.wait_for_function("window.viewerReady === true",timeout=90000)
    def choose(row):
        for key in ("experiment","fixture","method","resolution"):page.locator("#"+key).select_option(str(row[key]))
        state=page.evaluate("window.viewerState");assert all(state[k]==str(row[k]) for k in ("experiment","fixture","method","resolution"))
        checks.append({"fixture":row["fixture"],"method":row["method"],"kind":state["kind"],"mode":state["mode"]})
    # Every archive selectable and one actual held row. Three-axis difference controls.
    for exp in sorted(set(r["experiment"] for r in rows)):
        choose(next(r for r in rows if r["experiment"]==exp and r["inferred"]))
    choose(next(r for r in rows if r["kind"]=="held"))
    row=next(r for r in rows if r["fixture"]=="tapered-bore" and r["method"]=="linear-loft" and r["resolution"]=="64")
    choose(row)
    for m in ("missing","extra","overlap","xor"):
        page.locator("#mode").select_option(m);assert page.evaluate("window.viewerState.mode")==m
    before=page.locator("#original").screenshot();box=page.locator("#original").bounding_box();page.mouse.move(box["x"]+box["width"]/2,box["y"]+box["height"]/2);page.mouse.down();page.mouse.move(box["x"]+box["width"]/2+95,box["y"]+box["height"]/2+40,steps=5);page.mouse.up()
    after=page.locator("#original").screenshot();assert before!=after
    page.locator("#reset").click();page.screenshot(path=str(out/"desktop.png"))
    page.set_viewport_size({"width":844,"height":390});page.wait_for_timeout(300);page.screenshot(path=str(out/"landscape.png"))
    page.set_viewport_size({"width":390,"height":844});page.wait_for_timeout(300);page.screenshot(path=str(out/"portrait.png"),full_page=True)
    assert not errors,errors
    browser.close()
(out/"browser-receipt.json").write_text(json.dumps({"scope":"real Chromium desktop and viewport simulations, not physical iOS","checks":checks,"orbit_changed_pixels":True,"page_errors":errors,"screenshots":["desktop.png","landscape.png","portrait.png"]},indent=2))
print("VIEWER_BROWSER_PASS",len(checks),flush=True)
