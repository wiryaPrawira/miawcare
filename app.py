"""MiawCare - Sistem Adopsi Hewan dan Donasi (Flask + PostgreSQL)."""
import json
import os
import secrets
import sys
from datetime import date
from functools import wraps

import psycopg2
from psycopg2 import errors
from psycopg2.extras import RealDictCursor
from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

APP_NAME = "MiawCare"          # ganti di sini kalau nama aplikasinya berubah
BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE, "config.json")
UPLOADS = os.path.join(BASE, "static", "uploads")
PHOTO_TYPES = {"jpg", "jpeg", "png", "webp"}
ACTIVE = ("Formulir", "Survei", "Disetujui")

if not os.path.exists(CONFIG_FILE):
    sys.exit("config.json belum ada. Jalankan dulu: python setup_db.py")
with open(CONFIG_FILE, encoding="utf-8") as f:
    CONFIG = json.load(f)

app = Flask(__name__)
app.secret_key = CONFIG["secret_key"]
app.config.update(MAX_CONTENT_LENGTH=5 * 1024 * 1024, SESSION_COOKIE_SAMESITE="Lax")


# ---------------------------------------------------------------- database
def db():
    if "db" not in g:
        g.db = psycopg2.connect(cursor_factory=RealDictCursor, **CONFIG["db"])
    return g.db


@app.teardown_appcontext
def close_db(_):
    conn = g.pop("db", None)
    if conn:
        conn.close()


def rows(sql, params=()):
    with db().cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def one(sql, params=()):
    result = rows(sql, params)
    return result[0] if result else None


def get_or_404(sql, params=()):
    return one(sql, params) or abort(404)


def write(work, success):
    """Jalankan perubahan data dalam 1 transaksi. Balikin True kalau berhasil."""
    try:
        with db() as conn, conn.cursor() as cur:   # commit / rollback otomatis
            work(cur)
        flash(success, "ok")
        return True
    except errors.RaiseException as e:             # pesan dari procedure / trigger
        flash(e.diag.message_primary, "error")
    except errors.UniqueViolation:
        flash("Data itu sudah ada (misalnya email sudah terdaftar).", "error")
    except errors.ForeignKeyViolation:
        flash("Data ini masih dipakai data lain, jadi tidak bisa dihapus.", "error")
    except (errors.CheckViolation, errors.NotNullViolation, errors.DataError) as e:
        app.logger.warning("Input ditolak database: %s", e)
        flash("Ada isian yang tidak valid. Cek lagi datanya.", "error")
    return False


# ---------------------------------------------------------------- helper
@app.template_filter("rp")
def rupiah(value):
    return "Rp " + f"{int(value or 0):,}".replace(",", ".")


@app.template_filter("tgl")
def tanggal(value):
    bulan = "Jan Feb Mar Apr Mei Jun Jul Agu Sep Okt Nov Des".split()
    return f"{value.day} {bulan[value.month - 1]} {value.year}" if value else "-"


@app.template_filter("usia")
def usia(months):
    if months < 1:
        return "< 1 bulan"
    return f"{months} bulan" if months < 12 else f"{months // 12} tahun"


@app.template_global()
def photo_url(path):
    return url_for("static", filename=path) if path else None


@app.template_global()
def tone(status):
    return {"Tersedia": "mint", "Disetujui": "mint", "Selesai": "mint", "Aktif": "mint",
            "Formulir": "amber", "Survei": "amber", "Dalam Proses": "amber",
            "Ditolak": "red"}.get(status, "gray")


@app.before_request
def load_user():
    g.user = g.shelter = None
    if request.endpoint == "static":
        return
    if session.get("uid"):
        g.user = one("SELECT * FROM users WHERE user_id = %s", (session["uid"],))
        if g.user and g.user["role"] == "Shelter":
            g.shelter = one("SELECT * FROM shelters WHERE user_id = %s", (g.user["user_id"],))
    session.setdefault("csrf", secrets.token_hex(16))
    if request.method == "POST" and not secrets.compare_digest(
            request.form.get("csrf", ""), session["csrf"]):
        abort(400)


