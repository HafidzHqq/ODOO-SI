#!/usr/bin/env python3
"""
Tidy & link Reel Seven Organizer Odoo 18 simulation data:
1. Link CRM Opportunities <-> Sales Orders (sale_crm)
2. Fix chronological Sales Order dates so SO precedes Invoice dates
3. Link Sales Order Lines <-> Invoice Lines so Invoiced qty & smart buttons work
4. Link Sales Orders <-> Projects & Tasks (sale_project)
5. Fix BRImo Fest Kanban task stages, states, and chronological deadlines
6. Add linked project for Pertamina SPK (S00002)
7. Enable 'Create on Order' (service_tracking) on event service products
"""
import xmlrpc.client

URL = "http://localhost:8069"
DB = "reelseven_db"
USER = "admin"
PASS = "admin"


def main():
    common = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/common", allow_none=True)
    uid = common.authenticate(DB, USER, PASS, {})
    if not uid:
        raise RuntimeError("Authentication failed")
    models = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/object", allow_none=True)

    def call(model, method, args=None, kwargs=None):
        return models.execute_kw(DB, uid, PASS, model, method, args or [], kwargs or {})

    # Lookup helpers
    users = {u["login"]: u["id"] for u in call("res.users", "search_read", [[]], {"fields": ["id", "login"]})}
    tags = {t["name"]: t["id"] for t in call("project.tags", "search_read", [[]], {"fields": ["id", "name"]})}

    # 1. Configure service products for Create on Order (Project & Task)
    prod_tmpl_ids = call("product.template", "search", [[["type", "=", "service"], ["sale_ok", "=", True]]])
    if prod_tmpl_ids:
        call("product.template", "write", [prod_tmpl_ids, {"service_tracking": "task_in_project"}])
    print(f"1. Updated {len(prod_tmpl_ids)} service products to service_tracking='task_in_project'.")

    # 2. Link CRM Opportunities <-> Sales Orders & fix chronological dates
    so_updates = [
        ("SPK/BRI/2026/081", "Brand Activation BRImo Fest Palembang 2026", "2026-11-28 09:30:00"),
        ("SPK/PTM/2026/114", "Annual Gathering & Hybrid Conference Pertamina Sumbagsel", "2026-12-05 10:15:00"),
        ("RAB/HND/2026/045", "Honda Motor Show & Test Ride Expo Sumsel", "2026-12-12 14:00:00"),
    ]
    so_by_ref = {}
    for ref, opp_name, dt_order in so_updates:
        so_ids = call("sale.order", "search", [[["client_order_ref", "=", ref]]], {"limit": 1})
        opp_ids = call("crm.lead", "search", [[["name", "=", opp_name]]], {"limit": 1})
        if so_ids:
            so_id = so_ids[0]
            so_by_ref[ref] = so_id
            vals = {"date_order": dt_order}
            if opp_ids:
                vals["opportunity_id"] = opp_ids[0]
            call("sale.order", "write", [[so_id], vals])
            print(f"2. Linked SO {so_id} ({ref}) -> Opportunity {opp_ids} & date_order={dt_order}")

    # 3. Link Sales Order Lines <-> Posted Invoice Lines
    for ref in ["SPK/BRI/2026/081", "SPK/PTM/2026/114"]:
        so_id = so_by_ref.get(ref)
        if not so_id:
            continue
        so_rec = call("sale.order", "read", [[so_id]], {"fields": ["name"]})[0]
        so_lines = call("sale.order.line", "search_read", [[["order_id", "=", so_id]]], {"fields": ["id", "product_id"]})
        sol_by_prod = {l["product_id"][0]: l["id"] for l in so_lines if l["product_id"]}

        inv_ids = call("account.move", "search", [[["ref", "=", ref], ["move_type", "=", "out_invoice"]]], {"limit": 1})
        if not inv_ids:
            continue
        inv_id = inv_ids[0]
        inv_lines = call(
            "account.move.line",
            "search_read",
            [[["move_id", "=", inv_id], ["display_type", "=", "product"]]],
            {"fields": ["id", "product_id", "sale_line_ids"]},
        )
        linked_count = 0
        for il in inv_lines:
            if not il["product_id"]:
                continue
            pid = il["product_id"][0]
            sol_id = sol_by_prod.get(pid)
            if sol_id and sol_id not in (il["sale_line_ids"] or []):
                call("account.move.line", "write", [[il["id"]], {"sale_line_ids": [(4, sol_id)]}])
                linked_count += 1
        call("account.move", "write", [[inv_id], {"invoice_origin": so_rec["name"]}])
        print(f"3. Linked {linked_count} invoice lines on INV {inv_id} ({ref}) -> {so_rec['name']}")

    # 4. Link Project 1 (BRImo Fest) -> S00001 & fix task stages, states, deadlines, and sale_line_id
    so_bri_id = so_by_ref["SPK/BRI/2026/081"]
    bri_sol = {
        l["product_id"][1]: l["id"]
        for l in call("sale.order.line", "search_read", [[["order_id", "=", so_bri_id]]], {"fields": ["id", "product_id"]})
    }
    proj_bri_ids = call("project.project", "search", [[["name", "ilike", "BRImo"]]], {"limit": 1})
    proj_bri_id = proj_bri_ids[0]
    first_bri_sol = bri_sol["Paket Konsep Kreatif & Desain Visual Event"]
    call(
        "project.project",
        "write",
        [[proj_bri_id], {
            "allow_billable": True,
            "sale_line_id": first_bri_sol,
            "date_start": "2026-11-28",
            "date": "2027-01-06",
        }],
    )

    # Map stages for Project 1
    p1_stages = {
        s["name"]: s["id"]
        for s in call("project.task.type", "search_read", [[["project_ids", "in", [proj_bri_id]]]], {"fields": ["id", "name"]})
    }

    task_fixes = [
        (
            "Finalisasi Client Brief & Pengesahan SPK/NIB",
            "Brief & Konsep",
            "03_approved",
            "2026-12-28 17:00:00",
            bri_sol["Perizinan Acara, Pajak Reklame & Logistik Lapangan"],
        ),
        (
            "Desain 3D Booth, Key Visual & Materi Promosi",
            "Brief & Konsep",
            "03_approved",
            "2026-12-29 17:00:00",
            bri_sol["Paket Konsep Kreatif & Desain Visual Event"],
        ),
        (
            "Pengadaan Bahan Booth, Sound System & LED (Kontrol RAP)",
            "Produksi & Vendor",
            "01_in_progress",
            "2026-12-31 17:00:00",
            bri_sol["Produksi Booth & Dekorasi Panggung"],
        ),
        (
            "Loading, Instalasi Panggung & Gladi Bersih PIM",
            "Eksekusi Acara",
            "01_in_progress",
            "2027-01-03 17:00:00",
            bri_sol["Sewa Sound System, LED Screen & Lighting"],
        ),
        (
            "Dokumentasi Foto/Video & Rekap Kuesioner Klien",
            "Evaluasi & Arsip NAS",
            "01_in_progress",
            "2027-01-06 17:00:00",
            bri_sol["Manajemen Talent, MC & Dokumentasi Multimedia"],
        ),
    ]
    for tname, stage_name, state, deadline, sol_id in task_fixes:
        tids = call("project.task", "search", [[["project_id", "=", proj_bri_id], ["name", "=", tname]]], {"limit": 1})
        if tids:
            call(
                "project.task",
                "write",
                [tids, {
                    "stage_id": p1_stages[stage_name],
                    "state": state,
                    "date_deadline": deadline,
                    "sale_line_id": sol_id,
                }],
            )
            print(f"4. Updated task '{tname}' -> stage='{stage_name}', state={state}, deadline={deadline}")

    # 5. Create/link Project 2 (Pertamina Sumbagsel) -> S00002
    so_ptm_id = so_by_ref["SPK/PTM/2026/114"]
    ptm_sol = {
        l["product_id"][1]: l["id"]
        for l in call("sale.order.line", "search_read", [[["order_id", "=", so_ptm_id]]], {"fields": ["id", "product_id"]})
    }
    ptm_partner = call("res.partner", "search", [[["name", "=", "PT Pertamina Patra Niaga Sumbagsel"]]], {"limit": 1})[0]
    proj_ptm_ids = call("project.project", "search", [[["name", "ilike", "Pertamina"]]], {"limit": 1})
    if not proj_ptm_ids:
        proj_ptm_id = call(
            "project.project",
            "create",
            [{
                "name": "Annual Gathering & Hybrid Conference Pertamina Sumbagsel",
                "partner_id": ptm_partner,
                "user_id": users.get("gm@reelseven.com", uid),
                "allow_billable": True,
                "sale_line_id": ptm_sol["Paket Konsep Kreatif & Desain Visual Event"],
                "date_start": "2026-12-05",
                "date": "2026-12-18",
            }],
        )
        # Share the 4 standard stages with Project 2
        for st_id in p1_stages.values():
            call("project.task.type", "write", [[st_id], {"project_ids": [(4, proj_ptm_id)]}])

        ptm_tasks = [
            (
                "Finalisasi Brief & Pengesahan SPK/PTM/2026/114",
                "Brief & Konsep",
                "1_done",
                "ae@reelseven.com",
                [tags["Divisi AE"]],
                "2026-12-05 17:00:00",
                ptm_sol["Paket Konsep Kreatif & Desain Visual Event"],
                "<p>SPK/PTM/2026/114 & NIB terverifikasi. Arsip tersimpan di <code>NAS-24TB:/2026/PTM_Hybrid/Legal/</code>.</p>",
            ),
            (
                "Setup Broadcast Streaming, Sound & Lighting (Kontrol RAP)",
                "Produksi & Vendor",
                "01_in_progress",
                "ops@reelseven.com",
                [tags["Divisi Operasional"], tags["Kontrol RAP"]],
                "2026-12-10 17:00:00",
                ptm_sol["Paket Hybrid & Virtual Streaming Production"],
                (
                    "<p><strong>Kontrol Anggaran Pelaksanaan (RAP) — SPK/PTM/2026/114</strong></p>"
                    "<ul>"
                    "<li><strong>Nilai Penawaran (RAB):</strong> Rp 31.500.000 (sebelum PPN 11%)</li>"
                    "<li><strong>Pagu RAP Internal:</strong> Rp 18.500.000</li>"
                    "<li><strong>Realisasi Biaya Lapangan:</strong> Rp 13.400.000 (72,4% — dalam batas aman)</li>"
                    "<li><strong>Repositori Dokumen:</strong> <code>NAS-24TB:/2026/PTM_Hybrid/RAP_Realisasi/</code></li>"
                    "</ul>"
                ),
            ),
            (
                "Gladi Resik Hybrid Conference & Koordinasi MC/Talent",
                "Eksekusi Acara",
                "01_in_progress",
                "ops@reelseven.com",
                [tags["Divisi Operasional"]],
                "2026-12-14 17:00:00",
                ptm_sol["Sewa Sound System, LED Screen & Lighting"],
                "<p>Koordinasi venue ballroom, uji coba livestreaming multi-kamera, dan rundown MC/talent.</p>",
            ),
            (
                "Arsip Rekaman Streaming & Kuesioner Kepuasan Klien",
                "Evaluasi & Arsip NAS",
                "01_in_progress",
                "creative@reelseven.com",
                [tags["Divisi Creative"]],
                "2026-12-18 17:00:00",
                ptm_sol["Manajemen Talent, MC & Dokumentasi Multimedia"],
                "<p>Pengumpulan dokumentasi foto/video, rekaman livestream, dan kuesioner klien ke <code>NAS-24TB:/2026/PTM_Hybrid/Dokumentasi/</code>.</p>",
            ),
        ]
        for tname, sname, st, ulogin, t_ids, dl, sol_id, desc in ptm_tasks:
            call(
                "project.task",
                "create",
                [{
                    "name": tname,
                    "project_id": proj_ptm_id,
                    "stage_id": p1_stages[sname],
                    "state": st,
                    "user_ids": [(6, 0, [users.get(ulogin, uid)])],
                    "tag_ids": [(6, 0, t_ids)],
                    "date_deadline": dl,
                    "sale_line_id": sol_id,
                    "description": desc,
                }],
            )
        print(f"5. Created & linked Project 2 (Pertamina, id={proj_ptm_id}) -> S00002 with 4 tasks.")
    else:
        proj_ptm_id = proj_ptm_ids[0]
        call("project.project", "write", [[proj_ptm_id], {"date_start": "2026-12-05", "date": "2027-01-12"}])
        ptm_fixes = [
            ("Finalisasi Brief & Pengesahan SPK/PTM/2026/114", "03_approved", "2026-12-29 17:00:00"),
            ("Setup Broadcast Streaming, Sound & Lighting (Kontrol RAP)", "01_in_progress", "2027-01-04 17:00:00"),
            ("Gladi Resik Hybrid Conference & Koordinasi MC/Talent", "01_in_progress", "2027-01-08 17:00:00"),
            ("Arsip Rekaman Streaming & Kuesioner Kepuasan Klien", "01_in_progress", "2027-01-12 17:00:00"),
        ]
        for tname, st, dl in ptm_fixes:
            tids = call("project.task", "search", [[["project_id", "=", proj_ptm_id], ["name", "=", tname]]], {"limit": 1})
            if tids:
                call("project.task", "write", [tids, {"state": st, "date_deadline": dl}])
        print(f"5. Updated Project 2 (Pertamina, id={proj_ptm_id}) tasks & deadlines.")

    print("\nALL TIDYING STEPS COMPLETED!")


if __name__ == "__main__":
    main()
