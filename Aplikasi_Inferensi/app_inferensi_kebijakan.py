# Aplikasi inferensi kebijakan berbasis FOL
# Fakta dan rules hanya ada di prolog_kb.pl
# Jalankan dengan streamlit run app_inferensi_kebijakan.py
#
# Arsitektur: Python hanya menjadi antarmuka dan perantara. Penalaran dilakukan
# SWI-Prolog melalui PySwip, sehingga perubahan aturan cukup dilakukan di file .pl.
# Streamlit menjalankan ulang seluruh skrip setiap ada interaksi. Karena itu engine
# disimpan di cache, sedangkan hasil query disimpan di st.session_state.

import base64
import math
import random
import re
import threading
from dataclasses import dataclass
from pathlib import Path

import streamlit as st
from pyswip import Prolog

# -- KONFIGURASI
JUDUL = "Analisis Inferensi Kebijakan Isu Kelancaran Arus Karnaval Sepeda Hias Karanganyar"
# Path absolut agar tidak bergantung pada folder kerja
# Prolog memerlukan pemisah path berupa slash
KB_PATH = (Path(__file__).resolve().parent / "prolog_kb.pl").as_posix()
# Goal introspeksi: source_file/2 membatasi predikat pada yang berasal dari file KB,
# bukan predikat bawaan SWI-Prolog atau milik PySwip. sub_atom/5 mencocokkan akhiran
# path, lalu functor/3 mengambil nama (N) dan aritas (A) dari head predikat (H).
# Hasilnya dipakai untuk daftar izin query kustom dan untuk ringkasan KB.
KLAUSA_KB = "source_file(H, F), sub_atom(F, _, _, 0, 'prolog_kb.pl'), functor(H, N, A)"


# -- MODEL DATA
# frozen membuat data tidak dapat diubah
@dataclass(frozen=True)
class Query:
    pertanyaan: str
    goal: str


@dataclass(frozen=True)
class Rule:
    nama: str
    arti: str


# -- DATA
# Hanya untuk tampilan, logika rule ada di file .pl
# Daftar ini tidak disinkronkan otomatis. Jika nama, aritas, atau makna rule di KB
# berubah, teks di sini harus diperbarui secara manual.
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

# Delapan query wajib
# Q8 sengaja bernilai TIDAK VALID
# Argumen berawalan huruf kapital adalah variabel yang akan diikat Prolog melalui
# unifikasi. Argumen berawalan huruf kecil, seperti jl_cipto pada Q8, adalah atom
# konstan sehingga query tersebut hanya memeriksa satu jalan tertentu.
QUERIES = [
    Query("Jalan mana penentu kelancaran sebelum atraksi?", "bottleneck_awal(Jalan, Kapasitas)"),
    Query("Kapasitas jalan mana yang turun karena atraksi?", "kapasitas_turun(Jalan, Kapasitas)"),
    Query("Jalan mana yang menjadi bottleneck baru?", "bottleneck_baru(Jalan, Kapasitas)"),
    Query("Jalan mana yang perlu rekayasa? (rantai 3 langkah)", "perlu_rekayasa(Jalan, Tindakan)"),
    Query("Di mana terjadi efek corong?", "corong(Dari, Ke)"),
    Query("Berapa tambahan kapasitas tanpa hiasan besar?", "tambah_tanpa_hiasan(Jalan, Tambah)"),
    Query("Berapa tambahan kapasitas tanpa penonton di badan jalan?", "tambah_tanpa_penonton(Jalan, Tambah)"),
    Query("Apakah Jl. Cipto menjadi bottleneck akibat atraksi?", "bottleneck_baru(jl_cipto, Kapasitas)"),
]

ANGGOTA = [
    ("Farras Syafiqul Ghazi", "251524097", "F"),
    ("M. Ramadhan Kurniawan", "251524111", "R"),
    ("Muhammad Akmal Rizqillah", "251524113", "A"),
    ("Muhammad Iqbal", "251524114", "I"),
]
MATKUL = "Matematika Diskrit Lanjut"
KAMPUS = "Politeknik Negeri Bandung"


