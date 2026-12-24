-- =====================================================================
-- FINAL PROJECT LAB DATABASE - MiawCare
-- Sistem Informasi Adopsi Hewan dan Donasi
-- DBMS : PostgreSQL (pgAdmin 4)
--
-- Isi  : 14 tabel, 3 view, 3 stored procedure, 3 trigger, data contoh
-- Cara : buat database "miawcare" -> Query Tool -> buka file ini -> F5
--        (menjalankan ulang file ini akan MERESET semua data)
-- =====================================================================

DROP VIEW IF EXISTS vw_animals, vw_campaign_summary, vw_donation_report CASCADE;
DROP TABLE IF EXISTS favorites, fund_usages, donations, payment_methods, campaigns,
    adoption_logs, adoptions, animal_health_tags, health_tags, animals,
    breeds, categories, shelters, users CASCADE;

-- =====================================================================
-- 1. TABEL (DDL)
-- =====================================================================

-- 1) Akun semua pengguna: Admin, Shelter, Customer
CREATE TABLE users (
    user_id       INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    full_name     VARCHAR(100) NOT NULL,
    email         VARCHAR(100) NOT NULL UNIQUE,
    phone         VARCHAR(20)  NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role          VARCHAR(10)  NOT NULL DEFAULT 'Customer'
                  CHECK (role IN ('Admin','Shelter','Customer')),
    city          VARCHAR(60)  NOT NULL DEFAULT 'Malang',
    created_at    TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 2) Profil shelter, 1 akun Shelter mengelola 1 shelter
CREATE TABLE shelters (
    shelter_id   INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id      INT          NOT NULL UNIQUE REFERENCES users(user_id),
    shelter_name VARCHAR(100) NOT NULL,
    address      VARCHAR(200) NOT NULL,
    district     VARCHAR(60)  NOT NULL,
    phone        VARCHAR(20)  NOT NULL,
    description  TEXT,
    is_verified  BOOLEAN      NOT NULL DEFAULT FALSE
);

-- 3) Kategori hewan
CREATE TABLE categories (
    category_id   INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    category_name VARCHAR(30) NOT NULL UNIQUE
);

-- 4) Ras hewan
CREATE TABLE breeds (
    breed_id    INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    category_id INT         NOT NULL REFERENCES categories(category_id),
    breed_name  VARCHAR(60) NOT NULL,
    UNIQUE (category_id, breed_name)
);

-- 5) Hewan (usia dihitung dari birth_date, jadi tidak disimpan)
CREATE TABLE animals (
    animal_id    INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    shelter_id   INT          NOT NULL REFERENCES shelters(shelter_id),
    breed_id     INT          NOT NULL REFERENCES breeds(breed_id),
    animal_name  VARCHAR(60)  NOT NULL,
    gender       VARCHAR(6)   NOT NULL CHECK (gender IN ('Jantan','Betina')),
    birth_date   DATE         NOT NULL,
    weight_kg    NUMERIC(5,2) NOT NULL CHECK (weight_kg > 0),
    temperament  VARCHAR(100) NOT NULL,
    rescue_story TEXT,
    photo        VARCHAR(255),
    status       VARCHAR(15)  NOT NULL DEFAULT 'Tersedia'
                 CHECK (status IN ('Tersedia','Dalam Proses','Diadopsi','Nonaktif')),
    created_at   TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 6) Label kondisi kesehatan
CREATE TABLE health_tags (
    tag_id   INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tag_name VARCHAR(40) NOT NULL UNIQUE
);

-- 7) Relasi M:N hewan dan label kesehatan
CREATE TABLE animal_health_tags (
    animal_id INT NOT NULL REFERENCES animals(animal_id) ON DELETE CASCADE,
    tag_id    INT NOT NULL REFERENCES health_tags(tag_id),
    PRIMARY KEY (animal_id, tag_id)
);

