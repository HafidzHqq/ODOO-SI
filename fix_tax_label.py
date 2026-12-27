#!/usr/bin/env python3
"""Rename Tax 15% tax group to PPN 11% and recapture 02 & 06 screenshots."""
import asyncio, base64, json, os, shutil, subprocess, tempfile, time, xmlrpc.client
import requests, websockets

ODOO_URL = "http://localhost:8069"
DB, USER, PASS = "reelseven_db", "admin", "admin"
OUT_DIR = "/home/hafidz/Proyek/odoo-reelseven/screenshots"
CDP_PORT = 9229

def fix_tax_group():
    common = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/common", allow_none=True)
    uid = common.authenticate(DB, USER, PASS, {})
    models = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/object", allow_none=True)
    groups = models.execute_kw(DB, uid, PASS, "account.tax.group", "search_read", [[]], {"fields": ["id", "name"]})
    for g in groups:
        if "15" in g["name"]:
            models.execute_kw(DB, uid, PASS, "account.tax.group", "write", [[g["id"]], {"name": "PPN 11%"}])
            print(f"Renamed tax group {g['id']} -> PPN 11%")

async def recapture():
    fix_tax_group()
    profile_dir = tempfile.mkdtemp(prefix="odoo-chrome-")
    proc = subprocess.Popen([
        "/usr/bin/google-chrome-stable", "--headless=new", "--disable-gpu",
        "--no-sandbox", "--disable-dev-shm-usage", f"--remote-debugging-port={CDP_PORT}",
        f"--user-data-dir={profile_dir}", "--window-size=1440,900", "about:blank",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        ws_url = None
        for _ in range(30):
            try:
                for t in requests.get(f"http://127.0.0.1:{CDP_PORT}/json", timeout=2).json():
                    if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                        ws_url = t["webSocketDebuggerUrl"]; break
                if ws_url: break
            except Exception: pass
            time.sleep(0.4)
        async with websockets.connect(ws_url, max_size=20*1024*1024) as ws:
            mid = 0
            async def send(m, p=None):
                nonlocal mid; mid += 1; cid = mid
                await ws.send(json.dumps({"id": cid, "method": m, "params": p or {}}))
                while True:
                    d = json.loads(await ws.recv())
                    if d.get("id") == cid: return d.get("result", {})
            await send("Page.enable"); await send("Runtime.enable")
            await send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 900, "deviceScaleFactor": 1.5, "mobile": False})
            await send("Page.navigate", {"url": f"{ODOO_URL}/web/login?db={DB}"})
            await asyncio.sleep(2.5)
            await send("Runtime.evaluate", {"expression": f"document.querySelector('input[name=\"login\"]').value='{USER}';document.querySelector('input[name=\"password\"]').value='{PASS}';document.querySelector('form.oe_login_form button[type=\"submit\"]').click();"})
            await asyncio.sleep(3.5)
            for url, fname in [
                (f"{ODOO_URL}/odoo/sales/4", "02_sales_rab_spk.png"),
                (f"{ODOO_URL}/odoo/customer-invoices/8", "06_invoice_detail.png"),
            ]:
                await send("Page.navigate", {"url": url})
                await asyncio.sleep(4.0)
                shot = await send("Page.captureScreenshot", {"format": "png"})
                with open(os.path.join(OUT_DIR, fname), "wb") as f:
                    f.write(base64.b64decode(shot["data"]))
                print("Updated", fname)
    finally:
        proc.terminate()
        try: proc.wait(timeout=5)
        except Exception: proc.kill()
        shutil.rmtree(profile_dir, ignore_errors=True)

if __name__ == "__main__":
    asyncio.run(recapture())