@app.context_processor
def inject():
    ctx = {"app_name": APP_NAME, "user": g.get("user"), "my_shelter": g.get("shelter"),
           "csrf": session.get("csrf", ""), "waiting": 0}
    if ctx["user"] and ctx["user"]["role"] != "Customer":
        where, params = scope("a")
        ctx["waiting"] = one(
            "SELECT COUNT(*) AS n FROM adoptions d JOIN animals a USING (animal_id) "
            f"WHERE d.status IN ('Formulir','Survei') AND {where}", params)["n"]
    return ctx


def need(*roles):
    def deco(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not g.user:
                flash("Masuk dulu ya.", "error")
                return redirect(url_for("login"))
            if g.user["role"] not in roles:
                abort(403)
            if g.user["role"] == "Shelter" and not g.shelter and fn.__name__ != "my_shelter_page":
                flash("Lengkapi profil shelter dulu.", "error")
                return redirect(url_for("my_shelter_page"))
            return fn(*args, **kwargs)
        return wrapper
    return deco


def scope(alias):
    """Shelter cuma boleh lihat datanya sendiri, admin boleh semua."""
    if g.user["role"] == "Admin":
        return "TRUE", ()
    return f"{alias}.shelter_id = %s", (g.shelter["shelter_id"] if g.shelter else 0,)


def text(name, limit=2000):
    return request.form.get(name, "").strip()[:limit]


def number(name):
    """Angka dari form; format 1.000.000 juga diterima untuk rupiah."""
    raw = text(name).replace(".", "").replace(",", "")
    return int(raw) if raw.isdecimal() and len(raw) <= 12 else 0


def save_photo():
    file = request.files.get("photo")
    if not file or not file.filename:
        return None
    ext = file.filename.rsplit(".", 1)[-1].lower()
    if ext not in PHOTO_TYPES:
        flash("Foto harus JPG, PNG, atau WEBP, jadi fotonya tidak disimpan.", "error")
        return None
    name = f"{secrets.token_hex(8)}.{ext}"
    file.save(os.path.join(UPLOADS, name))
    return f"uploads/{name}"


def home_for(user):
    return url_for("home" if user["role"] == "Customer" else "dashboard")


@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(413)
def show_error(e):
    pesan = {400: "Permintaan tidak valid. Muat ulang halaman lalu coba lagi.",
             403: "Akun kamu tidak punya akses ke halaman ini.",
             404: "Halaman atau datanya tidak ditemukan.",
             413: "Ukuran foto maksimal 5 MB."}
    return render_template("error.html", code=e.code, pesan=pesan[e.code]), e.code


# ---------------------------------------------------------------- akun
@app.route("/masuk", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = one("SELECT * FROM users WHERE email = %s", (text("email").lower(),))
        if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
            session.clear()
            session["uid"] = user["user_id"]
            return redirect(home_for(user))
        flash("Email atau kata sandi salah.", "error")
    return render_template("login.html")


@app.route("/daftar", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        role = "Shelter" if text("role") == "Shelter" else "Customer"
        password = request.form.get("password", "")
        email = text("email", 100).lower()
        if not (text("full_name") and "@" in email and text("phone")):
            flash("Nama, email, dan nomor HP wajib diisi.", "error")
        elif len(password) < 8:
            flash("Kata sandi minimal 8 karakter.", "error")
        elif password != request.form.get("confirm"):
            flash("Konfirmasi kata sandi tidak sama.", "error")
        elif write(lambda cur: cur.execute(
                "INSERT INTO users (full_name, email, phone, password_hash, role) "
                "VALUES (%s, %s, %s, %s, %s)",
                (text("full_name", 100), email, text("phone", 20),
                 generate_password_hash(password, "pbkdf2:sha256"), role)),
                "Akun berhasil dibuat. Silakan masuk."):
            return redirect(url_for("login"))
    return render_template("register.html")


@app.post("/keluar")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------------------------------------------------------------- customer
@app.route("/")
def home():
    if g.user and g.user["role"] != "Customer":
        return redirect(url_for("dashboard"))
    return render_template(
        "home.html", page="home",
        campaign=one("SELECT * FROM vw_campaign_summary WHERE campaign_status = 'Aktif' "
                     "AND is_verified ORDER BY end_date LIMIT 1"),
        animals=rows("SELECT * FROM vw_animals WHERE status = 'Tersedia' AND is_verified "
                     "ORDER BY created_at LIMIT 8"),
        categories=category_counts(), favs=my_favorites())


def category_counts():
    return rows("""SELECT c.category_id, c.category_name, COUNT(v.animal_id) AS total
                   FROM categories c LEFT JOIN vw_animals v
                     ON v.category_id = c.category_id AND v.status = 'Tersedia' AND v.is_verified
                   GROUP BY c.category_id ORDER BY c.category_id""")


def my_favorites():
    if not g.user:
        return set()
    return {r["animal_id"] for r in
            rows("SELECT animal_id FROM favorites WHERE user_id = %s", (g.user["user_id"],))}


@app.route("/hewan")
def animals():
    q = request.args.get("q", "").strip()
    kategori = request.args.get("kategori", type=int)
    sql, params = "SELECT * FROM vw_animals WHERE status = 'Tersedia' AND is_verified", []
    if q:
        sql += (" AND (animal_name ILIKE %s OR breed_name ILIKE %s OR category_name ILIKE %s"
                " OR district ILIKE %s OR shelter_name ILIKE %s)")
        params += [f"%{q}%"] * 5
    if kategori:
        sql += " AND category_id = %s"
        params.append(kategori)
    return render_template("animals.html", page="animals", q=q, kategori=kategori,
                           animals=rows(sql + " ORDER BY created_at DESC", params),
                           categories=category_counts(), favs=my_favorites())


@app.route("/hewan/<int:aid>")
def animal_detail(aid):
    animal = get_or_404("SELECT * FROM vw_animals WHERE animal_id = %s AND is_verified "
                        "AND status <> 'Nonaktif'", (aid,))
    mine = g.user and one("SELECT * FROM adoptions WHERE user_id = %s AND animal_id = %s "
                          "AND status IN %s", (g.user["user_id"], aid, ACTIVE))
    return render_template("animal_detail.html", page="animals", a=animal, mine=mine,
                           favs=my_favorites())


@app.post("/hewan/<int:aid>/ajukan")
@need("Customer")
def apply_adoption(aid):
    get_or_404("SELECT 1 FROM vw_animals WHERE animal_id = %s AND is_verified", (aid,))
    if not (text("reason") and text("housing")) or not request.form.get("commit"):
        flash("Isi alasan, tempat tinggal, dan centang komitmennya dulu.", "error")
    elif write(lambda cur: cur.execute(
            "CALL sp_apply_adoption(%s, %s, %s, %s)",
            (g.user["user_id"], aid, text("reason"), text("housing", 100))),
            "Pengajuan adopsi terkirim. Pantau statusnya di sini."):
        return redirect(url_for("account"))
    return redirect(url_for("animal_detail", aid=aid))


@app.post("/hewan/<int:aid>/favorit")
@need("Customer")
def toggle_favorite(aid):
    get_or_404("SELECT 1 FROM animals WHERE animal_id = %s", (aid,))
    key = (g.user["user_id"], aid)
    if aid in my_favorites():
        write(lambda cur: cur.execute(
            "DELETE FROM favorites WHERE user_id = %s AND animal_id = %s", key), "Dihapus dari favorit.")
    else:
        write(lambda cur: cur.execute(
            "INSERT INTO favorites (user_id, animal_id) VALUES (%s, %s)", key), "Disimpan ke favorit.")
    return redirect(url_for("animal_detail", aid=aid))


@app.route("/donasi")
def campaigns():
    return render_template("campaigns.html", page="campaigns", campaigns=rows(
        "SELECT * FROM vw_campaign_summary WHERE campaign_status = 'Aktif' AND is_verified "
        "ORDER BY end_date"))


def campaign_extra(cid):
    return {
        "usages": rows("SELECT * FROM fund_usages WHERE campaign_id = %s ORDER BY usage_date DESC, usage_id DESC", (cid,)),
        "donations": rows("""SELECT d.*, u.full_name, m.method_name FROM donations d
                             JOIN users u USING (user_id) JOIN payment_methods m USING (method_id)
                             WHERE d.campaign_id = %s AND d.status = 'Berhasil'
                             ORDER BY d.donated_at DESC""", (cid,))}


@app.route("/donasi/<int:cid>", methods=["GET", "POST"])
def campaign_detail(cid):
    c = get_or_404("SELECT * FROM vw_campaign_summary WHERE campaign_id = %s AND is_verified", (cid,))
    if request.method == "POST":
        if not g.user:
            flash("Masuk dulu ya.", "error")
            return redirect(url_for("login"))
        if g.user["role"] != "Customer":
            abort(403)
        amount = number("custom") if text("custom") else number("amount")
        if write(lambda cur: cur.execute(
                "CALL sp_make_donation(%s, %s, %s, %s, %s, %s)",
                (g.user["user_id"], cid, number("method_id"), amount, text("message", 255),
                 bool(request.form.get("anonymous")))),
                f"Terima kasih! Donasi {rupiah(amount)} sudah tercatat."):
            return redirect(url_for("campaign_detail", cid=cid))
    return render_template("campaign_detail.html", page="campaigns", c=c, **campaign_extra(cid),
                           methods=rows("SELECT * FROM payment_methods ORDER BY method_id"))


@app.route("/akun", methods=["GET", "POST"])
@need("Customer")
def account():
    uid = g.user["user_id"]
    if request.method == "POST":
        if not (text("full_name") and text("phone") and text("city")):
            flash("Nama, nomor HP, dan kota wajib diisi.", "error")
        else:
            write(lambda cur: cur.execute(
                "UPDATE users SET full_name = %s, phone = %s, city = %s WHERE user_id = %s",
                (text("full_name", 100), text("phone", 20), text("city", 60), uid)),
                "Profil diperbarui.")
        return redirect(url_for("account"))
    return render_template(
        "account.html", page="account",
        adoptions=rows("""SELECT d.*, v.animal_name, v.breed_name, v.photo, v.shelter_name, v.shelter_phone
                          FROM adoptions d JOIN vw_animals v USING (animal_id)
                          WHERE d.user_id = %s ORDER BY d.applied_at DESC""", (uid,)),
        donations=rows("""SELECT d.*, c.title, m.method_name FROM donations d
                          JOIN campaigns c USING (campaign_id) JOIN payment_methods m USING (method_id)
                          WHERE d.user_id = %s ORDER BY d.donated_at DESC""", (uid,)),
        favorites=rows("""SELECT v.* FROM favorites f JOIN vw_animals v USING (animal_id)
                          WHERE f.user_id = %s AND v.status <> 'Nonaktif' ORDER BY f.saved_at DESC""", (uid,)))


@app.post("/akun/adopsi/<int:did>/batal")
@need("Customer")
def cancel_adoption(did):
    get_or_404("SELECT 1 FROM adoptions WHERE adoption_id = %s AND user_id = %s", (did, g.user["user_id"]))
    write(lambda cur: cur.execute("CALL sp_process_adoption(%s, 'Dibatalkan', %s)",
                                  (did, g.user["user_id"])), "Pengajuan dibatalkan.")
    return redirect(url_for("account"))


# ---------------------------------------------------------------- panel: dashboard
@app.route("/panel")
@need("Admin", "Shelter")
def dashboard():
    wa, pa = scope("a")
    wc, pc = scope("c")
    stats = one(f"""SELECT COUNT(*) AS total, COUNT(*) FILTER (WHERE status = 'Tersedia') AS ready,
                    COUNT(*) FILTER (WHERE status = 'Diadopsi') AS adopted FROM animals a WHERE {wa}""", pa)
    money = one(f"SELECT COALESCE(SUM(collected),0) AS collected, COUNT(*) FILTER "
                f"(WHERE campaign_status = 'Aktif') AS active FROM vw_campaign_summary c WHERE {wc}", pc)
    return render_template("panel/dashboard.html", nav="dashboard", stats=stats, money=money,
                           adoptions=adoption_list()[:5],
                           campaigns=rows(f"SELECT * FROM vw_campaign_summary c WHERE {wc} "
                                          "AND campaign_status = 'Aktif' ORDER BY end_date LIMIT 3", pc))


# ---------------------------------------------------------------- panel: CRUD hewan
@app.route("/panel/hewan")
@need("Admin", "Shelter")
def panel_animals():
    where, params = scope("v")
    q = request.args.get("q", "").strip()
    if q:
        where += " AND (animal_name ILIKE %s OR breed_name ILIKE %s OR district ILIKE %s)"
        params = (*params, *[f"%{q}%"] * 3)
    return render_template("panel/animals.html", nav="animals", q=q, animals=rows(
        f"SELECT * FROM vw_animals v WHERE {where} ORDER BY created_at DESC, animal_id DESC", params))


@app.route("/panel/hewan/tambah", methods=["GET", "POST"])
@app.route("/panel/hewan/<int:aid>/ubah", methods=["GET", "POST"])
@need("Admin", "Shelter")
def animal_form(aid=None):
    where, params = scope("v")
    animal = get_or_404(f"SELECT * FROM vw_animals v WHERE animal_id = %s AND {where}",
                        (aid, *params)) if aid else None
    if request.method == "POST":
        shelter_id = number("shelter_id") if g.user["role"] == "Admin" else g.shelter["shelter_id"]
        status = text("status")
        if animal and animal["status"] in ("Dalam Proses", "Diadopsi"):
            status = animal["status"]             # status ini diatur oleh proses adopsi
        elif status not in ("Tersedia", "Nonaktif"):
            status = "Tersedia"
        if not text("animal_name") or not text("temperament"):
            flash("Nama dan karakter wajib diisi.", "error")
        elif text("birth_date") > date.today().isoformat():
            flash("Tanggal lahir tidak boleh di masa depan.", "error")
        else:
            photo = save_photo() or (animal and animal["photo"])
            values = (shelter_id, number("breed_id"), text("animal_name", 60), text("gender"),
                      text("birth_date") or None, text("weight_kg").replace(",", ".") or None,
                      text("temperament", 100), text("rescue_story"), photo, status)

            def work(cur):
                if animal:
                    cur.execute("""UPDATE animals SET shelter_id=%s, breed_id=%s, animal_name=%s, gender=%s,
                                   birth_date=%s, weight_kg=%s, temperament=%s, rescue_story=%s, photo=%s,
                                   status=%s WHERE animal_id=%s""", (*values, aid))
                    new_id = aid
                else:
                    cur.execute("""INSERT INTO animals (shelter_id, breed_id, animal_name, gender, birth_date,
                                   weight_kg, temperament, rescue_story, photo, status)
                                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING animal_id""", values)
                    new_id = cur.fetchone()["animal_id"]
                cur.execute("DELETE FROM animal_health_tags WHERE animal_id = %s", (new_id,))
                for tag in set(request.form.getlist("tags", type=int)):
                    cur.execute("INSERT INTO animal_health_tags VALUES (%s, %s)", (new_id, tag))

            if write(work, f"Data {values[2]} {'diperbarui' if animal else 'ditambahkan'}."):
                return redirect(url_for("panel_animals"))
    return render_template(
        "panel/animal_form.html", nav="animals", a=animal,
        breeds=rows("SELECT * FROM breeds JOIN categories USING (category_id) ORDER BY category_id, breed_name"),
        shelters=rows("SELECT * FROM shelters ORDER BY shelter_name"),
        tags=rows("SELECT * FROM health_tags ORDER BY tag_id"),
        picked={r["tag_id"] for r in rows("SELECT tag_id FROM animal_health_tags WHERE animal_id = %s", (aid,))})


@app.post("/panel/hewan/<int:aid>/hapus")
@need("Admin", "Shelter")
def animal_delete(aid):
    where, params = scope("a")
    animal = get_or_404(f"SELECT * FROM animals a WHERE animal_id = %s AND {where}", (aid, *params))
    write(lambda cur: cur.execute("DELETE FROM animals WHERE animal_id = %s", (aid,)),
          f"Data {animal['animal_name']} dihapus.")
    return redirect(url_for("panel_animals"))


# ---------------------------------------------------------------- panel: adopsi
def adoption_list():
    where, params = scope("v")
    return rows(f"""SELECT d.*, u.full_name, u.email, u.phone, u.city, v.animal_name, v.breed_name,
                           v.age_months, v.photo, v.shelter_name
                    FROM adoptions d JOIN users u USING (user_id) JOIN vw_animals v USING (animal_id)
                    WHERE {where}
                    ORDER BY (d.status IN ('Formulir','Survei','Disetujui')) DESC, d.applied_at DESC""", params)


@app.route("/panel/adopsi")
@need("Admin", "Shelter")
def panel_adoptions():
    items = adoption_list()
    pick = request.args.get("id", type=int)
    current = next((i for i in items if i["adoption_id"] == pick), items[0] if items else None)
    logs = current and rows("""SELECT l.*, u.full_name FROM adoption_logs l LEFT JOIN users u
                               ON u.user_id = l.changed_by WHERE adoption_id = %s ORDER BY log_id""",
                            (current["adoption_id"],))
    return render_template("panel/adoptions.html", nav="adoptions", items=items, d=current, logs=logs)


@app.post("/panel/adopsi/<int:did>/proses")
@need("Admin", "Shelter")
def process_adoption(did):
    if did not in {i["adoption_id"] for i in adoption_list()}:
        abort(404)
    status = text("status")
    if status not in ("Survei", "Disetujui", "Selesai", "Ditolak"):
        abort(400)
    write(lambda cur: cur.execute("CALL sp_process_adoption(%s, %s, %s, %s)",
                                  (did, status, g.user["user_id"], text("note"))),
          f"Status pengajuan diubah jadi {status}.")
    return redirect(url_for("panel_adoptions", id=did))


# ---------------------------------------------------------------- panel: CRUD kampanye
@app.route("/panel/kampanye")
@need("Admin", "Shelter")
def panel_campaigns():
    where, params = scope("c")
    return render_template("panel/campaigns.html", nav="campaigns", campaigns=rows(
        f"SELECT * FROM vw_campaign_summary c WHERE {where} ORDER BY campaign_id DESC", params))


def own_campaign(cid):
    where, params = scope("c")
    return get_or_404(f"SELECT * FROM vw_campaign_summary c WHERE campaign_id = %s AND {where}", (cid, *params))


@app.route("/panel/kampanye/<int:cid>")
@need("Admin", "Shelter")
def panel_campaign(cid):
    return render_template("panel/campaign.html", nav="campaigns", c=own_campaign(cid),
                           today=date.today().isoformat(), **campaign_extra(cid))


@app.route("/panel/kampanye/tambah", methods=["GET", "POST"])
@app.route("/panel/kampanye/<int:cid>/ubah", methods=["GET", "POST"])
@need("Admin", "Shelter")
def campaign_form(cid=None):
    c = own_campaign(cid) if cid else None
    if request.method == "POST":
        shelter_id = number("shelter_id") if g.user["role"] == "Admin" else g.shelter["shelter_id"]
        if not text("title") or not text("description"):
            flash("Judul dan deskripsi wajib diisi.", "error")
        elif text("end_date") < text("start_date"):
            flash("Tanggal selesai harus setelah tanggal mulai.", "error")
        else:
            values = (shelter_id, text("title", 120), text("description"), number("target_amount"),
                      text("start_date") or None, text("end_date") or None,
                      save_photo() or (c and c["photo"]))
            if c:
                sql, params = """UPDATE campaigns SET shelter_id=%s, title=%s, description=%s, target_amount=%s,
                                 start_date=%s, end_date=%s, photo=%s WHERE campaign_id=%s""", (*values, cid)
            else:
                sql, params = """INSERT INTO campaigns (shelter_id, title, description, target_amount,
                                 start_date, end_date, photo) VALUES (%s,%s,%s,%s,%s,%s,%s)""", values
            if write(lambda cur: cur.execute(sql, params),
                     f"Kampanye {'diperbarui' if c else 'diterbitkan'}."):
                return redirect(url_for("panel_campaigns"))
    return render_template("panel/campaign_form.html", nav="campaigns", c=c, today=date.today().isoformat(),
                           shelters=rows("SELECT * FROM shelters ORDER BY shelter_name"))


@app.post("/panel/kampanye/<int:cid>/hapus")
@need("Admin", "Shelter")
def campaign_delete(cid):
    own_campaign(cid)
    write(lambda cur: cur.execute("DELETE FROM campaigns WHERE campaign_id = %s", (cid,)), "Kampanye dihapus.")
    return redirect(url_for("panel_campaigns"))


@app.post("/panel/kampanye/<int:cid>/dana")
@need("Admin", "Shelter")
def usage_add(cid):
    own_campaign(cid)
    if not text("item_name"):
        flash("Keperluan dana wajib diisi.", "error")
    else:
        write(lambda cur: cur.execute(
            "INSERT INTO fund_usages (campaign_id, item_name, amount, usage_date, note) VALUES (%s,%s,%s,%s,%s)",
            (cid, text("item_name", 100), number("amount"), text("usage_date") or None, text("note", 200) or None)),
            "Penggunaan dana dicatat.")
    return redirect(url_for("panel_campaign", cid=cid))


@app.post("/panel/kampanye/<int:cid>/dana/<int:uid>/hapus")
@need("Admin", "Shelter")
def usage_delete(cid, uid):
    own_campaign(cid)
    write(lambda cur: cur.execute("DELETE FROM fund_usages WHERE usage_id = %s AND campaign_id = %s", (uid, cid)),
          "Catatan penggunaan dana dihapus.")
    return redirect(url_for("panel_campaign", cid=cid))


# ---------------------------------------------------------------- panel: shelter
def shelter_values():
    return (text("shelter_name", 100), text("address", 200), text("district", 60),
            text("phone", 20), text("description"))


@app.route("/panel/profil", methods=["GET", "POST"])
@need("Shelter")
def my_shelter_page():
    if request.method == "POST":
        values = shelter_values()
        if not all(values[:4]):
            flash("Nama, alamat, kecamatan, dan nomor HP wajib diisi.", "error")
        elif write(lambda cur: cur.execute(
                """INSERT INTO shelters (shelter_name, address, district, phone, description, user_id)
                   VALUES (%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (user_id) DO UPDATE SET shelter_name = EXCLUDED.shelter_name,
                     address = EXCLUDED.address, district = EXCLUDED.district,
                     phone = EXCLUDED.phone, description = EXCLUDED.description""",
                (*values, g.user["user_id"])), "Profil shelter disimpan."):
            return redirect(url_for("my_shelter_page"))
    return render_template("panel/shelter_form.html", nav="profile", s=g.shelter, own=True)


@app.route("/panel/shelter")
@need("Admin")
def panel_shelters():
    return render_template("panel/shelters.html", nav="shelters", shelters=rows(
        """SELECT s.*, u.full_name, COUNT(a.animal_id) AS animals FROM shelters s
           JOIN users u USING (user_id) LEFT JOIN animals a USING (shelter_id)
           GROUP BY s.shelter_id, u.user_id ORDER BY s.is_verified, s.shelter_name"""))


@app.route("/panel/shelter/<int:sid>/ubah", methods=["GET", "POST"])
@need("Admin")
def shelter_form(sid):
    s = get_or_404("SELECT * FROM shelters WHERE shelter_id = %s", (sid,))
    if request.method == "POST":
        values = shelter_values()
        if not all(values[:4]):
            flash("Nama, alamat, kecamatan, dan nomor HP wajib diisi.", "error")
        elif write(lambda cur: cur.execute(
                """UPDATE shelters SET shelter_name=%s, address=%s, district=%s, phone=%s, description=%s
                   WHERE shelter_id=%s""", (*values, sid)), "Data shelter diperbarui."):
            return redirect(url_for("panel_shelters"))
    return render_template("panel/shelter_form.html", nav="shelters", s=s, own=False)


@app.post("/panel/shelter/<int:sid>/verifikasi")
@need("Admin")
def shelter_verify(sid):
    write(lambda cur: cur.execute("UPDATE shelters SET is_verified = NOT is_verified WHERE shelter_id = %s", (sid,)),
          "Status verifikasi shelter diubah.")
    return redirect(url_for("panel_shelters"))


@app.post("/panel/shelter/<int:sid>/hapus")
@need("Admin")
def shelter_delete(sid):
    write(lambda cur: cur.execute("DELETE FROM shelters WHERE shelter_id = %s", (sid,)), "Shelter dihapus.")
    return redirect(url_for("panel_shelters"))


# ---------------------------------------------------------------- panel: CRUD pengguna (admin)
@app.route("/panel/pengguna")
@need("Admin")
def panel_users():
    q = request.args.get("q", "").strip()
    return render_template("panel/users.html", nav="users", q=q, users=rows(
        "SELECT * FROM users WHERE full_name ILIKE %s OR email ILIKE %s ORDER BY user_id DESC", [f"%{q}%"] * 2))


@app.route("/panel/pengguna/tambah", methods=["GET", "POST"])
@app.route("/panel/pengguna/<int:uid>/ubah", methods=["GET", "POST"])
@need("Admin")
def user_form(uid=None):
    u = get_or_404("SELECT * FROM users WHERE user_id = %s", (uid,)) if uid else None
    if request.method == "POST":
        password = request.form.get("password", "")
        email = text("email", 100).lower()
        # role akun sendiri tidak bisa diubah, supaya admin tidak terkunci keluar
        role = u["role"] if u and uid == g.user["user_id"] else text("role")
        if not (text("full_name") and "@" in email and text("phone") and text("city")):
            flash("Nama, email, nomor HP, dan kota wajib diisi.", "error")
        elif (password or not u) and len(password) < 8:
            flash("Kata sandi minimal 8 karakter.", "error")
        else:
            hashed = generate_password_hash(password, "pbkdf2:sha256") if password else u["password_hash"]
            values = (text("full_name", 100), email, text("phone", 20), text("city", 60), role, hashed)
            if u:
                sql, params = """UPDATE users SET full_name=%s, email=%s, phone=%s, city=%s, role=%s,
                                 password_hash=%s WHERE user_id=%s""", (*values, uid)
            else:
                sql, params = """INSERT INTO users (full_name, email, phone, city, role, password_hash)
                                 VALUES (%s,%s,%s,%s,%s,%s)""", values
            if write(lambda cur: cur.execute(sql, params), f"Pengguna {'diperbarui' if u else 'ditambahkan'}."):
                return redirect(url_for("panel_users"))
    return render_template("panel/user_form.html", nav="users", u=u)


@app.post("/panel/pengguna/<int:uid>/hapus")
@need("Admin")
def user_delete(uid):
    if uid == g.user["user_id"]:
        flash("Kamu tidak bisa menghapus akunmu sendiri.", "error")
    else:
        write(lambda cur: cur.execute("DELETE FROM users WHERE user_id = %s", (uid,)), "Pengguna dihapus.")
    return redirect(url_for("panel_users"))


# ---------------------------------------------------------------- panel: laporan (admin)
@app.route("/panel/laporan")
@need("Admin")
def report():
    return render_template("panel/report.html", nav="report",
                           campaigns=rows("SELECT * FROM vw_campaign_summary ORDER BY collected DESC"),
                           monthly=rows("SELECT * FROM vw_donation_report ORDER BY month DESC, total_amount DESC"),
                           total=one("SELECT COALESCE(SUM(collected),0) AS collected, COALESCE(SUM(used),0) AS used, "
                                     "COALESCE(SUM(remaining),0) AS remaining FROM vw_campaign_summary"))


if __name__ == "__main__":
    print(f"\n{APP_NAME} jalan di http://localhost:5000  (tekan Ctrl+C untuk berhenti)\n")
    app.run(host="127.0.0.1", port=5000)