-- 8) Pengajuan adopsi
CREATE TABLE adoptions (
    adoption_id  INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id      INT         NOT NULL REFERENCES users(user_id),
    animal_id    INT         NOT NULL REFERENCES animals(animal_id),
    reason       TEXT        NOT NULL,
    housing      VARCHAR(100) NOT NULL,
    status       VARCHAR(12) NOT NULL DEFAULT 'Formulir'
                 CHECK (status IN ('Formulir','Survei','Disetujui','Selesai','Ditolak','Dibatalkan')),
    admin_note   TEXT,
    processed_by INT         REFERENCES users(user_id),
    applied_at   TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- satu customer hanya boleh punya 1 pengajuan aktif untuk hewan yang sama
CREATE UNIQUE INDEX uq_adoption_active ON adoptions (user_id, animal_id)
    WHERE status IN ('Formulir','Survei','Disetujui');

-- 9) Riwayat perubahan status adopsi (diisi otomatis oleh trigger)
CREATE TABLE adoption_logs (
    log_id      INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    adoption_id INT         NOT NULL REFERENCES adoptions(adoption_id) ON DELETE CASCADE,
    old_status  VARCHAR(12),
    new_status  VARCHAR(12) NOT NULL,
    changed_by  INT         REFERENCES users(user_id),
    changed_at  TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 10) Kampanye donasi
CREATE TABLE campaigns (
    campaign_id   INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    shelter_id    INT           NOT NULL REFERENCES shelters(shelter_id),
    title         VARCHAR(120)  NOT NULL,
    description   TEXT          NOT NULL,
    target_amount NUMERIC(14,0) NOT NULL CHECK (target_amount > 0),
    start_date    DATE          NOT NULL DEFAULT CURRENT_DATE,
    end_date      DATE          NOT NULL,
    photo         VARCHAR(255),
    CHECK (end_date >= start_date)
);

-- 11) Metode pembayaran
CREATE TABLE payment_methods (
    method_id   INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    method_name VARCHAR(40)  NOT NULL UNIQUE,
    description VARCHAR(100) NOT NULL
);

-- 12) Donasi
CREATE TABLE donations (
    donation_id  INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id      INT           NOT NULL REFERENCES users(user_id),
    campaign_id  INT           NOT NULL REFERENCES campaigns(campaign_id),
    method_id    INT           NOT NULL REFERENCES payment_methods(method_id),
    amount       NUMERIC(14,0) NOT NULL CHECK (amount >= 10000),
    message      VARCHAR(255),
    is_anonymous BOOLEAN       NOT NULL DEFAULT FALSE,
    status       VARCHAR(10)   NOT NULL DEFAULT 'Berhasil'
                 CHECK (status IN ('Berhasil','Dibatalkan')),
    donated_at   TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 13) Penggunaan dana donasi (transparansi)
CREATE TABLE fund_usages (
    usage_id    INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    campaign_id INT           NOT NULL REFERENCES campaigns(campaign_id),
    item_name   VARCHAR(100)  NOT NULL,
    amount      NUMERIC(14,0) NOT NULL CHECK (amount > 0),
    usage_date  DATE          NOT NULL DEFAULT CURRENT_DATE,
    note        VARCHAR(200)
);

-- 14) Hewan favorit customer (relasi M:N)
CREATE TABLE favorites (
    user_id   INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    animal_id INT NOT NULL REFERENCES animals(animal_id) ON DELETE CASCADE,
    saved_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, animal_id)
);

-- =====================================================================
-- 2. TRIGGER
-- =====================================================================

-- Trigger 1: catat setiap perubahan status adopsi ke adoption_logs
CREATE OR REPLACE FUNCTION fn_log_adoption() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO adoption_logs (adoption_id, old_status, new_status, changed_by, changed_at)
        VALUES (NEW.adoption_id, NULL, NEW.status, NEW.user_id, NEW.applied_at);
    ELSIF NEW.status <> OLD.status THEN
        INSERT INTO adoption_logs (adoption_id, old_status, new_status, changed_by)
        VALUES (NEW.adoption_id, OLD.status, NEW.status, NEW.processed_by);
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_log_adoption
AFTER INSERT OR UPDATE ON adoptions
FOR EACH ROW EXECUTE FUNCTION fn_log_adoption();

