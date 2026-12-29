# Aplikasi inferensi kebijakan berbasis FOL
# PySwip menjadi penghubung Python dan SWI-Prolog
# Seluruh fakta dan rules berada di prolog_kb.pl
# Jalankan dengan perintah streamlit run app_inferensi_kebijakan.py

# -- IMPORT
# threading dipakai untuk lock engine Prolog
import base64
from dataclasses import dataclass
from pathlib import Path
import threading
import re
import streamlit as st
from pyswip import Prolog

# -- KONFIGURASI
# Judul halaman memuat nama isu yang dianalisis
JUDUL = "Analisis Inferensi Kebijakan Isu Kelancaran Arus Karnaval Sepeda Hias Karanganyar"
# Path KB dihitung dari lokasi file ini
# as_posix() mengubah backslash Windows menjadi slash agar terbaca Prolog
KB_PATH = (Path(__file__).resolve().parent / "prolog_kb.pl").as_posix()


# -- MODEL DATA
# Satu query wajib terdiri atas pertanyaan dan goal Prolog
# Objek dibuat frozen agar tidak berubah saat aplikasi berjalan
@dataclass(frozen=True)
class Query:
    pertanyaan: str
    goal: str


# Satu rule terdiri atas nama predikat dan penjelasan singkat
# Data ini hanya untuk tampilan
# Logika rule tetap berada di file .pl
@dataclass(frozen=True)
class Rule:
    nama: str
    arti: str


# -- DAFTAR RULES
# Urutan mengikuti Rule 1 sampai Rule 8 pada prolog_kb.pl
RULES = [
    Rule("kapasitas_normal/2", "Kapasitas jalan dari lebar, lajur, dan debit"),
    Rule("kapasitas_turun/2", "Atraksi menurunkan kapasitas jalan"),
    Rule("bottleneck_baru/2", "Kapasitas turun di bawah max-flow awal"),
    Rule("perlu_rekayasa/2", "Bottleneck baru yang dilalui semua rute"),
    Rule("bottleneck_awal/2", "Penentu kelancaran sebelum atraksi"),
    Rule("corong/2", "Penyempitan antar jalan yang tersambung"),
    Rule("tambah_tanpa_hiasan/2", "Tambahan kapasitas tanpa hiasan besar"),
    Rule("tambah_tanpa_penonton/2", "Tambahan kapasitas tanpa penonton di jalan"),
]

# -- DAFTAR QUERY WAJIB
# Query sama dengan daftar uji dari Anggota 1
# Query terakhir sengaja menghasilkan TIDAK VALID
QUERIES = [
    Query("Jalan mana penentu kelancaran sebelum atraksi?",
          "bottleneck_awal(Jalan, Kapasitas)"),
    Query("Kapasitas jalan mana yang turun karena atraksi?",
          "kapasitas_turun(Jalan, Kapasitas)"),
    Query("Jalan mana yang menjadi bottleneck baru?",
          "bottleneck_baru(Jalan, Kapasitas)"),
    Query("Jalan mana yang perlu rekayasa? (rantai 3 langkah)",
          "perlu_rekayasa(Jalan, Tindakan)"),
    Query("Di mana terjadi efek corong?",
          "corong(Dari, Ke)"),
    Query("Berapa tambahan kapasitas tanpa hiasan besar?",
          "tambah_tanpa_hiasan(Jalan, Tambah)"),
    Query("Berapa tambahan kapasitas tanpa penonton di badan jalan?",
          "tambah_tanpa_penonton(Jalan, Tambah)"),
    Query("Apakah Jl. Cipto menjadi bottleneck akibat atraksi?",
          "bottleneck_baru(jl_cipto, Kapasitas)"),
]


# -- KNOWLEDGE BASE
# Kelas ini hanya mengurus komunikasi dengan Prolog
# Tampilan tidak memanggil PySwip secara langsung
class KnowledgeBase:
    # Muat KB satu kali saat objek dibuat
    def __init__(self, path):
        self._lock = threading.Lock()
        self._prolog = Prolog()
        self._prolog.consult(path)

    # Jalankan goal dan kembalikan seluruh solusi
    # List kosong berarti goal tidak dapat dibuktikan
    # Lock mencegah dua sesi memakai engine bersamaan
    def tanya(self, goal):
        goal = goal.strip().rstrip(".")
        with self._lock:
            hasil = list(self._prolog.query(goal))
        # Buang solusi kembar dengan urutan tetap
        unik = []
        for baris in hasil:
            if baris not in unik:
                unik.append(baris)
        return unik


