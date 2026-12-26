"""Notifikasi info PMB & beasiswa PTN + Poltekkes di Jawa Tengah ke Discord.
Pakai:  python notif_kuliah.py          (cek sekali, kirim yang baru)
        python notif_kuliah.py --cek    (tes semua sumber, tanpa kirim)
"""
import json, os, re, sys, time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, urljoin
import requests
from bs4 import BeautifulSoup

WEBHOOK = os.getenv("DISCORD_WEBHOOK_URL", "")
STATE = Path(__file__).with_name("seen.json")
UA = {"User-Agent": "Mozilla/5.0 (notif-kuliah; pemakaian pribadi)"}

# Situs resmi (hapus/tambah sesukamu; jalankan --cek untuk memastikan hidup)
SITUS = {
    "SNPMB": "https://snpmb.id",
    "KIP Kuliah": "https://kip-kuliah.kemdiktisaintek.go.id",
    "Undip": "https://pmb.undip.ac.id",
    "UNS": "https://spmb.uns.ac.id",
    "Unnes": "https://unnes.ac.id/admission",
    "Unsoed": "https://spmb.unsoed.ac.id",
    "Untidar": "https://untidar.ac.id",
    "ISI Surakarta": "https://isi-ska.ac.id",
    "UIN Walisongo": "https://pmb.walisongo.ac.id",
    "UIN Salatiga": "https://pmb.uinsalatiga.ac.id",
    "UIN Surakarta": "https://pmb.uinsaid.ac.id",
    "UIN Purwokerto": "https://pmb.uinsaizu.ac.id",
    "UIN Pekalongan": "https://uingusdur.ac.id",
    "UIN Kudus": "https://uinsuku.ac.id",
    "Poltekkes Semarang": "https://sipenmaru.poltekkes-smg.ac.id",
    "Poltekkes Surakarta": "https://sipenmaru.poltekkes-solo.ac.id",
}

# Berita (Google News RSS): cadangan kalau situs kampus sulit dibaca
BERITA = [f'"{k}" (pendaftaran OR "mahasiswa baru" OR beasiswa)' for k in [
    "Undip", "UNS Solo", "Unnes", "Unsoed", "Untidar", "ISI Surakarta",
    "UIN Walisongo", "UIN Salatiga", "UIN Raden Mas Said", "UIN Saizu",
    "UIN Gus Dur Pekalongan", "UIN Sunan Kudus",
    "Poltekkes Semarang", "Poltekkes Surakarta"]] + [
    "SNPMB 2027", "KIP Kuliah 2027", "beasiswa mahasiswa baru Jawa Tengah"]

KATA = re.compile(r"pendaftaran|mahasiswa baru|pmb|snbp|snbt|utbk|seleksi|mandiri|"
                  r"sipenmaru|spmb|simama|beasiswa|kip|jadwal|daya tampung|ukt", re.I)

# Jadwal SNPMB 2027 (cek ulang di https://snpmb.id/jadwal-penting)
JADWAL = {
    "2026-12-29": "Pengumuman kuota sekolah SNBP",
    "2027-01-04": "Registrasi akun SNPMB sekolah & pengisian PDSS dibuka",
    "2027-01-13": "Registrasi akun SNPMB siswa dibuka",
    "2027-02-02": "Pendaftaran SNBP dibuka",
    "2027-02-16": "Pendaftaran SNBP DITUTUP",
    "2027-03-29": "Pendaftaran UTBK-SNBT dibuka",
    "2027-03-30": "Pengumuman SNBP",
    "2027-04-05": "Pendaftaran UTBK-SNBT DITUTUP",
    "2027-04-20": "UTBK dimulai",
    "2027-06-01": "Pengumuman SNBT",
}

def ambil(url):
    r = requests.get(url, headers=UA, timeout=25)
    r.raise_for_status()
    return r

def dari_situs(nama, url):
    soup = BeautifulSoup(ambil(url).text, "html.parser")
    for a in soup.find_all("a", href=True):
        judul = " ".join(a.get_text(" ").split())
        link = urljoin(url, a["href"])
        if len(judul) >= 12 and link.startswith("http") and KATA.search(judul):
            yield f"{link}|{judul}", f"**[{nama}]** {judul[:200]}\n<{link}>"

