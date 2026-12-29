:- encoding(utf8).
% =====================================================================
% prolog_kb.pl
% Knowledge Base FOL - Analisis Kelancaran Arus
% Karnaval Sepeda Hias Karanganyar HUT RI ke-78 (18 Agustus 2023)
% Lanjutan Tugas Besar Graf, Kasus 17.
%
% Cara membaca tanda sumber pada setiap fakta:
%   [berita]   tertulis pada berita yang dipakai di Tugas Besar
%   [ukur]     diukur kasar dari Google Maps
%   [asumsi]   ditetapkan kelompok karena berita tidak menyebutnya
%   [hitungan] hasil perhitungan atau pengolahan data pada Tugas Besar
%
% Catatan penting:
% Berita menyebut acara berjalan lancar. Bottleneck pada KB ini adalah
% hasil skenario pemodelan, bukan laporan kemacetan yang benar terjadi.
%
% Satuan: lebar dalam meter, waktu dalam detik,
%         kapasitas dan flow dalam sepeda per menit.
% =====================================================================


% =====================================================================
% BAGIAN 1. FAKTA
% =====================================================================

% ---------- 1.1 Acara dan aktor ----------

% acara(Acara, Kota). [berita]
acara(karnaval_sepeda_hias, karanganyar).

% jumlah_peserta(Acara, Orang). Sekitar 1.500 orang. [berita]
jumlah_peserta(karnaval_sepeda_hias, 1500).

% menggunakan_hiasan(Acara, Hiasan). Hiasan berukuran besar. [berita]
menggunakan_hiasan(karnaval_sepeda_hias, kupu_kupu_raksasa).
menggunakan_hiasan(karnaval_sepeda_hias, kapal).

% lokasi_atraksi(Acara, Jalan). Depan panggung kehormatan. [berita]
lokasi_atraksi(karnaval_sepeda_hias, jl_lawu).

% ---------- 1.2 Jalan ----------

% lebar_jalan(Jalan, Meter). [ukur]
lebar_jalan(palur_karanganyar, 18).
lebar_jalan(jl_lawu, 17).
lebar_jalan(sukoharjo_karanganyar, 12.4).
lebar_jalan(raya_papahan, 4.3).
lebar_jalan(jl_cipto, 4).
% Ruas penghubung dari Jl. Lawu ke Jl. Cipto. [asumsi]
lebar_jalan(konektor_cipto, 6).

% menyambung(JalanAsal, JalanTujuan). Arah arus peserta. [hitungan]
menyambung(jl_lawu, konektor_cipto).
menyambung(konektor_cipto, jl_cipto).

% ---------- 1.3 Rute ----------

% rute(Rute, Acara). Tiga alternatif rute hasil routing. [hitungan]
rute(rute_1, karnaval_sepeda_hias).
rute(rute_2, karnaval_sepeda_hias).
rute(rute_3, karnaval_sepeda_hias).

% dilalui(Rute, Jalan). Bagian awal tiap rute berbeda. [hitungan]
dilalui(rute_1, palur_karanganyar).
dilalui(rute_2, raya_papahan).
dilalui(rute_3, sukoharjo_karanganyar).

% Ketiga rute bertemu di Jl. Lawu. [hitungan]
dilalui(rute_1, jl_lawu).
dilalui(rute_2, jl_lawu).
dilalui(rute_3, jl_lawu).

% Ketiga rute berakhir lewat Jl. Cipto menuju stadion. [hitungan]
dilalui(rute_1, jl_cipto).
dilalui(rute_2, jl_cipto).
dilalui(rute_3, jl_cipto).

% ---------- 1.4 Parameter kapasitas ----------

% lebar_lajur(Kondisi, Meter).
% dengan_hiasan: 0,8 x 0,6 + 0,2 x 2,0 + 0,3 = 1,18 [asumsi]
% tanpa_hiasan : 0,6 + 0,3 = 0,9                    [asumsi]
lebar_lajur(dengan_hiasan, 1.18).
lebar_lajur(tanpa_hiasan, 0.9).

% ruang_penonton(Posisi, Meter). Lebar yang terpakai penonton. [asumsi]
ruang_penonton(pinggir_jalan, 1.0).

% debit_per_lajur(Kendaraan, SepedaPerMenit).
% 60 x 1,5 m/detik dibagi jarak antarsepeda 3 m = 30 [asumsi]
debit_per_lajur(sepeda, 30).

% posisi_atraksi(Jalan, Jumlah). Zona 6 m memuat 5 posisi. [asumsi]
posisi_atraksi(jl_lawu, 5).

% henti_atraksi(Jalan, Detik). Lama satu rombongan berhenti. [asumsi]
henti_atraksi(jl_lawu, 10).

% maxflow_awal(Acara, SepedaPerMenit). Max-flow sebelum atraksi,
% hasil algoritma pada Tugas Besar Graf. [hitungan]
maxflow_awal(karnaval_sepeda_hias, 60).


% =====================================================================
% BAGIAN 2. RULES
% Semua variabel pada rule berlaku untuk semua nilai (kuantor ∀).
%
% Rantai 3 langkah (P -> Q -> R -> S):
%   P  ada atraksi di jalan (fakta)
%   Q  kapasitas jalan turun          (Rule 2)
%   R  jalan menjadi bottleneck baru  (Rule 3)
%   S  jalan perlu rekayasa           (Rule 4)
% =====================================================================