-- Trigger 2: status hewan ikut berubah saat status adopsi berubah
CREATE OR REPLACE FUNCTION fn_sync_animal_status() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status = 'Disetujui' THEN
        UPDATE animals SET status = 'Dalam Proses' WHERE animal_id = NEW.animal_id;
        -- pengajuan lain untuk hewan yang sama otomatis ditolak
        UPDATE adoptions
        SET status = 'Ditolak', processed_by = NEW.processed_by,
            admin_note = 'Hewan sudah disetujui untuk adopter lain.'
        WHERE animal_id = NEW.animal_id
          AND adoption_id <> NEW.adoption_id
          AND status IN ('Formulir','Survei');
    ELSIF NEW.status = 'Selesai' THEN
        UPDATE animals SET status = 'Diadopsi' WHERE animal_id = NEW.animal_id;
    ELSIF OLD.status = 'Disetujui' AND NEW.status IN ('Ditolak','Dibatalkan') THEN
        UPDATE animals SET status = 'Tersedia' WHERE animal_id = NEW.animal_id;
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_sync_animal_status
AFTER UPDATE OF status ON adoptions
FOR EACH ROW WHEN (NEW.status IS DISTINCT FROM OLD.status)
EXECUTE FUNCTION fn_sync_animal_status();

-- Trigger 3: dana yang dipakai tidak boleh melebihi dana terkumpul
CREATE OR REPLACE FUNCTION fn_check_fund_usage() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
DECLARE
    v_collected NUMERIC;
    v_used      NUMERIC;
BEGIN
    PERFORM 1 FROM campaigns WHERE campaign_id = NEW.campaign_id FOR UPDATE;
    SELECT COALESCE(SUM(amount), 0) INTO v_collected
    FROM donations WHERE campaign_id = NEW.campaign_id AND status = 'Berhasil';
    SELECT COALESCE(SUM(amount), 0) INTO v_used
    FROM fund_usages WHERE campaign_id = NEW.campaign_id AND usage_id <> NEW.usage_id;

    IF v_used + NEW.amount > v_collected THEN
        RAISE EXCEPTION 'Dana tidak cukup. Sisa dana kampanye ini Rp %',
            REPLACE(TRIM(TO_CHAR(v_collected - v_used, '999,999,999,990')), ',', '.');
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_check_fund_usage
BEFORE INSERT OR UPDATE ON fund_usages
FOR EACH ROW EXECUTE FUNCTION fn_check_fund_usage();

-- =====================================================================
-- 3. VIEW
-- =====================================================================

-- View 1: data hewan lengkap (gabungan 6 tabel)
CREATE VIEW vw_animals AS
SELECT a.animal_id, a.animal_name, c.category_id, c.category_name, b.breed_id, b.breed_name,
       a.gender, a.birth_date,
       (EXTRACT(YEAR FROM AGE(a.birth_date)) * 12 + EXTRACT(MONTH FROM AGE(a.birth_date)))::INT AS age_months,
       a.weight_kg, a.temperament, a.rescue_story, a.photo, a.status, a.created_at,
       s.shelter_id, s.shelter_name, s.district, s.phone AS shelter_phone, s.is_verified,
       COALESCE(STRING_AGG(t.tag_name, ', ' ORDER BY t.tag_id), '') AS health_tags
FROM animals a
JOIN breeds b     ON b.breed_id = a.breed_id
JOIN categories c ON c.category_id = b.category_id
JOIN shelters s   ON s.shelter_id = a.shelter_id
LEFT JOIN animal_health_tags aht ON aht.animal_id = a.animal_id
LEFT JOIN health_tags t          ON t.tag_id = aht.tag_id
GROUP BY a.animal_id, c.category_id, b.breed_id, s.shelter_id;

-- View 2: ringkasan kampanye (dana terkumpul, terpakai, progres)
CREATE VIEW vw_campaign_summary AS
SELECT c.campaign_id, c.shelter_id, s.shelter_name, s.is_verified, c.title, c.description, c.photo,
       c.target_amount, c.start_date, c.end_date,
       COALESCE(d.collected, 0) AS collected,
       COALESCE(d.donors, 0)    AS donors,
       COALESCE(u.used, 0)      AS used,
       COALESCE(d.collected, 0) - COALESCE(u.used, 0) AS remaining,
       FLOOR(COALESCE(d.collected, 0) * 100 / c.target_amount)::INT AS progress_pct,
       GREATEST(c.end_date - CURRENT_DATE, 0) AS days_left,
       CASE WHEN CURRENT_DATE BETWEEN c.start_date AND c.end_date
            THEN 'Aktif' ELSE 'Berakhir' END AS campaign_status
