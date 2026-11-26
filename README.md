# mutasi-bank

**Ubah mutasi rekening / e-statement bank Indonesia menjadi data yang rapi.**
PDF, CSV, atau XLSX dari BCA, Mandiri, BRI, BNI, dan bank lain menjadi **CSV / JSON / OFX** dalam satu perintah.

```bash
pip install mutasi-bank
mutasi estatement_feb.pdf -p PASSWORDPDF -o feb.csv
```

```
estatement_feb.pdf: bca, 47 transaksi, debit 8.240.500,00, kredit 12.000.000,00, saldo cocok
```

> *English:* a parser for Indonesian bank statements (PDF/CSV/XLSX) that outputs CSV, JSON or OFX, auto-detects the bank, and validates the running balance so you know the numbers are right.

## Kenapa?

Setiap UMKM, akuntan, dan developer aplikasi keuangan di Indonesia akhirnya menulis ulang parser mutasi yang sama. Yang ada di GitHub tersebar: satu repo per bank, banyak yang sudah mati. `mutasi-bank` ingin menjadi **satu tempat** untuk semua bank, dengan format output yang sama.

## Fitur

- **Deteksi otomatis** bank dan format file.
- **PDF berpassword** (e-statement yang dikirim lewat email) dengan opsi `-p`.
- **Format angka Indonesia & Inggris**: `1.234.567,89`, `1,234,567.89`, `Rp 15.000`, `(1.000,00)`, akhiran `DB`/`CR`/`D`/`K`.
- **Tanggal Indonesia**: `05/02`, `05-Agu-2026`, `5 Desember 2026`, dan tahun diambil dari "Periode".
- **Keterangan multi-baris** digabung otomatis.
- **Arah debit/kredit disimpulkan dari perubahan saldo** jika bank tidak mencantumkan DB/CR.
- **Validasi saldo berjalan** (`--check`): setiap baris dicek terhadap saldo yang tercetak, jadi kesalahan parsing langsung ketahuan.
- Export **CSV**, **JSON**, **OFX** (bisa di-import ke GnuCash, HomeBank, Money Manager Ex, dan software akuntansi lain).
- ID transaksi stabil untuk de-duplikasi saat menggabungkan banyak file.

## Bank yang didukung

| Parser | Input | Status |
|---|---|---|
| `bca` | e-Statement PDF (Tahapan) | ✅ diuji dengan fixture sintetis, **butuh verifikasi PDF asli** |
| `bca-csv` | KlikBCA / myBCA "Mutasi Rekening" CSV | ✅ diuji dengan fixture sintetis |
| `mandiri`, `bri`, `bni` | PDF dengan kolom Debit / Kredit / Saldo | 🟡 memakai parser generik, **butuh contoh asli** |
| `generic` | PDF/TXT apa pun dengan satu transaksi per baris | ✅ |
| `generic-csv` | CSV/XLSX apa pun dengan header yang bisa dikenali | ✅ |

`mutasi --list` menampilkan semua parser. Paksa parser tertentu dengan `-b bca`.

**Format bank Anda tidak terbaca?** Buka issue dan lampirkan contoh yang sudah **dianonimkan** (ganti nama, nomor rekening, dan nominal). Fixture baru adalah kontribusi paling berharga untuk proyek ini.

## Penggunaan

```bash
mutasi mutasi.csv                         # CSV ke stdout
mutasi estatement.pdf -p 01011990 -o out.json
mutasi jan.pdf feb.pdf mar.pdf -o q1.ofx  # gabung beberapa file
mutasi export.xlsx --check                # exit 1 kalau saldo tidak cocok
```

### Python

```python
import mutasi

st = mutasi.parse("estatement.pdf", password="01011990")
print(st.bank, st.account_number, st.period)
print(st.total_debit, st.total_credit)
for t in st.transactions:
    print(t.date, t.description, t.amount, t.balance)

assert st.validate() == []   # saldo berjalan konsisten
```

`amount` bertanda: **positif = uang masuk (kredit)**, **negatif = uang keluar (debit)**.

### Kolom CSV

`date, description, debit, credit, amount, balance, type, reference, bank, id`

## Menambah bank baru

Parser adalah fungsi biasa yang didaftarkan dengan decorator:

```python
from mutasi.parsers.base import text_parser
from mutasi.parsers.text import parse_generic_text

@text_parser("jago", lambda text: 0.8 if "BANK JAGO" in text.upper() else 0,
             "Bank Jago e-statement")
def jago(text):
    return parse_generic_text(text, bank="jago")
```

Tambahkan fixture yang dianonimkan ke `tests/fixtures/` dan tesnya ke `tests/test_mutasi.py`.

## Privasi

Semua proses berjalan **lokal**. Tidak ada data yang dikirim ke mana pun. Jangan pernah meng-upload mutasi asli ke issue GitHub; anonimkan dulu.

## Lisensi

MIT