% Rule 1: kapasitas normal.
% JIKA lebar jalan diketahui, MAKA kapasitasnya adalah jumlah lajur
% yang muat (setelah dikurangi ruang penonton) dikali debit per lajur.
% FOL: ∀j∀l∀p∀w∀d (LebarJalan(j,l) ∧ RuangPenonton(p) ∧ LebarLajur(w) ∧ Debit(d)
%        → KapasitasNormal(j, ⌊(l−p)/w⌋·d))
kapasitas_normal(Jalan, K) :-
    lebar_jalan(Jalan, L),
    ruang_penonton(pinggir_jalan, P),
    lebar_lajur(dengan_hiasan, W),
    debit_per_lajur(sepeda, D),
    K is floor((L - P) / W) * D.

% Rule 2: atraksi menurunkan kapasitas.
% JIKA ada atraksi di jalan DAN kapasitas saat atraksi lebih kecil
% daripada kapasitas normal, MAKA kapasitas jalan turun menjadi K1.
% FOL: ∀j∀n∀t∀k0∀k1 (∃a LokasiAtraksi(a,j) ∧ Posisi(j,n) ∧ Henti(j,t)
%        ∧ k1 = ⌊60n/t⌋ ∧ KapasitasNormal(j,k0) ∧ k1 < k0 → KapasitasTurun(j,k1))
kapasitas_turun(Jalan, K1) :-
    lokasi_atraksi(_Acara, Jalan),
    posisi_atraksi(Jalan, N),
    henti_atraksi(Jalan, T),
    K1 is N * 60 // T,
    kapasitas_normal(Jalan, K0),
    K1 < K0.

% Rule 3: bottleneck baru.
% JIKA kapasitas turun DAN nilainya lebih kecil dari max-flow awal,
% MAKA jalan tersebut menjadi bottleneck baru.
% FOL: ∀j∀k∀m (KapasitasTurun(j,k) ∧ ∃a MaxflowAwal(a,m) ∧ k < m
%        → BottleneckBaru(j,k))
bottleneck_baru(Jalan, K1) :-
    kapasitas_turun(Jalan, K1),
    maxflow_awal(_Acara, M),
    K1 < M.

% Rule 4: perlu rekayasa arus.
% JIKA jalan menjadi bottleneck baru DAN dilalui semua rute (tidak ada
% jalur alternatif), MAKA atraksi di jalan itu perlu diatur.
% FOL: ∀j∀a (∃k BottleneckBaru(j,k) ∧ ∃c Acara(a,c) ∧ ∀r (Rute(r,a) → Dilalui(r,j))
%        → PerluRekayasa(j, atur_atraksi))
perlu_rekayasa(Jalan, atur_atraksi) :-
    bottleneck_baru(Jalan, _K),
    acara(Acara, _Kota),
    forall(rute(R, Acara), dilalui(R, Jalan)).

% Rule 5: bottleneck sebelum atraksi.
% JIKA kapasitas normal jalan sama dengan max-flow awal DAN jalan itu
% dilalui semua rute, MAKA jalan itu penentu kelancaran seluruh acara.
% FOL: ∀j∀k∀a (MaxflowAwal(a,k) ∧ KapasitasNormal(j,k) ∧ ∀r (Rute(r,a) → Dilalui(r,j))
%        → BottleneckAwal(j,k))
bottleneck_awal(Jalan, K) :-
    maxflow_awal(Acara, K),
    kapasitas_normal(Jalan, K),
    forall(rute(R, Acara), dilalui(R, Jalan)).

% Rule 6: efek corong.
% JIKA arus dari jalan A menyambung ke jalan B DAN B lebih sempit
% daripada A, MAKA terjadi penyempitan dari A ke B.
% FOL: ∀a∀b∀x∀y (Menyambung(a,b) ∧ LebarJalan(a,x) ∧ LebarJalan(b,y) ∧ y < x
%        → Corong(a,b))
corong(A, B) :-
    menyambung(A, B),
    lebar_jalan(A, LebarA),
    lebar_jalan(B, LebarB),
    LebarB < LebarA.

% Rule 7: pengaruh hiasan besar.
% JIKA acara memakai hiasan besar DAN jalan adalah bottleneck awal DAN
% lajur lebih ramping tanpa hiasan itu, MAKA kapasitas jalan dapat
% bertambah sebanyak Tambah. once/1 berperan sebagai "ada minimal satu".
% FOL: ∀j∀k0∀t (∃a∃h MenggunakanHiasan(a,h) ∧ BottleneckAwal(j,k0)
%        ∧ t = KapasitasLajurRamping(j) − k0 ∧ t > 0 → TambahTanpaHiasan(j,t))
tambah_tanpa_hiasan(Jalan, Tambah) :-
    once(menggunakan_hiasan(_Acara, _Hiasan)),
    bottleneck_awal(Jalan, K0),
    lebar_jalan(Jalan, L),
    ruang_penonton(pinggir_jalan, P),
    lebar_lajur(tanpa_hiasan, W),
    debit_per_lajur(sepeda, D),
    Tambah is floor((L - P) / W) * D - K0,
    Tambah > 0.

% Rule 8: pengaruh penonton di badan jalan.
% JIKA jalan adalah bottleneck awal DAN penonton tidak lagi memakai
% badan jalan, MAKA kapasitasnya dapat bertambah sebanyak Tambah.
% FOL: ∀j∀k0∀t (BottleneckAwal(j,k0) ∧ t = KapasitasLebarPenuh(j) − k0 ∧ t > 0
%        → TambahTanpaPenonton(j,t))
tambah_tanpa_penonton(Jalan, Tambah) :-
    bottleneck_awal(Jalan, K0),
    lebar_jalan(Jalan, L),
    lebar_lajur(dengan_hiasan, W),
    debit_per_lajur(sepeda, D),
    Tambah is floor(L / W) * D - K0,
    Tambah > 0.
