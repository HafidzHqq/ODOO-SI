#!/usr/bin/env python3
"""
Capture high-resolution screenshots of Reel Seven Organizer Odoo 18 views
using headless Google Chrome + Chrome DevTools Protocol (CDP).
"""
import asyncio
import base64
import json
import os
import shutil
import subprocess
import tempfile
import time
import xmlrpc.client

import requests
import websockets

ODOO_URL = "http://localhost:8069"
DB = "reelseven_db"
USER = "admin"
PASS = "admin"
OUT_DIR = "/home/hafidz/Proyek/odoo-reelseven/screenshots"
CDP_PORT = 9229


def get_odoo_ids():
    common = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/common", allow_none=True)
    uid = common.authenticate(DB, USER, PASS, {})
    models = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/object", allow_none=True)

    def call(model, method, args=None, kwargs=None):
        return models.execute_kw(DB, uid, PASS, model, method, args or [], kwargs or {})

    idr_id = call("res.currency", "search", [[["name", "=", "IDR"]]], {"limit": 1})[0]
    so_bri = call("sale.order", "search", [[["client_order_ref", "=", "SPK/BRI/2026/081"], ["currency_id", "=", idr_id]]], {"limit": 1})
    if not so_bri:
        so_bri = call("sale.order", "search", [[["client_order_ref", "=", "SPK/BRI/2026/081"]]], {"limit": 1})
    proj_bri = call("project.project", "search", [[["name", "ilike", "BRImo"]]], {"limit": 1})
    task_rap = call("project.task", "search", [[["name", "ilike", "Kontrol RAP"]]], {"limit": 1})
    inv_bri = call("account.move", "search", [[["ref", "=", "SPK/BRI/2026/081"], ["move_type", "=", "out_invoice"]]], {"limit": 1})

    def get_res_id(module, name):
        res = call("ir.model.data", "search_read", [[["module", "=", module], ["name", "=", name]]], {"fields": ["res_id"], "limit": 1})
        return res[0]["res_id"] if res else None

    return {
        "so_bri": so_bri[0] if so_bri else None,
        "proj_bri": proj_bri[0] if proj_bri else None,
        "task_rap": task_rap[0] if task_rap else None,
        "inv_bri": inv_bri[0] if inv_bri else None,
        "act_crm": get_res_id("crm", "crm_lead_action_pipeline"),
        "menu_crm": get_res_id("crm", "crm_menu_root"),
        "act_sale": get_res_id("sale", "action_quotations_with_onboarding"),
        "menu_sale": get_res_id("sale", "sale_menu_root"),
        "menu_proj": get_res_id("project", "menu_main_pm"),
        "act_inv": get_res_id("account", "action_move_out_invoice_type"),
        "act_inv_report": get_res_id("account", "action_account_invoice_report_all"),
        "menu_inv": get_res_id("account", "menu_finance"),
    }


class CDPClient:
    def __init__(self, ws):
        self.ws = ws
        self.msg_id = 0

    async def send(self, method, params=None):
        self.msg_id += 1
        cid = self.msg_id
        payload = {"id": cid, "method": method, "params": params or {}}
        await self.ws.send(json.dumps(payload))
        while True:
            raw = await self.ws.recv()
            data = json.loads(raw)
            if data.get("id") == cid:
                if "error" in data:
                    raise RuntimeError(f"CDP error on {method}: {data['error']}")
                return data.get("result", {})

    async def eval_js(self, expr):
        res = await self.send(
            "Runtime.evaluate",
            {"expression": expr, "returnByValue": True, "awaitPromise": True},
        )
        return res.get("result", {}).get("value")

    async def wait_odoo_ready(self, selector=".o_action_manager", timeout=20):
        start = time.time()
        while time.time() - start < timeout:
            ready = await self.eval_js(
                f"""(() => {{
                    const el = document.querySelector({json.dumps(selector)});
                    const loading = document.querySelector('.o_loading_indicator');
                    const loadingVisible = loading && loading.offsetParent !== null;
                    return Boolean(el) && !loadingVisible;
                }})()"""
            )
            if ready:
                await asyncio.sleep(1.5)
                return True
            await asyncio.sleep(0.4)
        await asyncio.sleep(1.5)
        return False

    async def capture(self, filename):
        await self.eval_js(
            """(() => {
                document.querySelectorAll('.o_tooltip, .o_tour_pointer').forEach(e => e.remove());
            })()"""
        )
        await asyncio.sleep(0.5)
        shot = await self.send("Page.captureScreenshot", {"format": "png"})
        out_path = os.path.join(OUT_DIR, filename)
        with open(out_path, "wb") as f:
            f.write(base64.b64decode(shot["data"]))
        print(f"Saved {out_path}")

    async def navigate(self, url, wait_selector=".o_content"):
        print(f"Navigating to {url}")
        await self.send("Page.navigate", {"url": url})
        await asyncio.sleep(1.5)
        await self.wait_odoo_ready(wait_selector, timeout=25)