FROM campaigns c
JOIN shelters s ON s.shelter_id = c.shelter_id
LEFT JOIN (SELECT campaign_id, SUM(amount) AS collected, COUNT(DISTINCT user_id) AS donors
           FROM donations WHERE status = 'Berhasil' GROUP BY campaign_id) d
       ON d.campaign_id = c.campaign_id
LEFT JOIN (SELECT campaign_id, SUM(amount) AS used
           FROM fund_usages GROUP BY campaign_id) u
       ON u.campaign_id = c.campaign_id;

-- View 3: laporan donasi per bulan dan metode pembayaran
CREATE VIEW vw_donation_report AS
SELECT TO_CHAR(d.donated_at, 'YYYY-MM') AS month, m.method_name,
       COUNT(*) AS total_transactions, SUM(d.amount) AS total_amount,
       ROUND(AVG(d.amount)) AS average_amount
FROM donations d
JOIN payment_methods m ON m.method_id = d.method_id
WHERE d.status = 'Berhasil'
GROUP BY TO_CHAR(d.donated_at, 'YYYY-MM'), m.method_name;

-- =====================================================================
-- 4. STORED PROCEDURE
-- =====================================================================

-- Procedure 1: customer mengajukan adopsi
CREATE OR REPLACE PROCEDURE sp_apply_adoption(
    p_user_id INT, p_animal_id INT, p_reason TEXT, p_housing VARCHAR)
LANGUAGE plpgsql AS $$
DECLARE
    v_status VARCHAR;
BEGIN
    SELECT status INTO v_status FROM animals WHERE animal_id = p_animal_id FOR UPDATE;
    IF v_status IS NULL THEN
        RAISE EXCEPTION 'Hewan tidak ditemukan';
    ELSIF v_status <> 'Tersedia' THEN
        RAISE EXCEPTION 'Hewan ini sedang tidak tersedia untuk diadopsi';
    END IF;
    IF EXISTS (SELECT 1 FROM adoptions
               WHERE user_id = p_user_id AND animal_id = p_animal_id
                 AND status IN ('Formulir','Survei','Disetujui')) THEN
        RAISE EXCEPTION 'Kamu masih punya pengajuan aktif untuk hewan ini';
    END IF;
    INSERT INTO adoptions (user_id, animal_id, reason, housing)
    VALUES (p_user_id, p_animal_id, p_reason, p_housing);
END $$;

-- Procedure 2: ubah status adopsi, urutannya tidak boleh loncat
-- Formulir -> Survei -> Disetujui -> Selesai
CREATE OR REPLACE PROCEDURE sp_process_adoption(
    p_adoption_id INT, p_new_status VARCHAR, p_actor_id INT, p_note TEXT DEFAULT NULL)
LANGUAGE plpgsql AS $$
DECLARE
    v_animal INT;
    v_old    VARCHAR;
BEGIN
    SELECT animal_id INTO v_animal FROM adoptions WHERE adoption_id = p_adoption_id;
    IF v_animal IS NULL THEN
        RAISE EXCEPTION 'Pengajuan tidak ditemukan';
    END IF;
    PERFORM 1 FROM animals WHERE animal_id = v_animal FOR UPDATE;
    SELECT status INTO v_old FROM adoptions WHERE adoption_id = p_adoption_id FOR UPDATE;

    IF NOT ((v_old = 'Formulir'  AND p_new_status IN ('Survei','Ditolak','Dibatalkan'))
         OR (v_old = 'Survei'    AND p_new_status IN ('Disetujui','Ditolak','Dibatalkan'))
         OR (v_old = 'Disetujui' AND p_new_status IN ('Selesai','Ditolak','Dibatalkan'))) THEN
        RAISE EXCEPTION 'Status tidak bisa diubah dari % ke %', v_old, p_new_status;
    END IF;
    IF p_new_status = 'Disetujui'
       AND (SELECT status FROM animals WHERE animal_id = v_animal) <> 'Tersedia' THEN
        RAISE EXCEPTION 'Hewan ini sedang tidak tersedia untuk diadopsi';
    END IF;

    UPDATE adoptions
    SET status = p_new_status, processed_by = p_actor_id,
        admin_note = COALESCE(NULLIF(p_note, ''), admin_note)
    WHERE adoption_id = p_adoption_id;
END $$;