# Goal dapat diketik dengan spasi tepi atau titik penutup seperti di terminal Prolog.
# Keduanya dibuang di satu tempat agar eksekusi, validasi, dan tampilan konsisten.
def rapikan_goal(goal):
    return goal.strip().rstrip(".")


# -- KNOWLEDGE BASE
# Satu-satunya bagian yang memanggil PySwip
class KnowledgeBase:
    def __init__(self, path):
        self._lock = threading.Lock()
        self._prolog = Prolog()
        # consult/1 membaca file, mengompilasi klausanya ke database internal Prolog,
        # dan menjalankan directive jika ada. Setelah itu fakta dan rule dapat
        # ditanyakan tanpa membaca file lagi pada setiap query.
        self._prolog.consult(path)

    # List kosong berarti goal tidak dapat dibuktikan
    # Lock mencegah dua sesi memakai engine bersamaan
    def tanya(self, goal):
        goal = rapikan_goal(goal)
        with self._lock:
            # Prolog mencari solusi secara depth-first. Setelah satu solusi ditemukan,
            # ia melakukan backtracking untuk mencoba klausa alternatif. list()
            # menghabiskan seluruh solusi selagi lock dipegang, sehingga generator
            # PySwip tidak tertinggal dalam keadaan terbuka. Goal dengan solusi tak
            # hingga akan membuat panggilan ini tidak selesai.
            hasil = list(self._prolog.query(goal))
        # Setiap solusi berupa dictionary {nama variabel: nilai binding}.
        # Jalur pembuktian yang berbeda dapat menghasilkan binding yang sama.
        # Buang solusi kembar tanpa mengubah urutan
        unik = []
        for baris in hasil:
            # Dictionary tidak dapat di-hash, jadi set tidak bisa langsung dipakai.
            # Pencarian linear cukup untuk KB berukuran kecil.
            if baris not in unik:
                unik.append(baris)
        return unik


# KB dimuat sekali dan dipakai semua sesi
# cache_resource mengembalikan objek yang sama, bukan salinan. Akibatnya perubahan
# pada prolog_kb.pl baru terbaca setelah cache dibersihkan atau server dimulai ulang.
@st.cache_resource
def muat_kb():
    return KnowledgeBase(KB_PATH)


# -- AKSI
# Hasil disimpan di session_state agar bertahan saat rerun
# Bentuknya selalu (goal, daftar_solusi, pesan_galat) dan terpisah untuk tiap sesi.
def jalankan(kb, goal):
    try:
        st.session_state.hasil = (goal, kb.tanya(goal), None)
    except Exception as galat:
        # Sintaks salah atau predikat tidak dikenal
        # Galat disimpan sebagai data agar halaman tetap dapat digambar.
        st.session_state.hasil = (goal, [], str(galat))


# Callback form: nilai input dibaca dari session_state dengan key "goal"
def kirim_kustom(kb):
    goal = rapikan_goal(st.session_state.goal)
    # Input kosong diabaikan sehingga hasil sebelumnya tidak tertimpa
    if not goal:
        return
    # Hanya satu predikat KB dengan argumen sederhana
    # Filter ini mencegah pemanggilan perintah sistem seperti shell
    # fullmatch mewajibkan seluruh teks berbentuk nama(argumen). Kurung bersarang,
    # tanda kutip, operator, dan titik desimal ditolak. Akibatnya goal majemuk
    # seperti p(X), q(X) dan argumen berupa list juga tidak didukung.
    cocok = re.fullmatch(r"(\w+)\(([\w\s,]*)\)", goal)
    # Pola saja belum cukup karena shell(ls) juga cocok. Nama predikat harus ada
    # di KB. Aritas tidak diperiksa di sini; aritas yang salah menghasilkan galat
    # dari Prolog yang ditangkap oleh jalankan().
    if cocok and cocok[1] in {str(d["N"]) for d in kb.tanya(KLAUSA_KB)}:
        jalankan(kb, goal)
    else:
        st.session_state.hasil = (goal, [], "Gunakan satu predikat dari prolog_kb.pl.")


