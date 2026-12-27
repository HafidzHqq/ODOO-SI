#!/usr/bin/env python3
"""
Seed clean, modest-scale Reel Seven Organizer simulation data into Odoo 18
(100% IDR, PPN 11%, realistic Palembang regional EO B2B scale ~Rp 25-45 juta/event).
"""
import xmlrpc.client
import sys
from datetime import date, timedelta

URL = "http://localhost:8069"
DB = "reelseven_db"
USER = "admin"
PASS = "admin"


def main():
    common = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/common", allow_none=True)
    version = common.version()
    print(f"Connected to Odoo {version.get('server_version')}")

    uid = common.authenticate(DB, USER, PASS, {})
    if not uid:
        print("Authentication failed!")
        sys.exit(1)

    models = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/object", allow_none=True)

    def call(model, method, args=None, kwargs=None):
        return models.execute_kw(DB, uid, PASS, model, method, args or [], kwargs or {})

    # 1. Company Profile -> Reel Seven Organizer (IDR)
    idr_id = call("res.currency", "search", [[["name", "=", "IDR"]]], {"context": {"active_test": False}})[0]
    call("res.currency", "write", [[idr_id], {"active": True}])
    id_country = call("res.country", "search", [[["code", "=", "ID"]]], {"limit": 1})

    company_vals = {
        "name": "Reel Seven Organizer",
        "street": "Jl. Angkatan 45, Palembang",
        "city": "Palembang",
        "email": "hello@reelseven.com",
        "website": "https://reelseven.com",
        "phone": "+62 711 5550177",
        "currency_id": idr_id,
    }
    if id_country:
        company_vals["country_id"] = id_country[0]
    try:
        call("res.company", "write", [[1], company_vals])
    except Exception:
        company_vals.pop("currency_id", None)
        call("res.company", "write", [[1], company_vals])

    # Set Pricelist to IDR & Tax / Tax Group to PPN 11%
    pl_ids = call("product.pricelist", "search", [[]])
    if pl_ids:
        call("product.pricelist", "write", [pl_ids, {"currency_id": idr_id, "name": "Standar IDR (B2B)"}])

    sale_taxes = call("account.tax", "search_read", [[["type_tax_use", "=", "sale"]]], {"fields": ["id", "name", "amount"]})
    ppn_id = None
    for t in sale_taxes:
        if "11" in t["name"] or abs(t["amount"] - 11.0) < 0.01:
            ppn_id = t["id"]
            break
    if not ppn_id and sale_taxes:
        ppn_id = sale_taxes[0]["id"]
        call("account.tax", "write", [[ppn_id], {"name": "PPN 11%", "amount": 11.0, "description": "PPN 11%"}])

    tax_groups = call("account.tax.group", "search_read", [[]], {"fields": ["id", "name"]})
    for g in tax_groups:
        if "15" in g["name"]:
            call("account.tax.group", "write", [[g["id"]], {"name": "PPN 11%"}])

    print(f"1. Company (IDR), Pricelist, and PPN 11% (tax_id={ppn_id}) configured.")

    # 2. Internal Team Users (Stakeholders)
    call("res.users", "write", [[uid], {"name": "Bobby Hendra Saputra (Director)"}])
    team_specs = [
        ("gm", "M. Agus Idham (GM)", "gm@reelseven.com"),
        ("finance", "Sherina Andriani (Head of Finance)", "finance@reelseven.com"),
        ("ops", "Andri Nugraha (Ops Manager)", "ops@reelseven.com"),
        ("creative", "Genta Prayoga (Head of Creative)", "creative@reelseven.com"),
        ("ae", "Rina Sari (Staf AE)", "ae@reelseven.com"),
    ]
    user_map = {"director": uid}
    for key, name, login in team_specs:
        existing = call("res.users", "search", [[["login", "=", login]]], {"limit": 1})
        user_map[key] = existing[0] if existing else call(
            "res.users", "create", [{"name": name, "login": login, "email": login, "password": "user123"}]
        )
    print("2. Internal users created.")

    # 3. B2B Clients (from interview)
    clients_data = [
        ("Bank BRI Regional Palembang", "event@bri-palembang.co.id", "Palembang", "+62 711 312001"),
        ("PT Pertamina Patra Niaga Sumbagsel", "corcomm@pertamina-sbs.co.id", "Palembang", "+62 711 542100"),
        ("Honda Astra Motor Sumsel", "promo@astramotor-sumsel.co.id", "Palembang", "+62 711 419200"),
        ("Bank Danamon Palembang", "marketing@danamon-plg.co.id", "Palembang", "+62 711 360450"),
        ("PT Telkomsel Area Sumatera", "brand@telkomsel-sum.co.id", "Palembang", "+62 711 380900"),
    ]
    client_map = {}
    for cname, email, city, phone in clients_data:
        vals = {"name": cname, "is_company": True, "email": email, "city": city, "phone": phone, "customer_rank": 1}
        if id_country:
            vals["country_id"] = id_country[0]
        client_map[cname] = call("res.partner", "create", [vals])
    print("3. B2B clients created.")

    # 4. Event Services / Products (Modest Regional Scale: Rp 4,5 jt - 15 jt per item)
    products_data = [
        ("Paket Konsep Kreatif & Desain Visual Event", 7500000.0, 4000000.0),
        ("Produksi Booth & Dekorasi Panggung", 15000000.0, 9500000.0),
        ("Sewa Sound System, LED Screen & Lighting", 10000000.0, 5500000.0),
        ("Manajemen Talent, MC & Dokumentasi Multimedia", 6000000.0, 3500000.0),
        ("Perizinan Acara, Pajak Reklame & Logistik Lapangan", 4500000.0, 2500000.0),
        ("Paket Hybrid & Virtual Streaming Production", 8000000.0, 4500000.0),
    ]
    prod_map = {}
    price_map = {}
    for pname, price, cost in products_data:
        prod_map[pname] = call(
            "product.product",
            "create",
            [{
                "name": pname,
                "type": "service",
                "list_price": price,
                "standard_price": cost,
                "sale_ok": True,
                "invoice_policy": "order",
                "taxes_id": [(6, 0, [ppn_id])] if ppn_id else False,
            }],
        )
        price_map[pname] = price
    print("4. Event services created (modest IDR scale).")

    # 5. CRM Pipeline Stages, Tags & Opportunities (Rp 28,5 jt - Rp 43 jt)
    crm_stages = [
        ("Client Brief", 1, False),
        ("Pitching & RAB", 2, False),
        ("Validasi NIB & SPK", 3, False),
        ("Deal (SPK Sah)", 4, True),
    ]
    stage_map = {}
    existing_stages = call("crm.stage", "search_read", [[]], {"fields": ["id", "name", "sequence"]})
    default_ids = [s["id"] for s in sorted(existing_stages, key=lambda x: x["sequence"])]
    for idx, (sname, seq, is_won) in enumerate(crm_stages):
        if idx < len(default_ids):
            call("crm.stage", "write", [[default_ids[idx]], {"name": sname, "sequence": seq, "is_won": is_won}])
            stage_map[sname] = default_ids[idx]
        else:
            stage_map[sname] = call("crm.stage", "create", [{"name": sname, "sequence": seq, "is_won": is_won}])

    tag_map = {}
    for tname, color in [("Client Loyal (PL)", 10), ("Pitching", 2), ("Brand Activation", 4), ("Hybrid Event", 6)]:
        tag_map[tname] = call("crm.tag", "create", [{"name": tname, "color": color}])

    leads_data = [
        (
            "Brand Activation BRImo Fest Palembang 2026",
            "Bank BRI Regional Palembang",
            43000000.0,
            "Deal (SPK Sah)",
            ["Client Loyal (PL)", "Brand Activation"],
            user_map["ae"],
            "Client Brief: Aktivasi merek 2 hari di Palembang Indah Mall. Komposisi tim: 1 AE, 2 Kreatif, 1 Produksi. NIB & SPK/BRI/2026/081 disahkan.",
        ),
        (
            "Annual Gathering & Hybrid Conference Pertamina Sumbagsel",
            "PT Pertamina Patra Niaga Sumbagsel",
            31500000.0,
            "Deal (SPK Sah)",
            ["Client Loyal (PL)", "Hybrid Event"],
            user_map["ae"],
            "Client Brief: Gathering korporat + live streaming regional. SPK/PTM/2026/114 aktif.",
        ),
        (
            "Honda Motor Show & Test Ride Expo Sumsel",
            "Honda Astra Motor Sumsel",
            29500000.0,
            "Validasi NIB & SPK",
            ["Pitching", "Brand Activation"],
            user_map["ae"],
            "RAB disetujui GM & Director. Menunggu pengesahan SPK final dari klien dan unggah arsip ke Server NAS 24 TB.",
        ),
        (
            "Customer Appreciation Night Bank Danamon",
            "Bank Danamon Palembang",
            28500000.0,
            "Pitching & RAB",
            ["Pitching"],
            user_map["gm"],
            "Tahap presentasi konsep kreatif dan penyesuaian RAB sesuai pagu anggaran klien (mode survive).",
        ),
        (
            "Telkomsel Youth Digital Festival",
            "PT Telkomsel Area Sumatera",
            38500000.0,
            "Client Brief",
            ["Pitching", "Brand Activation"],
            user_map["ae"],
            "Client brief awal diterima via email. Dijadwalkan regroup lintas divisi hari Senin pagi.",
        ),
    ]
    for title, cname, rev, stg, tags, uid_owner, desc in leads_data:
        call(
            "crm.lead",
            "create",
            [{
                "name": title,
                "type": "opportunity",
                "partner_id": client_map[cname],
                "expected_revenue": rev,
                "stage_id": stage_map[stg],
                "tag_ids": [(6, 0, [tag_map[t] for t in tags])],
                "user_id": uid_owner,
                "description": desc,
            }],
        )
    print("5. CRM pipeline & leads created.")

    # 6. Sales Orders (RAB -> SPK)
    so_bri_lines = [
        "Paket Konsep Kreatif & Desain Visual Event",
        "Produksi Booth & Dekorasi Panggung",
        "Sewa Sound System, LED Screen & Lighting",
        "Manajemen Talent, MC & Dokumentasi Multimedia",
        "Perizinan Acara, Pajak Reklame & Logistik Lapangan",
    ]
    so_bri = call(
        "sale.order",
        "create",
        [{
            "partner_id": client_map["Bank BRI Regional Palembang"],
            "client_order_ref": "SPK/BRI/2026/081",
            "pricelist_id": pl_ids[0] if pl_ids else False,
            "user_id": user_map["ae"],
            "order_line": [(0, 0, {"product_id": prod_map[p], "product_uom_qty": 1, "tax_id": [(6, 0, [ppn_id])] if ppn_id else False}) for p in so_bri_lines],
        }],
    )
    call("sale.order", "action_confirm", [[so_bri]])

    so_ptm_lines = [
        "Paket Konsep Kreatif & Desain Visual Event",
        "Sewa Sound System, LED Screen & Lighting",
        "Paket Hybrid & Virtual Streaming Production",
        "Manajemen Talent, MC & Dokumentasi Multimedia",
    ]
    so_ptm = call(
        "sale.order",
        "create",
        [{
            "partner_id": client_map["PT Pertamina Patra Niaga Sumbagsel"],
            "client_order_ref": "SPK/PTM/2026/114",
            "pricelist_id": pl_ids[0] if pl_ids else False,
            "user_id": user_map["ae"],
            "order_line": [(0, 0, {"product_id": prod_map[p], "product_uom_qty": 1, "tax_id": [(6, 0, [ppn_id])] if ppn_id else False}) for p in so_ptm_lines],
        }],
    )
    call("sale.order", "action_confirm", [[so_ptm]])

    # Quotation still in draft (RAB Honda)
    call(
        "sale.order",
        "create",
        [{
            "partner_id": client_map["Honda Astra Motor Sumsel"],
            "client_order_ref": "RAB/HND/2026/045",
            "pricelist_id": pl_ids[0] if pl_ids else False,
            "user_id": user_map["ae"],
            "order_line": [(0, 0, {"product_id": prod_map[p], "product_uom_qty": 1, "tax_id": [(6, 0, [ppn_id])] if ppn_id else False}) for p in [
                "Produksi Booth & Dekorasi Panggung",
                "Sewa Sound System, LED Screen & Lighting",
                "Perizinan Acara, Pajak Reklame & Logistik Lapangan",
            ]],
        }],
    )
    print("6. Sales Orders (RAB/SPK) created in IDR.")

    # 7. Customer Invoices (Sep - Dec 2026, IDR + PPN 11%)
    invoices_spec = [
        (
            "SPK/DNM/2026/052",
            "Bank Danamon Palembang",
            "2026-09-18",
            "2026-10-18",
            ["Paket Konsep Kreatif & Desain Visual Event", "Produksi Booth & Dekorasi Panggung", "Manajemen Talent, MC & Dokumentasi Multimedia"],
            True,
        ),
        (
            "SPK/TSEL/2026/063",
            "PT Telkomsel Area Sumatera",
            "2026-10-15",
            "2026-11-14",
            ["Produksi Booth & Dekorasi Panggung", "Sewa Sound System, LED Screen & Lighting", "Paket Hybrid & Virtual Streaming Production"],
            True,
        ),
        (
            "SPK/HND/2026/071",
            "Honda Astra Motor Sumsel",
            "2026-11-12",
            "2026-12-12",
            ["Paket Konsep Kreatif & Desain Visual Event", "Produksi Booth & Dekorasi Panggung", "Sewa Sound System, LED Screen & Lighting", "Perizinan Acara, Pajak Reklame & Logistik Lapangan"],
            True,
        ),
        (
            "SPK/BRI/2026/081",
            "Bank BRI Regional Palembang",
            "2026-12-03",
            "2027-01-02",
            so_bri_lines,
            True,
        ),
        (
            "SPK/PTM/2026/114",
            "PT Pertamina Patra Niaga Sumbagsel",
            "2026-12-11",
            "2027-01-10",
            so_ptm_lines,
            False,
        ),
    ]
    for ref, cname, inv_dt, due_dt, lines, is_paid in invoices_spec:
        inv_id = call(
            "account.move",
            "create",
            [{
                "move_type": "out_invoice",
                "partner_id": client_map[cname],
                "ref": ref,
                "invoice_origin": ref,
                "invoice_date": inv_dt,
                "invoice_date_due": due_dt,
                "invoice_user_id": user_map["finance"],
                "invoice_line_ids": [
                    (0, 0, {
                        "product_id": prod_map[p],
                        "name": p,
                        "quantity": 1,
                        "price_unit": price_map[p],
                        "tax_ids": [(6, 0, [ppn_id])] if ppn_id else False,
                    })
                    for p in lines
                ],
            }],
        )
        call("account.move", "action_post", [[inv_id]])
        if is_paid:
            ctx = {"active_model": "account.move", "active_ids": [inv_id]}
            wiz = call("account.payment.register", "create", [{"payment_date": inv_dt}], {"context": ctx})
            call("account.payment.register", "action_create_payments", [[wiz]], {"context": ctx})
    print("7. Customer Invoices (Sep-Dec 2026) posted & paid.")

    # 8. Projects, Balanced Kanban Stages & Tasks (Jobdesk + Kontrol RAP)
    tag_rap = call("project.tags", "create", [{"name": "Kontrol RAP", "color": 2}])
    tag_ops = call("project.tags", "create", [{"name": "Divisi Operasional", "color": 4}])
    tag_cre = call("project.tags", "create", [{"name": "Divisi Creative", "color": 6}])
    tag_ae = call("project.tags", "create", [{"name": "Divisi AE", "color": 10}])

    pid = call(
        "project.project",
        "create",
        [{
            "name": "Brand Activation BRImo Fest Palembang 2026",
            "partner_id": client_map["Bank BRI Regional Palembang"],
            "user_id": user_map["gm"],
        }],
    )
    pstage_map = {}
    for ps_name, seq in [
        ("Brief & Konsep", 1),
        ("Produksi & Vendor", 2),
        ("Eksekusi Acara", 3),
        ("Evaluasi & Arsip NAS", 4),
    ]:
        pstage_map[ps_name] = call("project.task.type", "create", [{"name": ps_name, "sequence": seq, "project_ids": [(4, pid)]}])

    tasks = [
        (
            "Dokumentasi Foto/Video & Rekap Kuesioner Klien",
            "Brief & Konsep",
            "creative",
            [tag_cre],
            "<p>Target pengumpulan dokumentasi final & kuesioner evaluasi klien H+2 acara ke <code>NAS-24TB:/2026/BRI_Fest/Dokumentasi/</code>.</p>",
        ),
        (
            "Pengadaan Bahan Booth, Sound System & LED (Kontrol RAP)",
            "Produksi & Vendor",
            "ops",
            [tag_ops, tag_rap],
            (
                "<p><strong>Kontrol Anggaran Pelaksanaan (RAP) — SPK/BRI/2026/081</strong></p>"
                "<ul>"
                "<li><strong>Nilai Penawaran (RAB):</strong> Rp 43.000.000 (sebelum PPN 11%)</li>"
                "<li><strong>Pagu RAP Internal:</strong> Rp 25.000.000</li>"
                "<li><strong>Realisasi Biaya Lapangan:</strong> Rp 21.850.000 (87,4% — <em>Peringatan dini &ge; 85% aktif</em>)</li>"
                "<li><strong>Estimasi Margin Proyek:</strong> Rp 21.150.000 (49,2% terhadap RAB)</li>"
                "<li><strong>Komposisi Tim:</strong> 1 AE (Rina Sari), 2 Kreatif (Genta Prayoga + Tim), 1 Produksi (Andri Nugraha)</li>"
                "<li><strong>Repositori Dokumen:</strong> <code>NAS-24TB:/2026/BRI_Fest/RAP_Realisasi/</code></li>"
                "</ul>"
            ),
        ),
        (
            "Loading, Instalasi Panggung & Gladi Bersih PIM",
            "Eksekusi Acara",
            "ops",
            [tag_ops],
            "<p>Jadwal kru internal + 6 tenaga lepas (freelance) lapangan & koordinasi pengelola venue.</p>",
        ),
        (
            "Finalisasi Client Brief & Pengesahan SPK/NIB",
            "Evaluasi & Arsip NAS",
            "ae",
            [tag_ae],
            "<p>SPK/BRI/2026/081 & NIB terverifikasi. Arsip tersimpan di <code>NAS-24TB:/2026/BRI_Fest/Legal/</code>.</p>",
        ),
        (
            "Desain 3D Booth, Key Visual & Materi Promosi",
            "Evaluasi & Arsip NAS",
            "creative",
            [tag_cre],
            "<p>Konsep disetujui klien. Aset master desain diunggah ke <code>NAS-24TB:/2026/BRI_Fest/Creative/</code>.</p>",
        ),
    ]
    for idx, (tname, stg_name, role_key, tags, desc) in enumerate(tasks):
        call(
            "project.task",
            "create",
            [{
                "name": tname,
                "project_id": pid,
                "stage_id": pstage_map[stg_name],
                "user_ids": [(6, 0, [user_map[role_key]])],
                "tag_ids": [(6, 0, tags)],
                "date_deadline": str(date.today() + timedelta(days=(idx + 1) * 3)),
                "description": desc,
            }],
        )
    print("8. Project Kanban & Task RAP created cleanly.")
    print("\nALL DONE!")


if __name__ == "__main__":
    main()