-- Procedure 3: customer berdonasi ke kampanye yang masih aktif
CREATE OR REPLACE PROCEDURE sp_make_donation(
    p_user_id INT, p_campaign_id INT, p_method_id INT,
    p_amount NUMERIC, p_message VARCHAR DEFAULT NULL, p_anonymous BOOLEAN DEFAULT FALSE)
LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM vw_campaign_summary
                   WHERE campaign_id = p_campaign_id AND campaign_status = 'Aktif' AND is_verified) THEN
        RAISE EXCEPTION 'Kampanye ini tidak aktif';
    END IF;
    IF p_amount < 10000 THEN
        RAISE EXCEPTION 'Minimal donasi Rp 10.000';
    END IF;
    INSERT INTO donations (user_id, campaign_id, method_id, amount, message, is_anonymous)
    VALUES (p_user_id, p_campaign_id, p_method_id, p_amount, NULLIF(p_message, ''), p_anonymous);
END $$;

-- =====================================================================
-- 5. DATA CONTOH (semua fiktif). Password semua akun: miaw1234
-- =====================================================================

INSERT INTO users (full_name, email, phone, password_hash, role, city, created_at) VALUES
('Admin MiawCare',   'admin@miawcare.test',    '081200000001', 'pbkdf2:sha256:200000$U7wlC4CvTI7Ba8iz$d92099b0d30ee78a13fdf82e97fbaa8ebf052600a9f7345af09c9f675fbbacad', 'Admin',    'Malang', '2026-10-01 08:00'),
('Sarah Amalia',     'shelter@miawcare.test',  '081200000002', 'pbkdf2:sha256:200000$U7wlC4CvTI7Ba8iz$d92099b0d30ee78a13fdf82e97fbaa8ebf052600a9f7345af09c9f675fbbacad', 'Shelter',  'Malang', '2026-10-02 09:00'),
('Reno Saputra',     'shelter2@miawcare.test', '081200000003', 'pbkdf2:sha256:200000$U7wlC4CvTI7Ba8iz$d92099b0d30ee78a13fdf82e97fbaa8ebf052600a9f7345af09c9f675fbbacad', 'Shelter',  'Malang', '2026-10-05 10:00'),
('Nadia Kusuma',     'nadia@miawcare.test',    '081200000004', 'pbkdf2:sha256:200000$U7wlC4CvTI7Ba8iz$d92099b0d30ee78a13fdf82e97fbaa8ebf052600a9f7345af09c9f675fbbacad', 'Customer', 'Malang', '2026-10-10 11:00'),
('Bima Pratama',     'bima@miawcare.test',     '081200000005', 'pbkdf2:sha256:200000$U7wlC4CvTI7Ba8iz$d92099b0d30ee78a13fdf82e97fbaa8ebf052600a9f7345af09c9f675fbbacad', 'Customer', 'Malang', '2026-10-12 12:00'),
('Siti Rahmawati',   'siti@miawcare.test',     '081200000006', 'pbkdf2:sha256:200000$U7wlC4CvTI7Ba8iz$d92099b0d30ee78a13fdf82e97fbaa8ebf052600a9f7345af09c9f675fbbacad', 'Customer', 'Malang', '2026-10-20 13:00'),
('Dimas Wijaya',     'dimas@miawcare.test',    '081200000007', 'pbkdf2:sha256:200000$U7wlC4CvTI7Ba8iz$d92099b0d30ee78a13fdf82e97fbaa8ebf052600a9f7345af09c9f675fbbacad', 'Customer', 'Batu',   '2026-11-01 14:00'),
('Anita Sari',       'anita@miawcare.test',    '081200000008', 'pbkdf2:sha256:200000$U7wlC4CvTI7Ba8iz$d92099b0d30ee78a13fdf82e97fbaa8ebf052600a9f7345af09c9f675fbbacad', 'Customer', 'Malang', '2026-11-08 15:00');

INSERT INTO shelters (user_id, shelter_name, address, district, phone, description, is_verified) VALUES
(2, 'Shelter MiawCare Malang', 'Jl. Contoh Anggrek No. 1', 'Lowokwaru', '081200000002', 'Penampungan kucing, anjing, dan kelinci terlantar di Malang.', TRUE),
(3, 'Rumah Anabul Sawojajar',  'Jl. Contoh Melati No. 2',  'Sawojajar', '081200000003', 'Rumah singgah hewan hasil rescue sebelum mendapat keluarga baru.', TRUE);