# -- CACHE
# cache_resource membuat KB tidak dimuat ulang pada setiap rerun
# Satu objek dipakai bersama oleh semua sesi browser
@st.cache_resource
def muat_kb():
    return KnowledgeBase(KB_PATH)


# -- AKSI
# Simpan hasil ke session_state agar tidak hilang saat rerun
# Query wajib dan kustom memakai fungsi yang sama
def jalankan(kb, goal):
    try:
        st.session_state.hasil = (goal, kb.tanya(goal), None)
    except Exception as galat:
        # Sintaks salah atau predikat tidak dikenal
        st.session_state.hasil = (goal, [], str(galat))


# -- TAMPILAN QUERY UJI
# Grid dua kolom berisi delapan kartu
# on_click membuat hasil sudah diperbarui sebelum halaman digambar
def tampil_tombol(kb):
    kolom = st.columns(2)
    for i, q in enumerate(QUERIES, 1):
        with kolom[(i - 1) % 2], st.container(key=f"kartu{i}"):
            st.markdown(f"**Q{i}.** {q.pertanyaan}")
            st.button("Jalankan", key=f"q{i}", on_click=jalankan, args=(kb, q.goal), width="stretch")


# -- TAMPILAN QUERY KUSTOM
# Goal dibaca dari session_state saat tombol ditekan
def kirim_kustom(kb):
    goal = st.session_state.goal.strip().rstrip(".")
    if not goal:
        return
    # Hanya satu predikat KB dengan argumen sederhana yang diizinkan
    cocok = re.fullmatch(r"(\w+)\(([\w\s,]*)\)", goal)
    data = kb.tanya("source_file(H, F), sub_atom(F, _, _, 0, 'prolog_kb.pl'), functor(H, N, _)")
    if cocok and cocok[1] in {str(d["N"]) for d in data}:
        jalankan(kb, goal)
    else:
        st.session_state.hasil = (goal, [], "Gunakan satu predikat dari prolog_kb.pl.")


# Form membuat tombol Enter ikut menjalankan query
def tampil_kustom(kb):
    with st.form("kustom"):
        st.text_input("Ketik goal Prolog", key="goal", placeholder="corong(jl_lawu, X)")
        st.form_submit_button("Jalankan", on_click=kirim_kustom, args=(kb,))


# -- TAMPILAN HASIL
# Kartu hasil berada di atas daftar query
def tampil_hasil():
    with st.container(key="hasil"):
        if "hasil" not in st.session_state:
            st.markdown("Pilih salah satu query di bawah.")
            return
        goal, solusi, galat = st.session_state.hasil
        st.code(f"?- {goal.strip().rstrip('.')}.", language="prolog")
        if galat:
            st.error(f"Query tidak dapat dijalankan. {galat}")
        elif not solusi:
            st.error("TIDAK VALID")
        else:
            st.success("VALID")
            # Goal tanpa variabel tidak memiliki tabel
            if solusi[0]:
                st.table([{k: str(v) for k, v in s.items()} for s in solusi])