def dari_berita(q):
    url = ("https://news.google.com/rss/search?q=" + quote(q + " when:7d")
           + "&hl=id&gl=ID&ceid=ID:id")
    for item in list(ET.fromstring(ambil(url).content).iter("item"))[:8]:
        judul, link = item.findtext("title", ""), item.findtext("link", "")
        if KATA.search(judul):
            yield judul, f"**[Berita]** {judul[:200]}\n<{link}>"

def pengingat(hari_ini):
    for tgl, acara in JADWAL.items():
        d = date.fromisoformat(tgl)
        sisa = (d - hari_ini).days
        for h in (0, 1, 3, 7):          # ambang terdekat saja
            if 0 <= sisa <= h:
                label = "HARI INI" if sisa == 0 else f"{sisa} hari lagi"
                yield f"ingat|{tgl}|{h}", f"⏰ **{label}** ({d:%d-%m-%Y}): {acara}"
                break

def kirim(teks):
    if not WEBHOOK:
        print(teks)
        return
    for _ in range(3):
        r = requests.post(WEBHOOK, json={"content": teks[:1900]}, timeout=20)
        if r.status_code != 429:
            r.raise_for_status()
            time.sleep(1)
            return
        time.sleep(float(r.json().get("retry_after", 5)) + 1)
    raise RuntimeError("Discord terus membatasi pengiriman")

DATA = Path(__file__).with_name("data.json")

def simpan_data(semua, hari_ini):
    """Data untuk aplikasi (maks. 500 item terbaru)."""
    lama = json.loads(DATA.read_text())["item"] if DATA.exists() else []
    item = {i["id"]: i for i in lama}
    for k, pesan in semua.items():
        kepala, link = pesan.split("\n", 1)
        sumber, judul = kepala.split("** ", 1)
        item.setdefault(k, {"id": k, "sumber": sumber.strip("*[]"), "judul": judul,
                            "link": link.strip("<>"), "tgl": hari_ini.isoformat()})
    urut = sorted(item.values(), key=lambda i: i["tgl"], reverse=True)[:500]
    DATA.write_text(json.dumps({"item": urut, "jadwal": JADWAL,
        "diperbarui": datetime.now(timezone(timedelta(hours=7))).isoformat()},
        ensure_ascii=False))

def main():
    cek = "--cek" in sys.argv
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    seen, aktif = set(state.get("seen", [])), set(state.get("aktif", []))
    hari_ini = datetime.now(timezone(timedelta(hours=7))).date()

    sumber = [(n, lambda n=n, u=u: dari_situs(n, u)) for n, u in SITUS.items()]
    sumber += [(q, lambda q=q: dari_berita(q)) for q in BERITA]
    baru, semua, gagal = {}, {}, []
    for nama, fungsi in sumber:
        try:
            hasil = dict(fungsi())
        except Exception as e:
            gagal.append(f"{nama}: {type(e).__name__}")
            continue
        semua.update(hasil)
        if cek:
            print(f"OK   {nama}: {len(hasil)} item")
        elif nama in aktif:
            baru.update({k: v for k, v in hasil.items() if k not in seen})
        else:                            # pertama kali: catat saja, jangan spam
            seen.update(hasil)
            aktif.add(nama)
    if cek:
        print("\n".join("GAGAL " + g for g in gagal))
        return

    simpan_data(semua, hari_ini)
    ingat = {k: v for k, v in pengingat(hari_ini) if k not in seen}
    if not state:
        kirim(f"✅ Notifier aktif: {len(aktif)} sumber terbaca, {len(gagal)} gagal.")
    try:
        for k, pesan in list(ingat.items()) + list(baru.items())[:25]:
            kirim(pesan)
            seen.add(k)                  # sisanya dikirim di putaran berikut
    finally:
        STATE.write_text(json.dumps({"seen": sorted(seen), "aktif": sorted(aktif)},
                                    ensure_ascii=False, indent=0))
    if gagal:
        print("Gagal dibaca:", *gagal, sep="\n- ")

if __name__ == "__main__":
    main()
