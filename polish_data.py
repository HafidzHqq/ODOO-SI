#!/usr/bin/env python3
"""
Polish Reel Seven Organizer Odoo data:
- Set Pricelist to IDR & Tax to PPN 11%
- Recreate Sales Orders in IDR with PPN 11%
- Add multi-month historical SPK invoices (Sep-Dec 2026) for realistic Invoicing & Reporting graphs
- Balance Kanban tasks across all 4 columns of BRImo Fest project
"""
import xmlrpc.client
from datetime import date

URL = "http://localhost:8069"
DB = "reelseven_db"
USER = "admin"
PASS = "admin"


def main():
    common = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/common", allow_none=True)
    uid = common.authenticate(DB, USER, PASS, {})
    models = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/object", allow_none=True)

    def call(model, method, args=None, kwargs=None):
        return models.execute_kw(DB, uid, PASS, model, method, args or [], kwargs or {})

    idr_id = call("res.currency", "search", [[["name", "=", "IDR"]]], {"limit": 1})[0]

    # 1. Update Sales Tax 15% -> PPN 11%
    sale_taxes = call("account.tax", "search_read", [[["type_tax_use", "=", "sale"]]], {"fields": ["id", "name", "amount"]})
    ppn_id = None
    for t in sale_taxes:
        if "11" in t["name"] or abs(t["amount"] - 11.0) < 0.01:
            ppn_id = t["id"]
            break
    if not ppn_id and sale_taxes:
        ppn_id = sale_taxes[0]["id"]
        call("account.tax", "write", [[ppn_id], {"name": "PPN 11%", "amount": 11.0, "description": "PPN 11%"}])
    if ppn_id:
        all_prods = call("product.template", "search", [[]])
        if all_prods:
            call("product.template", "write", [all_prods, {"taxes_id": [(6, 0, [ppn_id])]}])
    print(f"1. Tax configured: PPN 11% (id={ppn_id})")

    # 2. Ensure Pricelist uses IDR
    pl_ids = call("product.pricelist", "search", [[]])
    if pl_ids:
        call("product.pricelist", "write", [pl_ids, {"currency_id": idr_id, "name": "Standar IDR (B2B)"}])
    print("2. Pricelist updated to IDR.")

    # Helper maps
    clients = {c["name"]: c["id"] for c in call("res.partner", "search_read", [[["is_company", "=", True]]], {"fields": ["id", "name"]})}
    prods = {p["name"]: (p["id"], p["list_price"]) for p in call("product.product", "search_read", [[["sale_ok", "=", True]]], {"fields": ["id", "name", "list_price"]})}
    users = {u["login"]: u["id"] for u in call("res.users", "search_read", [[]], {"fields": ["id", "login"]})}

    # 3. Create clean IDR Sales Order for BRI (RAB/SPK) with PPN 11%
    ref_bri = "SPK/BRI/2026/081-IDR"
    existing_so = call("sale.order", "search", [[["client_order_ref", "=", "SPK/BRI/2026/081"], ["currency_id", "=", idr_id]]], {"limit": 1})
    if not existing_so:
        # Cancel old USD orders so list is clean
        old_orders = call("sale.order", "search", [[["currency_id", "!=", idr_id]]])
        for oid in old_orders:
            try:
                call("sale.order", "write", [[oid], {"client_order_ref": f"OLD-{oid}"}])
            except Exception:
                pass
        bri_lines = [
            "Paket Konsep Kreatif & Desain Visual Event",
            "Produksi Booth & Dekorasi Panggung",
            "Sewa Sound System, LED Screen & Lighting",
            "Manajemen Talent, MC & Dokumentasi Multimedia",
            "Perizinan Acara, Pajak Reklame & Logistik Lapangan",
        ]
        so_id = call(
            "sale.order",
            "create",
            [{
                "partner_id": clients["Bank BRI Regional Palembang"],
                "client_order_ref": "SPK/BRI/2026/081",
                "pricelist_id": pl_ids[0] if pl_ids else False,
                "user_id": users.get("ae@reelseven.com", uid),
                "order_line": [(0, 0, {"product_id": prods[p][0], "product_uom_qty": 1, "tax_id": [(6, 0, [ppn_id])] if ppn_id else False}) for p in bri_lines],
            }],
        )
        call("sale.order", "action_confirm", [[so_id]])
        print(f"3. Clean IDR Sales Order created & confirmed: id={so_id}")

    # 4. Add historical invoices across Sep, Oct, Nov 2026 so Reporting Graph looks rich
    hist_invoices = [
        (
            "SPK/DNM/2026/052",
            "Bank Danamon Palembang",
            "2026-09-18",
            "2026-10-18",
            [("Paket Konsep Kreatif & Desain Visual Event", 1), ("Produksi Booth & Dekorasi Panggung", 1), ("Manajemen Talent, MC & Dokumentasi Multimedia", 1)],
            True,
        ),
        (
            "SPK/TSEL/2026/063",
            "PT Telkomsel Area Sumatera",
            "2026-10-15",
            "2026-11-14",
            [("Produksi Booth & Dekorasi Panggung", 1), ("Sewa Sound System, LED Screen & Lighting", 1), ("Paket Hybrid & Virtual Streaming Production", 1)],
            True,
        ),
        (
            "SPK/HND/2026/071",
            "Honda Astra Motor Sumsel",
            "2026-11-12",
            "2026-12-12",
            [("Paket Konsep Kreatif & Desain Visual Event", 1), ("Produksi Booth & Dekorasi Panggung", 1), ("Sewa Sound System, LED Screen & Lighting", 1), ("Perizinan Acara, Pajak Reklame & Logistik Lapangan", 1)],
            True,
        ),
    ]
    for ref, cname, inv_dt, due_dt, lines, pay in hist_invoices:
        exists = call("account.move", "search", [[["ref", "=", ref], ["move_type", "=", "out_invoice"]]], {"limit": 1})
        if not exists:
            inv_id = call(
                "account.move",
                "create",
                [{
                    "move_type": "out_invoice",
                    "partner_id": clients[cname],
                    "ref": ref,
                    "invoice_origin": ref,
                    "invoice_date": inv_dt,
                    "invoice_date_due": due_dt,
                    "invoice_user_id": users.get("finance@reelseven.com", uid),
                    "invoice_line_ids": [
                        (0, 0, {
                            "product_id": prods[p][0],
                            "name": p,
                            "quantity": qty,
                            "price_unit": prods[p][1],
                            "tax_ids": [(6, 0, [ppn_id])] if ppn_id else False,
                        })
                        for p, qty in lines
                    ],
                }],
            )
            call("account.move", "action_post", [[inv_id]])
            if pay:
                ctx = {"active_model": "account.move", "active_ids": [inv_id]}
                wiz = call("account.payment.register", "create", [{"payment_date": inv_dt}], {"context": ctx})
                call("account.payment.register", "action_create_payments", [[wiz]], {"context": ctx})
    print("4. Historical SPK invoices (Sep-Nov 2026) added for Reporting Chart.")

    # 5. Balance Kanban columns on BRImo Fest project (put 1 task in Produksi & Vendor)
    proj_bri = call("project.project", "search", [[["name", "ilike", "BRImo"]]], {"limit": 1})[0]
    stage_prod = call("project.task.type", "search", [[["name", "=", "Produksi & Vendor"], ["project_ids", "in", [proj_bri]]]], {"limit": 1})
    task_rap = call("project.task", "search", [[["name", "ilike", "Kontrol RAP"], ["project_id", "=", proj_bri]]], {"limit": 1})
    if stage_prod and task_rap:
        # Create tags for tasks
        tag_ids = []
        for tname, color in [("Kontrol RAP", 2), ("Divisi Operasional", 4)]:
            tid = call("project.tags", "search", [[["name", "=", tname]]], {"limit": 1})
            if not tid:
                tid = [call("project.tags", "create", [{"name": tname, "color": color}])]
            tag_ids.append(tid[0])
        call(
            "project.task",
            "write",
            [task_rap, {
                "stage_id": stage_prod[0],
                "tag_ids": [(6, 0, tag_ids)],
                "description": (
                    "<p><strong>Kontrol Anggaran Pelaksanaan (RAP) — SPK/BRI/2026/081</strong></p>"
                    "<ul>"
                    "<li><strong>Pagu RAP Internal:</strong> Rp 111.000.000</li>"
                    "<li><strong>Realisasi Biaya Lapangan:</strong> Rp 98.500.000 (88,7% — <em>Peringatan dini &ge; 85% aktif</em>)</li>"
                    "<li><strong>Estimasi Margin Proyek:</strong> Rp 89.500.000 (47,6% terhadap Nilai RAB Rp 188.000.000)</li>"
                    "<li><strong>Komposisi Tim:</strong> 1 AE (Rina Sari), 2 Kreatif (Genta Prayoga + Tim), 1 Produksi (Andri Nugraha)</li>"
                    "<li><strong>Repositori Dokumen:</strong> <code>NAS-24TB:/2026/BRI_Fest/RAP_Realisasi/</code></li>"
                    "</ul>"
                ),
            }],
        )
    print("5. Project Kanban & Task RAP detail polished!")


if __name__ == "__main__":
    main()