# -- GAYA TAMPILAN
# Satu warna latar, kartu putih, dan bayangan geser
# Kartu query dibuat sama tinggi agar grid sejajar
CSS = """<style>
@import url('https://fonts.googleapis.com/css2?family=Dela+Gothic+One&family=Zen+Maru+Gothic:wght@500;700&display=swap');
.stApp{background-color:#10c29b;background-image:linear-gradient(#0db591 3px,transparent 3px),linear-gradient(90deg,#0db591 3px,transparent 3px);background-size:80px 80px}
header[data-testid="stHeader"]{background:transparent}
.block-container{max-width:900px;padding-top:2rem}
.stApp p,.stApp button,.stApp input,.stApp label{font-family:'Zen Maru Gothic',sans-serif;color:#1d2088}
.hero{text-align:center}
.hero h1{font:36px/1.35 'Dela Gothic One',sans-serif;color:#fff;text-shadow:4px 4px 0 #008c84;padding:8px 0}
.stiker{width:90px;margin:0 14px;animation:apung 4s ease-in-out infinite}
.badge{display:inline-block;background:#fffc96;border:3px solid #1d2088;border-radius:30px;padding:2px 18px;font-weight:700;color:#1d2088}
.st-key-hasil,.st-key-rules,.stTabs{background:#fff;border:3px solid #1d2088;border-radius:18px;padding:22px;box-shadow:8px 8px 0 #008c84}
[class*="st-key-kartu"]{background:#fffdd0;border:3px solid #1d2088;border-radius:14px;padding:14px;min-height:150px;justify-content:space-between}
.stButton button,.stFormSubmitButton button{background:#a6e1ff;border:3px solid #1d2088;border-radius:12px;box-shadow:0 4px 0 #1d2088}
.stButton button:hover,.stFormSubmitButton button:hover{background:#ec7aac;border-color:#1d2088}
.stButton button:active{transform:translateY(4px);box-shadow:none}
[data-testid="stForm"]{border:0;padding:0}
@keyframes apung{50%{transform:translateY(-12px)}}
.st-key-hasil,.st-key-rules,.stTabs{position:relative;padding:58px 22px 22px;border:1px solid #b9b9bd;border-radius:12px;box-shadow:0 20px 40px rgba(0,40,35,.4)}
.st-key-hasil::before,.st-key-rules::before,.stTabs::before{content:"";position:absolute;top:0;left:0;right:0;height:38px;border-radius:11px 11px 0 0;border-bottom:1px solid #c8c8cc;background:radial-gradient(circle at 20px 19px,#ff5f57 6px,transparent 7px),radial-gradient(circle at 40px 19px,#febc2e 6px,transparent 7px),radial-gradient(circle at 60px 19px,#28c840 6px,transparent 7px),#ececee}
[data-testid="stCode"] pre,[data-testid="stTextInput"] div:has(>input),[data-testid="stTextInput"] input{background:#f3f4f8!important}
[data-testid="stCode"] code,[data-testid="stCode"] code span,[data-testid="stTextInput"] input{color:#1d2088!important;-webkit-text-fill-color:#1d2088}
[data-testid="stTextInput"] input::placeholder{color:#777b9e;-webkit-text-fill-color:#777b9e}
[data-testid="stAlertContainer"]{background:#e3f6e8!important}
[data-testid="stAlertContainer"] p{color:#14532d!important;font-weight:700}
[data-testid="stTable"] :is(th,td){background:#fff;color:#1d2088;border-color:#d5d7e3}
.stApp{background-color:#e8ebf4;background-image:linear-gradient(160deg,#dbe6f6 0%,#e8e6f4 50%,#f4e9e6 100%);background-size:auto;background-attachment:fixed}
.hero h1{color:#1d2088;text-shadow:none}
.kampus{color:#1d2088!important;text-shadow:none!important}
.st-key-hasil,.st-key-rules,.stTabs,[class*="st-key-panel"]{background:rgba(255,255,255,.6);box-shadow:0 14px 34px rgba(40,50,100,.13)}
.st-key-hasil::before,.st-key-rules::before,.stTabs::before,[class*="st-key-panel"]::before{border-bottom-color:rgba(40,50,100,.1)}
[class*="st-key-kartu"],.langkah,[data-testid="stMetric"],.stButton button,.stFormSubmitButton button,.badge,.dock{border:1px solid rgba(40,50,100,.12)!important}
[data-testid="stTable"],[data-testid="stTable"] *{border-color:rgba(40,50,100,.12)!important}
</style>"""

# -- ASET GAMBAR
# Semua gambar berupa SVG buatan sendiri dengan garis biru tua yang seragam
def svg(isi):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 180" stroke="#1d2088" '
            f'stroke-width="5" stroke-linejoin="round" stroke-linecap="round">{isi}</svg>')


# Roda dipakai bersama oleh sepeda dan kapal hias
def roda(x, y):
    return (f'<circle cx="{x}" cy="{y}" r="28" fill="#fff"/>'
            f'<path d="M{x-26} {y}h52M{x} {y-26}v52M{x-18} {y-18}l36 36M{x+18} {y-18}l-36 36" stroke-width="2"/>'
            f'<circle cx="{x}" cy="{y}" r="6" fill="#ffa30a"/>')