INSERT INTO categories (category_name) VALUES ('Kucing'), ('Anjing'), ('Kelinci');

INSERT INTO breeds (category_id, breed_name) VALUES
(1, 'Domestik'), (1, 'Domestik Mix Persia'), (1, 'Calico'),
(2, 'Campuran'), (2, 'Campuran Gembala'), (3, 'Mini Rex'), (3, 'Lokal');

INSERT INTO health_tags (tag_name) VALUES ('Divaksin'), ('Steril'), ('Bebas Kutu'), ('Obat Cacing');

INSERT INTO animals (shelter_id, breed_id, animal_name, gender, birth_date, weight_kg, temperament, rescue_story, photo, status, created_at) VALUES
(1, 1, 'Luna',  'Betina', '2026-04-10', 3.20, 'Jinak, aktif, ceria', 'Luna ditemukan relawan saat hujan lebat dalam keadaan basah dan kedinginan. Sekarang dia sudah pulih dan siap punya rumah baru.', 'img/luna.jpg', 'Tersedia', '2026-10-15 09:00'),
(1, 4, 'Rocky', 'Jantan', '2025-12-01', 7.50, 'Ramah, setia',        'Rocky diselamatkan dari pinggir jalan. Dia suka main lempar tangkap dan cepat akrab dengan orang baru.', 'img/rocky.jpg', 'Tersedia', '2026-10-18 09:00'),
(2, 1, 'Oreo',  'Jantan', '2026-06-05', 2.80, 'Tenang, manja',       'Oreo diserahkan warga yang menemukannya sendirian di teras rumah. Hobinya tidur di selimut.', 'img/oreo.jpg', 'Tersedia', '2026-10-25 09:00'),
(2, 6, 'Mochi', 'Betina', '2025-11-20', 1.60, 'Sangat jinak',        'Mochi dititipkan pemilik lama yang tidak bisa merawatnya lagi. Dia suka sayur hijau dan dielus.', 'img/mochi.jpg', 'Tersedia', '2026-11-02 09:00'),
(1, 2, 'Nala',  'Betina', '2026-07-15', 2.10, 'Kalem, penasaran',    'Nala ditemukan di dekat pasar bersama saudaranya. Dia butuh waktu sebentar untuk percaya, lalu jadi lengket.', 'img/nala.jpg', 'Tersedia', '2026-11-10 09:00'),
(1, 5, 'Bruno', 'Jantan', '2026-05-22', 6.30, 'Aktif, cerdas',       'Bruno dibawa ke shelter setelah berkeliaran tanpa pemilik. Sekarang dia sudah bisa duduk dan salaman.', 'img/bruno.jpg', 'Tersedia', '2026-11-20 09:00'),
(2, 5, 'Rambo', 'Jantan', '2026-06-18', 5.40, 'Sabar, pemberani',    'Kaki Rambo cedera saat ditemukan. Dia sudah melewati masa perawatan dan tinggal menunggu pulih sepenuhnya.', 'img/pasca.jpg', 'Nonaktif', '2026-12-01 09:00');

INSERT INTO animal_health_tags (animal_id, tag_id) VALUES
(1,1),(1,2),(1,3), (2,1),(2,3), (3,1), (4,3),(4,4), (5,1),(5,4), (6,1),(6,3),(6,4), (7,1);

INSERT INTO adoptions (user_id, animal_id, reason, housing, applied_at) VALUES
(4, 1, 'Saya sudah lama ingin memelihara kucing dan punya waktu merawatnya setiap hari.', 'Rumah sendiri', '2026-12-20 10:00'),
(5, 2, 'Anak saya suka anjing dan halaman rumah kami cukup luas.', 'Rumah keluarga', '2026-12-21 11:00'),
(6, 3, 'Ingin menemani kucing saya yang di rumah sendirian.', 'Rumah sendiri', '2026-12-18 09:30'),
(7, 4, 'Pernah memelihara kelinci sebelumnya dan ingin adopsi lagi.', 'Kontrakan', '2026-12-22 16:00'),
(6, 1, 'Luna kelihatan cocok dengan suasana rumah kami.', 'Rumah sendiri', '2026-12-22 19:00');