# -- QUERY UJI DAN KUSTOM
# on_click dijalankan sebelum halaman digambar ulang
# Dengan urutan ini, panel hasil pada rerun yang sama sudah membaca data terbaru.
def tampil_tombol(kb):
    kolom = st.columns(2)
    for i, q in enumerate(QUERIES, 1):
        with kolom[(i - 1) % 2], st.container(key=f"kartu{i}"):
            st.markdown(f"**Q{i}.** {q.pertanyaan}")
            st.button("Jalankan", key=f"q{i}", on_click=jalankan, args=(kb, q.goal), width="stretch")


# Form membuat tombol Enter ikut mengirim query
# Mengetik di dalam form juga tidak memicu rerun sebelum form dikirim.
def tampil_kustom(kb):
    with st.form("kustom"):
        st.text_input("Ketik goal Prolog", key="goal", placeholder="corong(jl_lawu, X)")
        st.form_submit_button("Jalankan", on_click=kirim_kustom, args=(kb,))


# -- HASIL
def tampil_hasil():
    with st.container(key="hasil"):
        if "hasil" not in st.session_state:
            st.markdown("Pilih salah satu query.")
            return
        goal, solusi, galat = st.session_state.hasil
        st.code(f"?- {goal.strip().rstrip('.')}.", language="prolog")
        if galat:
            st.error(f"Query tidak dapat dijalankan. {galat}")
            return
        if solusi:
            st.success("VALID")
            # Goal tanpa variabel menghasilkan dictionary kosong
            if solusi[0]:
                st.table([{k: str(v) for k, v in s.items()} for s in solusi])
        else:
            st.error("TIDAK VALID")
        nama = goal.split("(")[0].strip()
        if nama in ALASAN:
            st.markdown(f"**Alasan** {ALASAN[nama][0 if solusi else 1]}")


# Query dicatat jika berbeda dari catatan terakhir
# Perbandingan ini mencegah rerun biasa menggandakan entri. Konsekuensinya, goal
# yang sama dan dijalankan berturut-turut hanya tercatat satu kali.
def tampil_riwayat():
    riwayat = st.session_state.setdefault("riwayat", [])
    if "hasil" in st.session_state:
        goal, solusi, _ = st.session_state.hasil
        # Query yang galat juga tercatat TIDAK VALID karena tidak punya solusi
        catatan = {"Goal": goal, "Status": "VALID" if solusi else "TIDAK VALID"}
        if not riwayat or riwayat[-1] != catatan:
            riwayat.append(catatan)
    with st.container(key="panel_riwayat"):
        st.markdown("**Riwayat Query**")
        if riwayat:
            # Delapan terbaru berada di atas
            st.table(riwayat[::-1][:8])
        else:
            st.markdown("Belum ada query.")


# -- PANEL ANALISIS
# Seluruh angka diambil langsung dari KB
# Panel ini melakukan query ulang pada setiap rerun. Galatnya tidak ditangkap,
# sehingga predikat yang hilang dari KB akan menghentikan halaman.
def tampil_alur(kb):
    with st.container(key="panel_alur"):
        st.markdown("**Alur Rantai 3 Langkah**")
        # Python hanya mengurutkan tampilan ketiga predikat. Ketergantungan antar
        # langkah ditentukan oleh rule di KB, bukan diperiksa di sini. Satu langkah
        # dengan beberapa solusi menghasilkan beberapa kotak bernomor sama.
        for i, nama in enumerate(["kapasitas_turun", "bottleneck_baru", "perlu_rekayasa"], 1):
            for s in kb.tanya(f"{nama}(Jalan, Nilai)"):
                # HTML tidak di-escape; asumsinya isi prolog_kb.pl tepercaya
                st.markdown(f'<div class="langkah">{i}. {nama}<br><b>{s["Jalan"]}, {s["Nilai"]}</b></div>',
                            unsafe_allow_html=True)