ASET = {
    "sepeda": svg(roda(48, 138) + roda(154, 138) +
        '<path d="M48 138L78 92H138L100 138ZM100 138L70 76M138 92L154 138M138 92L132 66h18" fill="none"/>'
        '<path d="M56 74h28" stroke-width="10"/><path d="M34 138V22" fill="none"/>'
        '<path d="M34 22h48v17H34z" fill="#fa5005"/><path d="M34 39h48v17H34z" fill="#fff"/>'
        '<path d="M150 66q8-22 2-36" fill="none" stroke-width="2"/><ellipse cx="156" cy="24" rx="17" ry="21" fill="#ec7aac"/>'),
    "kupu": svg('<path d="M100 82C70 10 8 16 16 62c4 30 46 34 84 26ZM100 82c30-72 92-66 84-20-4 30-46 34-84 26Z" fill="#ec7aac"/>'
        '<path d="M100 96C60 90 24 112 42 142s52 4 58-46ZM100 96c40-6 76 16 58 46s-52 4-58-46Z" fill="#a6e1ff"/>'
        '<g fill="#fffc96"><circle cx="48" cy="52" r="14"/><circle cx="152" cy="52" r="14"/>'
        '<circle cx="60" cy="124" r="9"/><circle cx="140" cy="124" r="9"/></g>'
        '<rect x="92" y="62" width="16" height="80" rx="8" fill="#1d2088"/>'
        '<path d="M96 62Q86 34 72 30M104 62q10-28 24-32" fill="none"/>'),
    "kapal": svg('<path d="M100 112V14" fill="none"/><path d="M106 20q58 34 62 76h-62Z" fill="#fff"/>'
        '<path d="M94 38Q52 62 42 96h52Z" fill="#fffc96"/><path d="M100 14h28l-9 9 9 9h-28Z" fill="#fa5005"/>'
        '<path d="M22 104h156l-24 40H48Z" fill="#ffa30a"/><path d="M34 122h132" stroke="#fff" fill="none"/>'
        + roda(62, 148) + roda(138, 148)),
    "bendera": svg('<path d="M6 34q94 56 188 0" fill="none"/>'
        '<g fill="#fa5005"><path d="M20 42l30 14-24 30Z"/><path d="M86 63h30l-15 36Z"/><path d="M150 56l30-14-6 44Z"/></g>'
        '<g fill="#fff"><path d="M54 57l28 6-20 32Z"/><path d="M119 63l28-6-8 38Z"/></g>'),
}


# Urutan stiker dari kiri ke kanan
STIKER = ["sepeda", "kupu", "kapal", "bendera"]


# -- TAMPILAN PEMBUKA
# Stiker berada di dalam hero sehingga tidak menutupi kartu
def tampil_pembuka():
    stiker = "".join(
        f'<img class="stiker" style="animation-delay:-{i}s" '
        f'src="data:image/svg+xml;base64,{base64.b64encode(ASET[nama].encode()).decode()}">'
        for i, nama in enumerate(STIKER)
    )
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(
        f'<div class="hero">{stiker}<h1>{JUDUL}</h1>'
        '<span class="badge">KB prolog_kb.pl berhasil dimuat</span></div>',
        unsafe_allow_html=True,
    )

# -- BLOK JATUH
# Setiap bentuk ditulis sebagai koordinat kolom dan baris
BENTUK = [
    ("#fffc96", [(0, 0), (1, 0), (2, 0), (1, 1)]),
    ("#ec7aac", [(0, 0), (0, 1), (0, 2), (1, 2)]),
    ("#a6e1ff", [(0, 0), (1, 0), (1, 1), (2, 1)]),
    ("#ffa30a", [(0, 0), (1, 0), (0, 1), (1, 1)]),
    ("#ffffff", [(0, 0), (0, 1), (0, 2), (0, 3)]),
]


# Blok hanya mengisi ruang kosong di luar konten selebar 900px
def tampil_blok():
    blok = ""
    for lajur in range(4):
        sisi = "left" if lajur < 2 else "right"
        jarak = 0.27 if lajur % 2 == 0 else 0.73
        for n in range(3):
            warna, sel = BENTUK[(lajur * 2 + n) % len(BENTUK)]
            kotak = "".join(
                f'<i style="left:{x * 24}px;top:{y * 24}px;background:{warna}"></i>'
                for x, y in sel
            )
            jeda = n * 10 + (lajur % 2) * 5
            blok += (f'<div class="blok" style="{sisi}:calc((100vw - 900px) / 2 * {jarak} - 36px);'
                     f'animation-delay:-{jeda}s">{kotak}</div>')
    gaya = ("<style>.blok{position:fixed;top:-110px;width:72px;height:96px;pointer-events:none;"
            "animation:jatuh 30s linear infinite}"
            ".blok i{position:absolute;width:24px;height:24px;box-sizing:border-box;"
            "border:3px solid #1d2088;border-radius:5px;box-shadow:5px 5px 0 #008c84}"
            "@keyframes jatuh{to{transform:translateY(calc(100vh + 130px))}}"
            "@media (max-width:1250px){.blok{display:none}}</style>")
    st.markdown(gaya + blok, unsafe_allow_html=True)