async def run_capture():
    os.makedirs(OUT_DIR, exist_ok=True)
    ids = get_odoo_ids()
    print("Resolved Odoo IDs:", ids)

    profile_dir = tempfile.mkdtemp(prefix="odoo-chrome-")
    chrome_cmd = [
        "/usr/bin/google-chrome-stable",
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--disable-dev-shm-usage",
        f"--remote-debugging-port={CDP_PORT}",
        f"--user-data-dir={profile_dir}",
        "--window-size=1440,900",
        "about:blank",
    ]
    proc = subprocess.Popen(chrome_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    try:
        ws_url = None
        for _ in range(30):
            try:
                r = requests.get(f"http://127.0.0.1:{CDP_PORT}/json", timeout=2)
                for t in r.json():
                    if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                        ws_url = t["webSocketDebuggerUrl"]
                        break
                if ws_url:
                    break
            except Exception:
                pass
            time.sleep(0.4)

        if not ws_url:
            raise RuntimeError("Chrome CDP failed to start")

        async with websockets.connect(ws_url, max_size=20 * 1024 * 1024) as ws:
            cdp = CDPClient(ws)
            await cdp.send("Page.enable")
            await cdp.send("Runtime.enable")
            await cdp.send(
                "Emulation.setDeviceMetricsOverride",
                {"width": 1440, "height": 900, "deviceScaleFactor": 1.5, "mobile": False},
            )

            # 1. Login
            print("Logging into Odoo...")
            await cdp.send("Page.navigate", {"url": f"{ODOO_URL}/web/login?db={DB}"})
            await asyncio.sleep(2.5)
            await cdp.eval_js(
                f"""(() => {{
                    const login = document.querySelector('input[name="login"]');
                    const pwd = document.querySelector('input[name="password"]');
                    if (login && pwd) {{
                        login.value = {json.dumps(USER)};
                        pwd.value = {json.dumps(PASS)};
                        document.querySelector('form.oe_login_form button[type="submit"]').click();
                        return true;
                    }}
                    return false;
                }})()"""
            )
            await asyncio.sleep(3.5)
            await cdp.wait_odoo_ready(".o_main_navbar", timeout=25)

            # 2. CRM Pipeline (remove "My Pipeline" filter so all 5 Reel Seven leads show!)
            await cdp.navigate(
                f"{ODOO_URL}/odoo/crm",
                ".o_kanban_renderer",
            )
            await cdp.eval_js(
                """(() => {
                    const rm = document.querySelector('.o_facet_remove');
                    if (rm) rm.click();
                })()"""
            )
            await asyncio.sleep(2.0)
            await cdp.capture("01_crm_pipeline.png")

            # 3. Sales Order / RAB & SPK in IDR + PPN 11%
            await cdp.navigate(
                f"{ODOO_URL}/odoo/sales/{ids['so_bri']}",
                ".o_form_view",
            )
            await cdp.capture("02_sales_rab_spk.png")

            # 4. Project Kanban (BRImo Fest — all 4 stages populated)
            await cdp.navigate(
                f"{ODOO_URL}/odoo/project/{ids['proj_bri']}/tasks",
                ".o_kanban_renderer",
            )
            await cdp.capture("03_project_kanban.png")

            # 5. Project Task Detail (Kontrol RAP & Jobdesk)
            await cdp.navigate(
                f"{ODOO_URL}/odoo/project/{ids['proj_bri']}/tasks/{ids['task_rap']}",
                ".o_form_view",
            )
            await cdp.capture("04_project_task_rap.png")

            # 6. Invoicing List (via /odoo/customer-invoices so top navbar shows Invoicing!)
            await cdp.navigate(
                f"{ODOO_URL}/odoo/customer-invoices",
                ".o_list_renderer",
            )
            await cdp.capture("05_invoicing_list.png")

            # 7. Customer Invoice Detail (SPK/HND/2026/071 — IDR + PPN 11% + PAID)
            await cdp.navigate(
                f"{ODOO_URL}/odoo/customer-invoices/{ids['inv_bri']}",
                ".o_form_view",
            )
            await cdp.capture("06_invoice_detail.png")

            # 8. Invoicing Reporting (Switch to Bar Chart!)
            await cdp.navigate(
                f"{ODOO_URL}/odoo/action-{ids['act_inv_report']}?view_type=graph",
                ".o_graph_renderer",
            )
            await cdp.eval_js(
                """(() => {
                    const barBtn = document.querySelector('button[data-tooltip="Bar Chart"], button[aria-label="Bar Chart"], .fa-bar-chart');
                    if (barBtn) (barBtn.closest('button') || barBtn).click();
                })()"""
            )
            await asyncio.sleep(2.0)
            await cdp.capture("07_invoicing_reporting.png")

    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
        shutil.rmtree(profile_dir, ignore_errors=True)


if __name__ == "__main__":
    asyncio.run(run_capture())