def tampil_kapasitas(kb):
    # Lookup jalan -> kapasitas setelah atraksi. Jika KB memberi beberapa nilai
    # untuk jalan yang sama, nilai terakhir yang dipakai.
    turun = {str(s["J"]): s["K"] for s in kb.tanya("kapasitas_turun(J, K)")}
    with st.container(key="panel_kapasitas"):
        st.markdown("**Kapasitas Sebelum dan Sesudah Atraksi**")
        # Jalan tanpa atraksi memiliki nilai yang tetap
        st.table([{"Jalan": str(s["J"]), "Sebelum": s["K"], "Sesudah": turun.get(str(s["J"]), s["K"])}
                  for s in kb.tanya("kapasitas_normal(J, K)")])


def tampil_ringkasan(kb):
    # number_of_clauses menghitung semua klausa, sedangkan number_of_rules hanya
    # klausa yang memiliki body
    data = kb.tanya(KLAUSA_KB + ", predicate_property(H, number_of_clauses(C)), "
                    "predicate_property(H, number_of_rules(R))")
    # Kunci berupa nama dan aritas agar tidak terhitung ganda
    unik = {(str(d["N"]), d["A"]): (d["C"], d["R"]) for d in data}
    with st.container(key="panel_ringkasan"):
        st.markdown("**Ringkasan KB**")
        kolom_fakta, kolom_rules, kolom_aritas = st.columns(3)
        # Fakta adalah klausa yang bukan rule
        kolom_fakta.metric("Fakta", sum(k - r for k, r in unik.values()))
        kolom_rules.metric("Rules", sum(r for _, r in unik.values()))
        kolom_aritas.metric("Predikat ≥2", sum(1 for _, aritas in unik if aritas >= 2))