# -- PANEL ALUR
# Nilai setiap langkah diambil langsung dari KB
def tampil_alur(kb):
    with st.container(key="panel_alur"):
        st.markdown("**Alur Rantai 3 Langkah**")
        for i, nama in enumerate(["kapasitas_turun", "bottleneck_baru", "perlu_rekayasa"], 1):
            for s in kb.tanya(f"{nama}(Jalan, Nilai)"):
                st.markdown(f'<div class="langkah">{i}. {nama}<br><b>{s["Jalan"]}, {s["Nilai"]}</b></div>',
                            unsafe_allow_html=True)


# -- PANEL KAPASITAS
# Jalan tanpa atraksi memakai nilai normal sebagai nilai sesudah
def tampil_kapasitas(kb):
    turun = {str(s["J"]): s["K"] for s in kb.tanya("kapasitas_turun(J, K)")}
    with st.container(key="panel_kapasitas"):
        st.markdown("**Kapasitas Sebelum dan Sesudah Atraksi**")
        st.table([{"Jalan": str(s["J"]), "Sebelum": s["K"], "Sesudah": turun.get(str(s["J"]), s["K"])}
                  for s in kb.tanya("kapasitas_normal(J, K)")])


# -- PANEL RINGKASAN
# Jumlah dihitung dari klausa yang dimuat dari prolog_kb.pl
def tampil_ringkasan(kb):
    data = kb.tanya("source_file(H, F), sub_atom(F, _, _, 0, 'prolog_kb.pl'), functor(H, N, A), "
                    "predicate_property(H, number_of_clauses(C)), predicate_property(H, number_of_rules(R))")
    unik = {(str(d["N"]), d["A"]): (d["C"], d["R"]) for d in data}
    with st.container(key="panel_ringkasan"):
        st.markdown("**Ringkasan KB**")
        a, b, c = st.columns(3)
        a.metric("Fakta", sum(k - r for k, r in unik.values()))
        b.metric("Rules", sum(r for _, r in unik.values()))
        c.metric("Predikat ≥2", sum(1 for _, arity in unik if arity >= 2))


# -- PANEL RIWAYAT
# Query baru dicatat jika berbeda dari catatan terakhir
def tampil_riwayat():
    riwayat = st.session_state.setdefault("riwayat", [])
    if "hasil" in st.session_state:
        goal, solusi, _ = st.session_state.hasil
        catatan = {"Goal": goal, "Status": "VALID" if solusi else "TIDAK VALID"}
        if not riwayat or riwayat[-1] != catatan:
            riwayat.append(catatan)
    with st.container(key="panel_riwayat"):
        st.markdown("**Riwayat Query**")
        if riwayat:
            st.table(riwayat[::-1][:8])
        else:
            st.markdown("Belum ada query.")


# -- GAYA LAYOUT LEBAR
# Kolom tengah dibuat sticky agar hasil tetap terlihat
CSS_LEBAR = """<style>
.block-container{max-width:1600px}
[data-testid="stColumn"]:has(>div .st-key-tengah){position:sticky;top:50px;align-self:flex-start}
[class*="st-key-panel"]{position:relative;background:#fff;padding:52px 18px 18px;border-radius:12px;box-shadow:0 14px 30px rgba(0,40,35,.35)}
[class*="st-key-panel"]::before{content:"";position:absolute;top:0;left:0;right:0;height:36px;border-radius:12px 12px 0 0;background:radial-gradient(circle at 20px 18px,#ff5f57 6px,transparent 7px),radial-gradient(circle at 40px 18px,#febc2e 6px,transparent 7px),radial-gradient(circle at 60px 18px,#28c840 6px,transparent 7px),#ececee}
.langkah{background:#fffdd0;border:3px solid #1d2088;border-radius:10px;padding:8px 12px;margin-bottom:12px;color:#1d2088}
[data-testid="stMetric"] *{color:#1d2088!important}
.st-key-hasil,.st-key-rules,.stTabs,[class*="st-key-panel"]{background:rgba(255,255,255,.42);backdrop-filter:blur(22px) saturate(160%);-webkit-backdrop-filter:blur(22px) saturate(160%);border:1px solid rgba(255,255,255,.7);border-radius:26px;box-shadow:0 18px 40px rgba(30,30,90,.22),inset 0 1px 0 #fff}
.st-key-hasil::before,.st-key-rules::before,.stTabs::before,[class*="st-key-panel"]::before{background-color:transparent;border-bottom:1px solid rgba(255,255,255,.6);border-radius:26px 26px 0 0}
[class*="st-key-kartu"],.langkah,[data-testid="stMetric"]{background:rgba(255,255,255,.45);border:1px solid rgba(255,255,255,.85);border-radius:20px;box-shadow:0 8px 18px rgba(30,30,90,.14)}
.stButton button,.stFormSubmitButton button,.badge{background:rgba(255,255,255,.6);border:1px solid #fff;border-radius:30px;box-shadow:0 4px 12px rgba(30,30,90,.18)}
.stButton button:hover,.stFormSubmitButton button:hover{background:#fff;border-color:#fff}
[data-testid="stMetric"]{padding:10px 6px;text-align:center}
[data-testid="stMetric"] *{justify-content:center}
[data-testid="stCode"] pre,[data-testid="stTextInput"] div:has(>input),[data-testid="stTextInput"] input{background:rgba(255,255,255,.55)!important}
[data-testid="stTable"] :is(th,td){background:rgba(255,255,255,.45)}
[data-testid="stTable"],[data-testid="stTable"] *{border-color:rgba(255,255,255,.8)!important}
</style>"""


