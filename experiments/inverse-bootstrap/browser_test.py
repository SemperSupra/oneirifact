"""Actual browser and evidence checks for the research viewer."""
import json,shutil,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
p=Path(sys.argv[1]);r=json.loads((p/"receipt.json").read_text());e=json.loads((p/"edit-receipt.json").read_text())
assert r["glb"]["shared"]["mesh_nodes"]==r["detected_components"]
assert r["glb"]["shared"]["unique_mesh_indices"]<=r["prototype_definitions"]
assert r["cohort_references_changed"]==len(e["targeted"])
assert e["unrelated_geometry_and_instance_bytes_unchanged"]
assert e["before"]==e["rollback"]
errors=[];checks=[]
with sync_playwright() as pw:
    exe=shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
    browser=pw.chromium.launch(executable_path=exe,args=["--no-sandbox","--enable-unsafe-swiftshader","--use-angle=swiftshader","--enable-webgl"])
    page=browser.new_page(viewport={"width":1536,"height":900})
    page.on("pageerror",lambda exc:errors.append(str(exc)))
    page.goto((p/"viewer.html").resolve().as_uri(),wait_until="load")
    page.wait_for_function("window.viewerReady === true",timeout=60000)
    for m in ("Independent fit","Shared prototypes","Cohort replacement","Single-instance fork"):
        page.locator("#method").select_option(m)
        state=page.evaluate("window.viewerState")
        assert state["method"]==m
        checks.append(m)
    page.locator("#method").select_option("Shared prototypes")
    page.locator("#mode").select_option("xor")
    page.screenshot(path=str(p/"browser-shared.png"))
    page.locator("#method").select_option("Cohort replacement")
    page.screenshot(path=str(p/"browser-replaced.png"))
    assert not errors,errors
    browser.close()
(p/"browser-receipt.json").write_text(json.dumps({"scope":"actual Chromium viewport; not physical device","checks":checks,"errors":errors},indent=2))