CSS = """<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;700&display=swap');
.stApp{background:linear-gradient(160deg,#dbe6f6,#e8e6f4 50%,#f4e9e6) fixed}
header[data-testid="stHeader"]{background:transparent}
.block-container{max-width:1600px;padding-top:2rem;position:relative;z-index:1}
.stApp p,.stApp button,.stApp input,.stApp label,.stApp b,.stApp small,.stApp div,.stApp td,.stApp th{font-family:-apple-system,BlinkMacSystemFont,'Inter',sans-serif}
.stApp p,.stApp button,.stApp input,.stApp label{color:#1d2088}
.hero{text-align:center}
.hero h1{font:700 32px/1.3 -apple-system,BlinkMacSystemFont,'Inter',sans-serif!important;color:#1d2088;letter-spacing:-.02em;padding:8px 0}
.stiker{width:170px;animation:apung 4s ease-in-out infinite}
.badge{display:inline-block;padding:2px 18px;font-weight:700;color:#1d2088}
.st-key-hasil,.st-key-rules,.stTabs,[class*="st-key-panel"]{position:relative;padding:54px 20px 20px;background:rgba(255,255,255,.42);backdrop-filter:blur(22px) saturate(160%);border:1px solid rgba(255,255,255,.7);border-radius:26px;box-shadow:0 18px 40px rgba(30,30,90,.18),inset 0 1px 0 #fff}
.st-key-hasil::before,.st-key-rules::before,.stTabs::before,[class*="st-key-panel"]::before{content:"";position:absolute;top:0;left:0;right:0;height:36px;border-bottom:1px solid rgba(40,50,100,.1);background:radial-gradient(circle at 22px 18px,#ff5f57 6px,transparent 7px),radial-gradient(circle at 42px 18px,#febc2e 6px,transparent 7px),radial-gradient(circle at 62px 18px,#28c840 6px,transparent 7px)}
[class*="st-key-kartu"],.langkah,[data-testid="stMetric"]{background:rgba(255,255,255,.45);border:1px solid rgba(40,50,100,.12);border-radius:20px;box-shadow:0 8px 18px rgba(30,30,90,.12)}
[class*="st-key-kartu"]{padding:14px;min-height:150px;justify-content:space-between;transition:transform .2s}
[class*="st-key-kartu"]:hover{transform:translateY(-4px)}
.stButton button,.stFormSubmitButton button,.badge{background:rgba(255,255,255,.6);border:1px solid rgba(40,50,100,.12);border-radius:30px;box-shadow:0 4px 12px rgba(30,30,90,.16)}
.stButton button:hover,.stFormSubmitButton button:hover{background:#e6edff;border-color:rgba(40,50,100,.2)}
.stButton button:active{transform:translateY(3px);box-shadow:none}
.langkah{padding:8px 12px;margin-bottom:12px;color:#1d2088}
[data-testid="stMetric"]{padding:10px 6px;text-align:center}
[data-testid="stMetric"] *{color:#1d2088!important;justify-content:center}
[data-testid="stForm"]{border:0;padding:0}
[data-testid="stCode"] pre,[data-testid="stTextInput"] div:has(>input),[data-testid="stTextInput"] input{background:rgba(255,255,255,.55)!important}
[data-testid="stCode"] code,[data-testid="stCode"] code span,[data-testid="stTextInput"] input{color:#1d2088!important;-webkit-text-fill-color:#1d2088}
[data-testid="stTextInput"] input::placeholder{color:#777b9e;-webkit-text-fill-color:#777b9e}
[data-testid="stAlertContainer"]{background:#e3f6e8!important}
[data-testid="stAlertContainer"] p{color:#14532d!important;font-weight:700}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]){background:#fde8e8!important}
[data-testid="stAlertContentError"] p{color:#991b1b!important}
[data-testid="stTable"] :is(th,td){background:rgba(255,255,255,.45);color:#1d2088}
[data-testid="stTable"],[data-testid="stTable"] *{border-color:rgba(40,50,100,.12)!important}
[data-testid="stColumn"]:has(>div .st-key-tengah){position:sticky;top:50px;align-self:flex-start}
.kredit{text-align:center;margin-top:56px;color:#1d2088;line-height:1.5}
.dock{display:inline-flex;flex-wrap:wrap;justify-content:center;gap:28px;padding:14px 30px;background:rgba(255,255,255,.35);border:1px solid rgba(40,50,100,.12);border-radius:28px;box-shadow:0 14px 30px rgba(40,50,100,.16)}
.orang{transition:transform .2s}
.orang:hover{transform:translateY(-10px) scale(1.1)}
.ikon{width:58px;height:58px;margin:0 auto 6px;border-radius:15px;color:#fff;font-weight:700;font-size:26px;line-height:58px;box-shadow:inset 0 2px 0 rgba(255,255,255,.5),0 5px 10px rgba(0,0,0,.2)}
@keyframes apung{50%{transform:translateY(-12px)}}
.hero{margin-bottom:32px}
</style>"""


def data_uri(svg):
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def sepeda():
    roda = "".join(f'<circle cx="{x}" cy="104" r="34" fill="none" stroke="#8367d6" stroke-width="15"/>'
                   for x in (52, 168))
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 160">'
            '<filter id="f" x="-20%" y="-20%" width="140%" height="150%">'
            '<feGaussianBlur in="SourceAlpha" stdDeviation="3.5" result="b"/>'
            '<feSpecularLighting in="b" surfaceScale="6" specularConstant=".9" specularExponent="18" '
            'lighting-color="#fff" result="s"><feDistantLight azimuth="235" elevation="48"/></feSpecularLighting>'
            '<feComposite in="s" in2="SourceAlpha" operator="in" result="k"/>'
            '<feDropShadow in="SourceGraphic" dy="8" stdDeviation="6" flood-color="#4b519c" '
            'flood-opacity=".28" result="d"/>'
            '<feMerge><feMergeNode in="d"/><feMergeNode in="k"/></feMerge></filter>'
            f'<g filter="url(#f)" stroke-linecap="round" stroke-linejoin="round">{roda}'
            '<path d="M52 104L82 58H144L106 104ZM106 104L74 42M144 58L168 104M144 58L136 32h20" '
            'fill="none" stroke="#35ab8b" stroke-width="13"/>'
            '<path d="M60 40h30" stroke="#5b469f" stroke-width="16"/>'
            '<g fill="#a8e6cf"><circle cx="52" cy="104" r="9"/><circle cx="168" cy="104" r="9"/>'
            '<circle cx="106" cy="104" r="11"/></g></g></svg>')


