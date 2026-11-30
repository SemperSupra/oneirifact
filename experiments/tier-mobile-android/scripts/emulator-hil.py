#!/usr/bin/env python3
"""Actual Android emulator SAF UI witness; no private graph or mock provider."""
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

apk, out = map(pathlib.Path, sys.argv[1:3])
out.mkdir(parents=True, exist_ok=True)
pkg = "org.oneirifact.tierprobe"
source = '{"schema":"unknown/v9","name":"Deutsch / ไทย","a":1,"a":2}\n'.encode()
digest = hashlib.sha256(source).hexdigest()
receipt = {"scope": "ORIGINAL_ANDROID_EMULATOR_SAF_NOT_FOUNDRY_OR_DEVICE",
           "source_sha256": digest, "apk_sha256": hashlib.sha256(apk.read_bytes()).hexdigest(),
           "checks": {}, "physical_device": "NOT_RUN", "talkback": "NOT_RUN",
           "canonical_graph_CAS": "NOT_RUN", "result": "FAIL"}
step = 0

def adb(*args, timeout=35):
    return subprocess.check_output(["adb", "-s", "emulator-5554", *args],
                                   stderr=subprocess.STDOUT, timeout=timeout)

def screen(label):
    (out / (label + ".png")).write_bytes(adb("exec-out", "screencap", "-p"))

def hierarchy():
    global step
    step += 1
    adb("shell", "uiautomator", "dump", "/sdcard/r274-window.xml")
    raw = adb("exec-out", "cat", "/sdcard/r274-window.xml")
    (out / ("%03d-window.xml" % step)).write_bytes(raw)
    return ET.fromstring(raw)

def find(root, terms):
    for node in root.iter("node"):
        values = [node.get("text", ""), node.get("content-desc", "")]
        if any(term.casefold() == value.casefold()
               for term in terms for value in values):
            return node
    return None

def await_node(terms, timeout=45):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        node = find(hierarchy(), terms)
        if node is not None:
            return node
        time.sleep(1)
    raise RuntimeError("UI control not found: " + repr(terms))

def tap(node):
    nums = list(map(int, re.findall(r"\d+", node.attrib["bounds"])))
    if len(nums) != 4 or nums[2] <= nums[0] or nums[3] <= nums[1]:
        raise RuntimeError("Invalid visible bounds")
    adb("shell", "input", "tap", str((nums[0]+nums[2])//2), str((nums[1]+nums[3])//2))

def text_contains(part, timeout=40):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if any(part in n.get("text", "") for n in hierarchy().iter("node")):
            return
        time.sleep(1)
    raise RuntimeError("Expected status missing: " + part)

def choose_download(filename):
    tap(await_node(["Open raw project"]))
    node = None
    end = time.monotonic() + 12
    while time.monotonic() < end:
        root = hierarchy()
        node = find(root, [filename])
        if node is not None:
            tap(node)
            return
        menu = find(root, ["Show roots", "Open navigation drawer"])
        if menu is not None:
            tap(menu)
            tap(await_node(["Downloads", "Download"]))
            break
        time.sleep(1)
    tap(await_node([filename]))

def restart():
    adb("shell", "am", "force-stop", pkg)
    adb("shell", "am", "start", "-W", "-n", pkg + "/.MainActivity")

try:
    receipt["device"] = adb("shell", "getprop", "ro.build.fingerprint").decode().strip()
    if adb("shell", "getprop", "sys.boot_completed").strip() != b"1":
        raise RuntimeError("emulator boot incomplete")
    adb("install", "-r", str(apk), timeout=90)
    restart()
    await_node(["Open raw project"])
    screen("01-launch")
    receipt["checks"]["install_launch"] = "PASS"
    (out / "R274-source.json").write_bytes(source)
    (out / "R274-invalid.json").write_bytes(b"\xff\xfe")
    for filename in ("R274-source.json", "R274-invalid.json"):
        adb("push", str(out / filename), "/sdcard/Download/" + filename)
    choose_download("R274-source.json")
    text_contains(digest)
    screen("02-import")
    receipt["checks"]["actual_system_picker_import_digest"] = "PASS"
    restart()
    text_contains(digest)
    screen("03-restart")
    receipt["checks"]["force_stop_restart_retention"] = "PASS"
    choose_download("R274-invalid.json")
    text_contains("Source file operation was rejected")
    screen("04-invalid-rejected")
    restart()
    text_contains(digest)
    receipt["checks"]["invalid_utf8_preserves_previous_source"] = "PASS"
    tap(await_node(["Export unchanged source"]))
    tap(await_node(["Save"]))
    # A genuine SAF export should now exist in shared user-visible storage.
    filename = "oneirifact-unverified.graph.json"
    end = time.monotonic() + 35
    exported = None
    while time.monotonic() < end:
        # Use the common Download destination of the prior picker.
        try:
            exported = adb("exec-out", "cat", "/sdcard/Download/" + filename)
            if exported == source:
                break
        except subprocess.CalledProcessError:
            pass
        time.sleep(1)
    if exported != source:
        raise RuntimeError("SAF export not byte-identical in Downloads")
    (out / "exported.json").write_bytes(exported)
    receipt["export_sha256"] = hashlib.sha256(exported).hexdigest()
    screen("05-export")
    receipt["checks"]["system_picker_export_byte_equality"] = "PASS"
    receipt["result"] = "PASS"
except Exception as exc:
    receipt["error"] = repr(exc)
    try:
        screen("failure")
    except Exception:
        pass
    raise
finally:
    (out / "hil-receipt.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