-- status diubah lewat procedure supaya trigger ikut mengisi log
CALL sp_process_adoption(1, 'Survei',    2, 'Lingkungan rumah bersih dan aman untuk kucing indoor.');
CALL sp_process_adoption(3, 'Survei',    3, 'Video rumah sudah dicek.');
CALL sp_process_adoption(3, 'Disetujui', 3, 'Serah terima dijadwalkan akhir pekan.');

INSERT INTO campaigns (shelter_id, title, description, target_amount, start_date, end_date, photo) VALUES
(1, 'Pakan Nutrisi Anak Kucing', 'Bantu kami menyediakan pakan dan susu untuk anak-anak kucing yang baru diselamatkan.', 6000000, '2026-12-01', '2027-02-28', 'img/kitten4.jpg'),
(2, 'Pemulihan Rambo dan Teman-Temannya', 'Dana dipakai untuk biaya klinik rekanan, pakan pemulihan, dan alas tidur hewan yang cedera.', 15000000, '2026-12-05', '2027-03-15', 'img/pasca.jpg'),
(1, 'Kandang Baru untuk 20 Kucing', 'Kandang lama sudah penuh. Kami ingin membuat ruang yang lebih lega dan bersih.', 10000000, '2026-12-10', '2027-03-31', 'img/kitten3.jpg');

INSERT INTO payment_methods (method_name, description) VALUES
('QRIS', 'GoPay, OVO, ShopeePay, DANA'),
('Virtual Account', 'BCA, Mandiri, BRI, BNI'),
('Kartu Debit / Kredit', 'Visa, Mastercard');

INSERT INTO donations (user_id, campaign_id, method_id, amount, message, is_anonymous, donated_at) VALUES
(4, 1, 1,  500000, 'Semoga anabulnya cepat besar dan sehat.', FALSE, '2026-12-02 10:00'),
(5, 1, 2, 1250000, NULL, FALSE, '2026-12-04 13:20'),
(6, 1, 1,  750000, 'Untuk beli susu ya.', FALSE, '2026-12-08 08:15'),
(7, 1, 1, 1000000, 'Sedikit rezeki untuk kucing-kucing manis.', TRUE, '2026-12-12 19:40'),
(8, 1, 3,  750000, NULL, FALSE, '2026-12-19 21:05'),
(8, 2, 2, 3000000, 'Cepat pulih, Rambo!', FALSE, '2026-12-06 09:00'),
(4, 2, 1, 1500000, 'Semangat untuk para relawan.', FALSE, '2026-12-09 17:30'),
(5, 2, 2, 2500000, NULL, TRUE, '2026-12-15 12:00'),
(6, 2, 1, 1200000, 'Semoga lekas punya rumah hangat.', FALSE, '2026-12-20 20:10'),
(7, 3, 1, 1100000, 'Semoga kandangnya cepat jadi.', FALSE, '2026-12-14 14:00'),
(4, 3, 2,  900000, NULL, FALSE, '2026-12-21 18:45');

INSERT INTO fund_usages (campaign_id, item_name, amount, usage_date, note) VALUES
(1, 'Pakan basah anak kucing', 1500000, '2026-12-10', 'Stok untuk 1 bulan'),
(1, 'Susu khusus kucing',       850000, '2026-12-13', NULL),
(2, 'Biaya klinik rekanan',    3200000, '2026-12-10', 'Perawatan kaki Rambo'),
(2, 'Pakan pemulihan',         1100000, '2026-12-16', NULL);

INSERT INTO favorites (user_id, animal_id) VALUES (4,1), (4,5), (5,2), (6,4);

-- =====================================================================
-- 6. CONTOH QUERY (hapus tanda -- lalu jalankan satu per satu)
-- =====================================================================
-- SELECT * FROM vw_animals WHERE status = 'Tersedia';
-- SELECT * FROM vw_campaign_summary;
-- SELECT * FROM vw_donation_report ORDER BY month, total_amount DESC;
-- CALL sp_apply_adoption(8, 5, 'Ingin merawat Nala.', 'Rumah sendiri');
-- CALL sp_make_donation(8, 3, 1, 50000, 'Semangat!', FALSE);
-- SELECT * FROM adoption_logs ORDER BY log_id;