def gumpal(cx, cy, jari, benih):
    acak = random.Random(benih)
    titik = []
    for i in range(7):
        sudut, r = i * math.tau / 7, jari * acak.uniform(.5, 1.35)
        titik.append((cx + r * math.cos(sudut), cy + r * math.sin(sudut)))
    d = f"M{titik[0][0]:.0f} {titik[0][1]:.0f}"
    for i in range(7):
        p0, p1, p2, p3 = (titik[(i + k - 1) % 7] for k in range(4))
        d += (f"C{p1[0] + (p2[0] - p0[0]) / 5:.0f} {p1[1] + (p2[1] - p0[1]) / 5:.0f} "
              f"{p2[0] - (p3[0] - p1[0]) / 5:.0f} {p2[1] - (p3[1] - p1[1]) / 5:.0f} {p2[0]:.0f} {p2[1]:.0f}")
    return d + "Z"


def tampil_liquid():
    isi = ""
    daftar = [(90, 300, 190, 3), (1340, 690, 220, 8), (1150, 90, 95, 5), (470, 800, 110, 12), (930, 560, 70, 21)]
    for n, (cx, cy, jari, benih) in enumerate(daftar):
        bentuk = [gumpal(cx, cy, jari, benih + k * 40) for k in range(3)]
        isi += (f'<path d="{bentuk[0]}" fill="url(#g)" filter="url(#f)">'
                f'<animate attributeName="d" dur="{14 + n * 3}s" repeatCount="indefinite" '
                f'values="{";".join(bentuk + bentuk[:1])}"/>'
                f'<animateTransform attributeName="transform" type="translate" dur="{19 + n * 2}s" '
                'repeatCount="indefinite" values="0 0;40 -50;-30 30;0 0"/></path>')
    gambar = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice">'
              '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#a9c2f5"/>'
              '<stop offset=".45" stop-color="#e6dcfb"/><stop offset=".75" stop-color="#c3b2ec"/>'
              '<stop offset="1" stop-color="#aadde2"/></linearGradient>'
              '<filter id="f" x="-30%" y="-30%" width="160%" height="160%">'
              '<feGaussianBlur in="SourceAlpha" stdDeviation="14" result="b"/>'
              '<feSpecularLighting in="b" surfaceScale="12" specularConstant=".8" specularExponent="22" '
              'lighting-color="#fff" result="s"><feDistantLight azimuth="225" elevation="45"/></feSpecularLighting>'
              '<feComposite in="s" in2="SourceAlpha" operator="in" result="k"/>'
              '<feMerge><feMergeNode in="SourceGraphic"/><feMergeNode in="k"/></feMerge></filter></defs>'
              f'<g opacity=".85">{isi}</g></svg>')
    st.markdown(
        '<img style="position:fixed;left:0;top:0;width:100vw;height:100vh;max-width:none;'
        f'object-fit:cover;pointer-events:none;z-index:-1" src="{data_uri(gambar)}">',
        unsafe_allow_html=True,
    )


def tampil_pembuka():
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(
        f'<div class="hero"><img class="stiker" src="{data_uri(sepeda())}"><h1>{JUDUL}</h1>'
        '<span class="badge">KB prolog_kb.pl berhasil dimuat</span></div>',
        unsafe_allow_html=True,
    )


def tampil_credit():
    warna = ["#ff5f57", "#febc2e", "#28c840", "#3b82f6"]
    daftar = "".join(
        f'<div class="orang"><div class="ikon" style="background:{w}">{ikon}</div>'
        f'<b>{nama}</b><br><small>{nim}</small></div>'
        for (nama, nim, ikon), w in zip(ANGGOTA, warna)
    )
    st.markdown(
        f'<div class="kredit"><div class="dock">{daftar}</div>'
        f'<div style="margin-top:18px">{MATKUL}<br><b>{KAMPUS}</b></div></div>',
        unsafe_allow_html=True,
    )

