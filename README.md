# MiawCare

Aplikasi web untuk adopsi hewan dan donasi shelter. Final Project LAB Database.

**Dibuat dengan:** Python (Flask), PostgreSQL, HTML, dan CSS.

## Kelompok

| NIM | Nama |
|---|---|
| 2902712594 | Muhammad Rizki Fadillah |
| 2902671253 | Wirya Sutaprawira Hamzah |
| 2902732305 | I Putu Endra Puspawardana |

## Cara menjalankan

**Yang harus terinstall:** [Python 3.10+](https://www.python.org/downloads/) dan [PostgreSQL](https://www.postgresql.org/download/) (sudah termasuk pgAdmin 4).

### Windows

1. Download repository ini, lalu extract.
2. Klik dua kali `jalankan.bat`.
3. Saat ditanya Host, Port, dan User, tekan Enter. Lalu ketik password PostgreSQL.
4. Browser terbuka di http://localhost:5000. Kalau halamannya belum muncul, tunggu sebentar lalu refresh.

### Manual (Windows, macOS, Linux)

```
pip install -r requirements.txt
python setup_db.py
python app.py
```

`setup_db.py` membuat database `miawcare`, lalu menjalankan `database/miawcare.sql`. Untuk mengembalikan data ke awal, jalankan lagi dan jawab `y`.

## Akun demo

Password semua akun: `miaw1234`

| Role | Email |
|---|---|
| Admin | admin@miawcare.test |
| Shelter | shelter@miawcare.test |
| Shelter | shelter2@miawcare.test |
| Customer | nadia@miawcare.test |
| Customer | anita@miawcare.test |

## CRUD

| Data | Create | Read | Update | Delete | Role |
|---|---|---|---|---|---|
| Hewan | ya | ya | ya | ya | Shelter, Admin |
| Kampanye donasi | ya | ya | ya | ya | Shelter, Admin |
| Pengguna | ya | ya | ya | ya | Admin |
| Shelter | ya | ya | ya | ya | Shelter mengisi profil, Admin mengelola |
| Pengajuan adopsi | ya | ya | ya (status) | - | Customer mengajukan, Shelter memproses |
| Donasi | ya | ya | - | - | Customer |
| Penggunaan dana | ya | ya | - | ya | Shelter, Admin |

Data yang masih dipakai tabel lain tidak bisa dihapus, supaya riwayat adopsi dan donasi tetap utuh.

## Database

- **14 tabel:** users, shelters, categories, breeds, animals, health_tags, animal_health_tags, adoptions, adoption_logs, campaigns, payment_methods, donations, fund_usages, favorites
- **3 view:** vw_animals, vw_campaign_summary, vw_donation_report
- **3 stored procedure:** sp_apply_adoption, sp_process_adoption, sp_make_donation
- **3 trigger:** trg_log_adoption, trg_sync_animal_status, trg_check_fund_usage

Pembayaran donasi hanya simulasi. Semua data contoh fiktif.