# -- CREDIT
# Ganti placeholder dengan nama, NIM, mata kuliah, dan kampus asli
ANGGOTA = [("Farras Syafiqul Ghazi", "251524097", "F"), ("M. Ramadhan Kurniawan", "251524111", "R"),
           ("Muhammad Akmal Rizqillah", "251524113", "A"), ("Muhammad Iqbal", "251524114", "I")]
MATKUL = "Matematika Diskrit Lanjut"
KAMPUS = "Politeknik Negeri Bandung"


def tampil_credit():
    warna = ["#ff5f57", "#febc2e", "#28c840", "#3b82f6"]
    daftar = "".join(
        f'<div class="orang"><div class="ikon" style="background:{w}">{ikon}</div>'
        f'<b>{nama}</b><br><small>{nim}</small></div>'
        for (nama, nim, ikon), w in zip(ANGGOTA, warna)
    )
    gaya = (
        "<style>.kredit{text-align:center;margin-top:56px;color:#1d2088}"
        ".dock{display:inline-flex;flex-wrap:wrap;justify-content:center;gap:28px;padding:14px 30px;"
        "background:rgba(255,255,255,.35);border:1px solid rgba(255,255,255,.7);border-radius:28px;"
        "box-shadow:0 14px 30px rgba(0,60,50,.25)}"
        ".orang{line-height:1.3;transition:transform .2s}.orang:hover{transform:translateY(-10px) scale(1.1)}"
        ".ikon{width:58px;height:58px;margin:0 auto 6px;border-radius:15px;color:#fff;"
        "font:700 26px/58px sans-serif;box-shadow:inset 0 2px 0 rgba(255,255,255,.5),0 5px 10px rgba(0,0,0,.2)}"
        ".kampus{margin-top:18px;color:#fff;text-shadow:2px 2px 0 #008c84}</style>"
    )
    st.markdown(
        f'{gaya}<div class="kredit"><div class="dock">{daftar}</div>'
        f'<div class="kampus">{MATKUL}<br><b>{KAMPUS}</b></div></div>',
        unsafe_allow_html=True,
    )

# -- PROGRAM UTAMA
# Kiri untuk query, tengah untuk hasil, kanan untuk analisis
def main():
    st.set_page_config(page_title="Inferensi Kebijakan", layout="wide")
    kb = muat_kb()
    tampil_pembuka()
    st.markdown(CSS_LEBAR, unsafe_allow_html=True)
    kiri, tengah, kanan = st.columns([1.3, 1.1, 0.9], gap="medium")
    with kiri:
        uji, kustom = st.tabs(["Query Uji", "Query Kustom"])
        with uji:
            tampil_tombol(kb)
        with kustom:
            tampil_kustom(kb)
    with tengah, st.container(key="tengah"):
        tampil_hasil()
        tampil_riwayat()
    with kanan:
        tampil_alur(kb)
        tampil_kapasitas(kb)
        tampil_ringkasan(kb)
    with st.container(key="rules"):
        st.markdown("**Daftar 8 Rules**")
        st.table([{"No": i, "Rule": r.nama, "Arti": r.arti} for i, r in enumerate(RULES, 1)])
    tampil_credit()

if __name__ == "__main__":
    main()