# -- JEJAK PEMBUKTIAN
# Meta-interpreter yang mencatat setiap goal beserta kedalamannya
# Hanya klausa dari prolog_kb.pl yang diuraikan lebih lanjut
JEJAK = [
    "jejak(true, _, []) :- !",
    "jejak((A, B), D, L) :- !, jejak(A, D, LA), jejak(B, D, LB), append(LA, LB, L)",
    "(jejak(G, D, [D-G|L]) :- source_file(G, F), sub_atom(F, _, _, 0, 'prolog_kb.pl'), !, "
    "clause(G, B), D1 is D + 1, jejak(B, D1, L))",
    "jejak(G, D, [D-G]) :- call(G)",
]


@st.cache_resource
def pasang_jejak(_kb):
    for klausa in JEJAK:
        _kb._prolog.assertz(klausa)


def tampil_jejak(kb):
    if "hasil" not in st.session_state:
        return
    goal, solusi, galat = st.session_state.hasil
    if galat:
        return
    pasang_jejak(kb)
    with st.container(key="panel_jejak"):
        st.markdown("**Proses Pembuktian**")
        if not solusi:
            st.markdown("Tidak ada fakta atau rule yang memenuhi seluruh syarat.")
            return
        data = kb.tanya(
            f"Tujuan_ = ({goal.strip().rstrip('.')}), jejak(Tujuan_, 0, Daftar_), "
            "findall(Teks_, (member(Lv_-Gl_, Daftar_), "
            "format(string(Teks_), '~w|~W', [Lv_, Gl_, [quoted(true)]])), Baris_)"
        )
        baris = []
        for teks in data[0]["Baris_"]:
            teks = teks.decode() if isinstance(teks, bytes) else str(teks)
            level, isi = teks.split("|", 1)
            baris.append("    " * int(level) + re.sub(r"_\d+", "X", isi))
        st.code("\n".join(baris), language="prolog")

# -- ALASAN HASIL
# Kunci adalah nama predikat
# Nilai berisi alasan jika VALID dan jika TIDAK VALID
ALASAN = {
    "bottleneck_awal": ("Kapasitas jalan ini sama dengan arus maksimum awal dan dilalui semua rute.",
                        "Jalan ini tidak memenuhi syarat arus maksimum dan semua rute."),
    "kapasitas_turun": ("Ada atraksi di jalan ini sehingga kapasitasnya lebih kecil dari kapasitas normal.",
                        "Tidak ada atraksi yang menurunkan kapasitas jalan ini."),
    "bottleneck_baru": ("Kapasitas saat atraksi lebih kecil dari arus maksimum awal.",
                        "Jalan ini tidak mengalami penurunan kapasitas di bawah arus awal."),
    "perlu_rekayasa": ("Jalan ini menjadi bottleneck baru dan dilalui semua rute.",
                       "Jalan ini bukan bottleneck baru yang dilalui semua rute."),
    "corong": ("Kedua jalan tersambung dan jalan tujuan lebih sempit.",
               "Kedua jalan tidak tersambung atau tidak menyempit."),
    "tambah_tanpa_hiasan": ("Lajur yang lebih ramping membuat jumlah lajur bertambah.",
                            "Tidak ada tambahan kapasitas pada jalan ini."),
    "tambah_tanpa_penonton": ("Ruang yang dipakai penonton dapat digunakan sebagai lajur.",
                              "Tidak ada tambahan kapasitas pada jalan ini."),
}


# -- TRACE TEORI
# Contoh tetap untuk Rule 4 pada unifikasi dan Rule 3 pada resolusi
MGU = [
    ("1", "bottleneck_baru(jl_lawu, Kapasitas)", "bottleneck_baru(Jalan, K1)", "{Jalan/jl_lawu, K1/Kapasitas}"),
    ("2", "kapasitas_turun(jl_lawu, Kapasitas)", "kapasitas_turun(Jalan2, K1b)", "{Jalan2/jl_lawu, K1b/Kapasitas}"),
]
RESOLUSI = [
    ("C1", "¬KT(j,k) ∨ ¬MF(m) ∨ ¬LK(k,m) ∨ BB(j,k)", "R3 dalam CNF"),
    ("C2", "KT(jl_lawu,30)", "Hasil R2"),
    ("C3", "MF(60)", "Fakta"),
    ("C4", "LK(30,60)", "Aritmetika"),
    ("C5", "¬BB(jl_lawu,30)", "Negasi goal"),
    ("C6", "¬KT(jl_lawu,30) ∨ ¬MF(m) ∨ ¬LK(30,m)", "C1 dan C5, {j/jl_lawu, k/30}"),
    ("C7", "¬MF(m) ∨ ¬LK(30,m)", "C6 dan C2, { }"),
    ("C8", "¬LK(30,60)", "C7 dan C3, {m/60}"),
    ("C9", "□", "C8 dan C4, { }"),
]


def tampil_trace(kb):
    tampil_jejak(kb)
    if "hasil" not in st.session_state:
        return
    goal, solusi, _ = st.session_state.hasil
    if goal.split("(")[0].strip() != "bottleneck_baru" or not solusi:
        return
    with st.container(key="panel_teori"):
        st.markdown("**Unifikasi**")
        st.table([{"Langkah": n, "Term 1": a, "Term 2": b, "MGU": m} for n, a, b, m in MGU])
        st.markdown("**Resolusi**")
        st.table([{"Klausa": k, "Isi": i, "Asal": a} for k, i, a in RESOLUSI])
        st.markdown("Klausa kosong □ berarti terjadi kontradiksi sehingga goal terbukti.")

# -- NAVIGASI
def tampil_navigasi():
    menu = [("uji", "Query"), ("uji", "Hasil"), ("rules", "Rules"), ("tim", "Tim")]
    tautan = "".join(f'<a href="#{t}" target="_self">{nama}</a>' for t, nama in menu)
    st.markdown(
        "<style>.nav{display:flex;justify-content:center;gap:8px;flex-wrap:wrap}"
        ".nav a{padding:6px 18px;border-radius:20px;background:#fff;border:1px solid #d2d2d7;"
        "color:#1d2088!important;text-decoration:none!important;font-weight:600}"
        ".nav a:hover{background:#f0f0f3}"
        ".panduan{text-align:center;margin:10px 0 24px;color:#6e6e73}</style>"
        f'<div class="nav">{tautan}</div>'
        '<div class="panduan">1. Pilih query di kiri  →  2. Baca hasil di tengah  →  '
        '3. Lihat analisis di kanan</div>',
        unsafe_allow_html=True,
    )


def jangkar(nama):
    st.markdown(f'<div id="{nama}"></div>', unsafe_allow_html=True)

# -- PROGRAM UTAMA
def main():
    st.set_page_config(page_title="Inferensi Kebijakan", layout="wide")
    # KB dimuat sebelum status ditampilkan
    kb = muat_kb()
    tampil_pembuka()
    tampil_navigasi()
    jangkar("uji")
    kiri, tengah, kanan = st.columns([1.3, 1.1, 0.9], gap="medium")
    with kiri:
        uji, kustom = st.tabs(["Query Uji", "Query Kustom"])
        with uji:
            tampil_tombol(kb)
        with kustom:
            tampil_kustom(kb)
    with tengah, st.container(key="tengah"):
        tampil_hasil()
        tampil_trace(kb)
        tampil_riwayat()
    with kanan:
        tampil_alur(kb)
        tampil_kapasitas(kb)
        tampil_ringkasan(kb)
    jangkar("rules")
    with st.container(key="rules"):
        st.markdown("**Daftar 8 Rules**")
        st.table([{"No": i, "Rule": r.nama, "Arti": r.arti} for i, r in enumerate(RULES, 1)])
    jangkar("tim")
    tampil_credit()


if __name__ == "__main__":
    main()