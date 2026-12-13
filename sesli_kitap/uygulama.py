"""Sesli Kitap Yap: PDF / EPUB / TXT dosyasını bölüm bölüm Türkçe MP3'e çevirir. İnternet gerekmez.

Pencereli:   python -m sesli_kitap.uygulama [dosya]
Penceresiz:  python -m sesli_kitap.uygulama dosya --penceresiz [--ses ema|antalia] [--yalniz-temizle] [--cikti klasör]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from . import cikar, okunus, temizle

KOK = Path(__file__).resolve().parent.parent
HARF_SN = 16.3            # okuma temposu (harf / saniye): doğal seste ölçülen değer (hızlı ses 13,7)
URETIM_KATSAYI = 0.12     # üretim süresi ≈ ses süresinin bu katı (ölçüm: 64 dk ses 7 dk 18 sn; 6 iş parçacığı)
TUR_RENK = {"ustbilgi": "#c0392b", "sayfano": "#d35400", "dipnot": "#8e44ad", "icindekiler": "#7f8c8d", "baslik": "#1f6feb"}
TUR_AD = {"ustbilgi": "üst / alt bilgi", "sayfano": "sayfa numarası", "dipnot": "dipnot", "icindekiler": "içindekiler", "baslik": "bölüm başlığı"}


@dataclass
class Kitap:
    yol: Path
    ad: str
    sonuc: temizle.Sonuc
    sayfalar: list            # yalnız PDF'te dolu
    ham: str = ""


def dosya_ac(yol: str | Path, ilerleme=None) -> Kitap:
    yol = Path(yol)
    uz = yol.suffix.lower()
    if uz == ".pdf":
        sayfalar, yer = cikar.pdf_oku(yol, ilerleme)
        ham = temizle.ham_metin(sayfalar)
        return Kitap(yol, yol.stem, temizle.pdf_temizle(sayfalar, yer), sayfalar, ham)
    if uz == ".epub":
        return Kitap(yol, yol.stem, temizle.bloklardan(cikar.epub_oku(yol)), [])
    if uz in (".txt", ".md"):
        return Kitap(yol, yol.stem, temizle.bloklardan(cikar.txt_oku(yol)), [])
    raise ValueError("Desteklenen dosyalar: PDF, EPUB, TXT")


def guvenli_ad(ad: str) -> str:
    ad = re.sub(r'[\\/:*?"<>|]+', " ", ad)
    return re.sub(r"\s+", " ", ad).strip(" .")[:80] or "bolum"


def sure_yaz(sn: float) -> str:
    sn = int(round(sn))
    s, d = divmod(sn // 60, 60)
    return f"{s} sa {d:02d} dk" if s else f"{d} dk {sn % 60:02d} sn"


def bolum_parcalari(b: temizle.Bolum, kisaltmalar, dipnot_oku: bool) -> list[tuple[str, float]]:
    parcalar: list[tuple[str, float]] = [(okunus.okunusa_cevir(b.baslik, kisaltmalar) + ".", 1.0)]
    for par in b.paragraflar:
        cumleler = okunus.parcala(okunus.okunusa_cevir(par, kisaltmalar))
        for i, c in enumerate(cumleler):
            parcalar.append((c, 0.6 if i == len(cumleler) - 1 else 0.25))
    if dipnot_oku and b.dipnotlar:
        parcalar.append(("Dipnotlar.", 0.8))
        for d in b.dipnotlar:
            for c in okunus.parcala(okunus.okunusa_cevir(d, kisaltmalar)):
                parcalar.append((c, 0.4))
    return [(m, s) for m, s in parcalar if re.search(r"\w", m)]


def temiz_metin_yaz(kitap: Kitap, klasor: Path) -> None:
    klasor.mkdir(parents=True, exist_ok=True)
    with open(klasor / "temiz-metin.txt", "w", encoding="utf-8") as f:
        for b in kitap.sonuc.bolumler:
            f.write(f"# {b.baslik}\n\n" + "\n\n".join(b.paragraflar) + "\n\n")
    with open(klasor / "rapor.txt", "w", encoding="utf-8") as f:
        f.write(f"{kitap.yol.name}\n\nTemizlik özeti\n")
        for ad, n in kitap.sonuc.sayac.items():
            f.write(f"  {ad}: {n}\n")
        f.write("\nBölümler\n")
        for i, b in enumerate(kitap.sonuc.bolumler, 1):
            f.write(f"  {i:02d}. {b.baslik}  ({b.kelime} kelime, {len(b.dipnotlar)} dipnot satırı)\n")
        if kitap.sonuc.supheli:
            f.write("\nElle bakılacak yerler\n" + "\n".join("  " + s for s in kitap.sonuc.supheli) + "\n")


def uret(kitap: Kitap, klasor: Path, ses_ad: str, secili: list[int] | None = None, dipnot_oku: bool = False,
         olay=None, dur=None, motor=None) -> dict:
    """Seçili bölümleri seslendirir. olay(tür, **bilgi) ile ilerleme bildirir."""
    from . import ses as ses_modulu

    olay = olay or (lambda *a, **k: None)
    klasor.mkdir(parents=True, exist_ok=True)
    temiz_metin_yaz(kitap, klasor)
    kisaltmalar = okunus.kisaltma_yukle(KOK / "okunus.txt")
    bolumler = kitap.sonuc.bolumler
    secili = secili if secili is not None else list(range(len(bolumler)))
    olay("yukleniyor")
    t_yuk = time.perf_counter()
    motor = motor or ses_modulu.Motor(ses_ad)
    ozet = {"ses": ses_ad, "izlek": motor.izlek, "model_yukleme_sn": round(time.perf_counter() - t_yuk, 2), "bolumler": []}
    toplam_ses = toplam_uretim = 0.0
    for sira in secili:
        b = bolumler[sira]
        hedef = klasor / f"{sira + 1:02d} - {guvenli_ad(b.baslik)}"
        if hedef.with_suffix(".mp3").exists() or hedef.with_suffix(".wav").exists():
            olay("atlandi", sira=sira)
            continue
        parcalar = bolum_parcalari(b, kisaltmalar, dipnot_oku)
        etiket = {"title": b.baslik, "album": kitap.ad, "track": f"{sira + 1}/{len(bolumler)}", "genre": "Audiobook"}
        olay("bolum", sira=sira, parca=len(parcalar))
        dosya, ses_sn, uretim_sn = ses_modulu.bolum_seslendir(
            motor, parcalar, hedef, etiket,
            ilerleme=lambda i, n, s, u, sira=sira: olay("parca", sira=sira, i=i, n=n, ses_sn=s, uretim_sn=u),
            dur=dur)
        if dosya is None:
            olay("durdu", sira=sira)
            break
        toplam_ses += ses_sn
        toplam_uretim += uretim_sn
        ozet["bolumler"].append({"sira": sira + 1, "baslik": b.baslik, "dosya": dosya.name, "harf": b.harf,
                                 "ses_sn": round(ses_sn, 1), "uretim_sn": round(uretim_sn, 1)})
        olay("bolum_bitti", sira=sira, dosya=dosya.name, ses_sn=ses_sn, uretim_sn=uretim_sn)
    ozet |= {"toplam_ses_sn": round(toplam_ses, 1), "toplam_uretim_sn": round(toplam_uretim, 1)}
    (klasor / "uretim.json").write_text(json.dumps(ozet, ensure_ascii=False, indent=1), encoding="utf-8")
    olay("bitti", **ozet)
    return ozet


# ---------------------------------------------------------------- pencere
def koyu_baslik(pencere_) -> None:
    """Windows başlık çubuğunu koyu yapar (olmazsa sessizce geçer)."""
    try:
        import ctypes
        pencere_.update_idletasks()
        h = ctypes.windll.user32.GetParent(pencere_.winfo_id())
        deger = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(h, 20, ctypes.byref(deger), ctypes.sizeof(deger))
    except Exception:  # noqa: BLE001
        pass


def pencere(ilk_dosya: str | None = None, oto: dict | None = None) -> None:
    import tkinter as tk
    from tkinter import filedialog, ttk

    oto = oto or {}
    kok = tk.Tk()
    kok.title("Sesli Kitap Yap")
    B = float(oto.get("buyut") or 1)          # kayıt için büyütme (yazılar tk ölçeğiyle, ölçüler px() ile)
    if B != 1:
        kok.tk.call("tk", "scaling", float(kok.tk.call("tk", "scaling")) * B)

    def px(n):
        return int(round(n * B))

    kok.geometry(f"{px(980)}x{px(680)}" + (oto.get("konum") or ""))
    kok.minsize(px(860), px(600))
    if oto.get("konum"):
        kok.attributes("-alpha", 0.999)      # ekran dışındayken de tam çizilsin (pencere kaydı için)
    ARKA, KART, YAZI, SOLUK, VURGU = "#14161a", "#1e2127", "#e8e6e1", "#9aa0a6", "#f2b233"
    kok.configure(bg=ARKA)
    stil = ttk.Style(kok)
    stil.theme_use("clam")
    stil.configure(".", background=ARKA, foreground=YAZI, fieldbackground=KART, font=("Segoe UI", 11))
    stil.configure("Treeview", background=KART, fieldbackground=KART, foreground=YAZI, rowheight=px(30), borderwidth=0)
    stil.configure("Treeview.Heading", background="#2a2e36", foreground=YAZI, font=("Segoe UI Semibold", 10))
    stil.map("Treeview", background=[("selected", "#33435c")])
    stil.configure("TButton", background="#2a2e36", foreground=YAZI, padding=(px(14), px(8)), borderwidth=0)
    stil.map("TButton", background=[("active", "#3a3f49"), ("disabled", "#22252b")], foreground=[("disabled", "#666")])
    stil.configure("Ana.TButton", background=VURGU, foreground="#14161a", font=("Segoe UI Semibold", 12))
    stil.map("Ana.TButton", background=[("active", "#ffc94d"), ("disabled", "#5a4a20")])
    stil.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])          # dış çerçeve çizgisi yok
    stil.configure("Treeview.Heading", relief="flat", borderwidth=0, padding=(px(8), px(6)))
    stil.map("Treeview.Heading", background=[("active", "#2a2e36")])
    stil.configure("Vertical.TScrollbar", background="#2a2e36", troughcolor=KART, bordercolor=KART, arrowcolor=SOLUK,
                   lightcolor="#2a2e36", darkcolor="#2a2e36")
    for ad in ("TRadiobutton", "TCheckbutton"):
        stil.configure(ad, background=ARKA, foreground=YAZI, indicatorcolor=KART, indicatorbackground=KART,
                       upperbordercolor=SOLUK, lowerbordercolor=SOLUK, focuscolor=ARKA,
                       indicatorsize=px(13), indicatormargin=px(4))
        stil.map(ad, background=[("active", ARKA)], indicatorbackground=[("selected", VURGU)],
                 indicatorforeground=[("selected", "#14161a")], foreground=[("active", YAZI)])
    koyu_baslik(kok)
    stil.configure("Horizontal.TProgressbar", troughcolor=KART, background=VURGU, borderwidth=0, thickness=px(14))

    durum = {"kitap": None, "secili": set(), "calisiyor": False, "dur": False, "klasor": None}
    ses_sec = tk.StringVar(value="ema")
    dipnot_sec = tk.BooleanVar(value=False)

    ust = tk.Frame(kok, bg=ARKA)
    ust.pack(fill="x", padx=px(18), pady=(px(16), px(6)))
    baslik = tk.Label(ust, text="Bir PDF, EPUB ya da TXT dosyası seç", bg=ARKA, fg=YAZI, font=("Segoe UI Semibold", 16), anchor="w")
    baslik.pack(side="left", fill="x", expand=True)
    sec_dugme = ttk.Button(ust, text="Dosya seç…")
    sec_dugme.pack(side="right")

    ozet = tk.Label(kok, text="Dosyayı SESLI-KITAP.bat simgesinin üstüne de sürükleyebilirsin.", bg=ARKA, fg=SOLUK,
                    font=("Segoe UI", 11), anchor="w", justify="left")
    ozet.pack(fill="x", padx=px(18))

    orta = tk.Frame(kok, bg=ARKA)
    orta.pack(fill="both", expand=True, padx=px(18), pady=px(10))
    agac = ttk.Treeview(orta, columns=("sec", "baslik", "kelime", "sure", "durum"), show="headings", selectmode="browse")
    for ad, yazi, gen, hiza in (("sec", "", 40, "center"), ("baslik", "Bölüm", 430, "w"), ("kelime", "Kelime", 90, "e"),
                                 ("sure", "Tahmini süre", 130, "e"), ("durum", "Durum", 220, "w")):
        agac.heading(ad, text=yazi)
        agac.column(ad, width=px(gen), anchor=hiza, stretch=(ad == "baslik"))
    kaydir = ttk.Scrollbar(orta, orient="vertical", command=agac.yview)
    agac.configure(yscrollcommand=kaydir.set)
    agac.pack(side="left", fill="both", expand=True)
    kok.after(600, lambda: kaydir.pack(side="right", fill="y") if agac.yview() != (0.0, 1.0) else None)

    ayar = tk.Frame(kok, bg=ARKA)
    ayar.pack(fill="x", padx=px(18))
    tk.Label(ayar, text="Ses:", bg=ARKA, fg=SOLUK).pack(side="left")
    ttk.Radiobutton(ayar, text="Doğal (kadın ses)", variable=ses_sec, value="ema").pack(side="left", padx=(8, 14))
    ttk.Radiobutton(ayar, text="Hızlı (erkek ses)", variable=ses_sec, value="antalia").pack(side="left")
    ttk.Checkbutton(ayar, text="Dipnotları bölüm sonunda oku", variable=dipnot_sec).pack(side="left", padx=24)

    alt = tk.Frame(kok, bg=ARKA)
    alt.pack(fill="x", padx=px(18), pady=(px(10), px(4)))
    cubuk = ttk.Progressbar(alt, mode="determinate", maximum=1000)
    cubuk.pack(fill="x")
    bilgi = tk.Label(alt, text="", bg=ARKA, fg=YAZI, font=("Consolas", 11), anchor="w")
    bilgi.pack(fill="x", pady=(6, 0))

    dugmeler = tk.Frame(kok, bg=ARKA)
    dugmeler.pack(fill="x", padx=px(18), pady=(px(6), px(16)))
    onizle_dugme = ttk.Button(dugmeler, text="Temizliği göster", state="disabled")
    onizle_dugme.pack(side="left")
    klasor_dugme = ttk.Button(dugmeler, text="Klasörü aç", state="disabled")
    klasor_dugme.pack(side="left", padx=10)
    basla_dugme = ttk.Button(dugmeler, text="Sesli kitabı üret", style="Ana.TButton", state="disabled")
    basla_dugme.pack(side="right")

    def ui(f, *a, **k):
        kok.after(0, lambda: f(*a, **k))

    def satir_yaz(i, **deger):
        for k, v in deger.items():
            agac.set(str(i), k, v)

    def yukle(yol: str):
        baslik.config(text=Path(yol).name)
        ozet.config(text="Okunuyor…", fg=SOLUK)
        agac.delete(*agac.get_children())
        basla_dugme.config(state="disabled")
        onizle_dugme.config(state="disabled")

        def is_():
            try:
                kitap = dosya_ac(yol, lambda i, n: ui(bilgi.config, text=f"sayfa {i} / {n}"))
            except cikar.MetinYok as h:
                ui(ozet.config, text="✘ " + str(h), fg="#ff6b6b")
                ui(bilgi.config, text="")
                return
            except Exception as h:  # noqa: BLE001
                ui(ozet.config, text=f"✘ Dosya okunamadı: {h}", fg="#ff6b6b")
                return
            ui(goster, kitap)

        threading.Thread(target=is_, daemon=True).start()

    def goster(kitap: Kitap):
        durum["kitap"] = kitap
        durum["klasor"] = (Path(oto["cikti"]) if oto.get("cikti")
                           else kitap.yol.parent / f"{guvenli_ad(kitap.ad)} - sesli kitap")
        s = kitap.sonuc.sayac
        durum["secili"] = set(range(len(kitap.sonuc.bolumler)))
        toplam = sum(b.harf for b in kitap.sonuc.bolumler) / HARF_SN
        parca = [f"{s['sayfa']} sayfa"] if s.get("sayfa") else []
        parca.append(f"{len(kitap.sonuc.bolumler)} bölüm")
        parca.append(f"yaklaşık {sure_yaz(toplam)} ses")
        temizlik = [f"{s[k]} {k}" for k in ("üst / alt bilgi satırı", "sayfa numarası", "dipnot", "satır sonu tiresi") if s.get(k)]
        ozet.config(text=" · ".join(parca) + ("\nTemizlendi: " + ", ".join(temizlik) if temizlik else ""), fg=YAZI)
        for i, b in enumerate(kitap.sonuc.bolumler):
            agac.insert("", "end", iid=str(i), values=("✔", b.baslik, f"{b.kelime:,}".replace(",", "."), sure_yaz(b.harf / HARF_SN), ""))
        bilgi.config(text=f"Tahmini üretim süresi: {sure_yaz(toplam * URETIM_KATSAYI)}")
        basla_dugme.config(state="normal")
        onizle_dugme.config(state="normal" if kitap.sayfalar else "disabled")
        # kayıt / deneme kipi: pencereyi komut satırından sür
        if oto.get("ses"):
            ses_sec.set(oto["ses"])
        if oto.get("onizle") and kitap.sayfalar:
            kok.after(int(1000 * float(oto.get("bekle", 1.5))), onizle)
            for k in range(int(oto.get("cevir", 0))):
                kok.after(int(1000 * (float(oto.get("bekle", 1.5)) + 3.0 * (k + 1))), lambda: durum["onizleme_git"](1))
        if oto.get("tik") is not None:          # bir bölümün işaretini kaldırıp geri koy (gösterim)
            def cevir_(i=int(oto["tik"])):
                durum["secili"] ^= {i}
                satir_yaz(i, sec="✔" if i in durum["secili"] else "")
                agac.selection_set(str(i))
            b0 = float(oto.get("bekle", 1.5))
            kok.after(int(1000 * b0), cevir_)
            kok.after(int(1000 * (b0 + 2.0)), cevir_)
            kok.after(int(1000 * (b0 + 3.0)), lambda: agac.selection_remove(agac.selection()))
            if oto.get("ses2"):
                kok.after(int(1000 * (b0 + 4.0)), lambda: ses_sec.set(oto["ses2"]))
                kok.after(int(1000 * (b0 + 6.0)), lambda: ses_sec.set("ema"))
        if oto.get("uret"):
            kok.after(int(1000 * float(oto.get("bekle", 1.5))), basla)

    def tikla(olay_):
        if durum["calisiyor"] or agac.identify_column(olay_.x) != "#1":
            return
        satir = agac.identify_row(olay_.y)
        if not satir:
            return
        i = int(satir)
        durum["secili"] ^= {i}
        satir_yaz(i, sec="✔" if i in durum["secili"] else "")

    agac.bind("<Button-1>", tikla)

    def dosya_sec():
        yol = filedialog.askopenfilename(title="Kitap dosyası seç", filetypes=[("Kitap", "*.pdf *.epub *.txt"), ("Hepsi", "*.*")])
        if yol:
            yukle(yol)

    def onizle():
        kitap: Kitap = durum["kitap"]
        if not kitap or not kitap.sayfalar:
            return
        p = tk.Toplevel(kok)
        p.title("Temizlik: silinenler renkli")
        p.geometry(f"{px(1100)}x{px(700)}" + (oto.get("konum") or ""))
        p.configure(bg=ARKA)
        koyu_baslik(p)
        if oto.get("konum"):
            p.attributes("-alpha", 0.999)
        durum["onizleme"] = p
        ustc = tk.Frame(p, bg=ARKA)
        ustc.pack(fill="x", padx=px(14), pady=px(10))
        sayfa_no = tk.IntVar(value=min(int(oto.get("onizle") or 3), len(kitap.sayfalar)))
        durum["onizleme_git"] = lambda adim: git(adim)
        for tur, ad in TUR_AD.items():
            tk.Label(ustc, text="■ " + ad, bg=ARKA, fg=TUR_RENK[tur], font=("Segoe UI Semibold", 10)).pack(side="right", padx=8)
        ttk.Button(ustc, text="◀", width=3, command=lambda: git(-1)).pack(side="left")
        etiket = tk.Label(ustc, text="", bg=ARKA, fg=YAZI, width=16)
        etiket.pack(side="left")
        ttk.Button(ustc, text="▶", width=3, command=lambda: git(1)).pack(side="left")
        govde = tk.Frame(p, bg=ARKA)
        govde.pack(fill="both", expand=True, padx=px(14), pady=(0, px(14)))
        sol = tk.Text(govde, bg=KART, fg=YAZI, wrap="none", font=("Georgia", 11), padx=px(14), pady=px(12), borderwidth=0, width=10)
        sag = tk.Text(govde, bg=KART, fg=YAZI, wrap="word", font=("Georgia", 12), padx=px(14), pady=px(12), borderwidth=0, width=10)
        sol.pack(side="left", fill="both", expand=True, padx=(0, 6))
        sag.pack(side="left", fill="both", expand=True, padx=(6, 0))
        for tur, renk in TUR_RENK.items():
            sol.tag_configure(tur, foreground=renk, overstrike=(tur != "baslik"))
        sol.tag_configure("tire", background="#5a4a20")
        sag.tag_configure("baslik", foreground=TUR_RENK["baslik"], font=("Georgia", 13, "bold"))

        def git(adim):
            sayfa_no.set(max(1, min(len(kitap.sayfalar), sayfa_no.get() + adim)))
            ciz()

        def ciz():
            n = sayfa_no.get()
            etiket.config(text=f"Sayfa {n} / {len(kitap.sayfalar)}")
            s = kitap.sayfalar[n - 1]
            sol.config(state="normal")
            sol.delete("1.0", "end")
            sol.insert("end", "PDF'TEN ÇIKAN HAM METİN\n\n", ("icindekiler",))
            sol.tag_remove("icindekiler", "1.0", "2.0")
            for t in s.satirlar:
                if t.tur == "govde" and t.metin[-1:] in "-­":
                    sol.insert("end", t.metin[:-1])
                    sol.insert("end", t.metin[-1], ("tire",))
                    sol.insert("end", "\n")
                else:
                    sol.insert("end", t.metin + "\n", (t.tur,) if t.tur in TUR_RENK else ())
            sol.config(state="disabled")
            sag.config(state="normal")
            sag.delete("1.0", "end")
            sag.insert("end", "OKUNACAK TEMİZ METİN\n\n")
            # bu sayfanın geçtiği bölümden, sayfanın ilk gövde satırıyla başlayan yer
            govdeler = [t.metin for t in s.satirlar if t.tur == "govde"]
            bolum = None
            for b in kitap.sonuc.bolumler:
                if b.ilk_sayfa <= n:
                    bolum = b
            if bolum and govdeler:
                tam = "\n\n".join(bolum.paragraflar)
                ipucu = govdeler[0][:25]
                k = tam.find(ipucu)
                if bolum.ilk_sayfa == n:
                    sag.insert("end", bolum.baslik + "\n\n", ("baslik",))
                    k = 0
                sag.insert("end", tam[max(k, 0):max(k, 0) + sum(len(g) for g in govdeler) + 200] + " …")
            sag.config(state="disabled")

        ciz()

    def olay(tur, **b):
        kitap: Kitap = durum["kitap"]
        if tur == "yukleniyor":
            ui(bilgi.config, text="Ses modeli yükleniyor…")
        elif tur == "bolum":
            ui(satir_yaz, b["sira"], durum="üretiliyor…")
            ui(agac.see, str(b["sira"]))
        elif tur == "atlandi":
            ui(satir_yaz, b["sira"], durum="zaten var, atlandı")
        elif tur == "parca":
            sira = b["sira"]
            biten = durum["biten_harf"] + kitap.sonuc.bolumler[sira].harf * b["i"] / b["n"]
            oran = biten / max(1, durum["toplam_harf"])
            gecen = time.perf_counter() - durum["t0"]
            kalan = gecen / oran - gecen if oran > 0.01 else 0
            hiz = b["ses_sn"] / b["uretim_sn"] if b["uretim_sn"] > 0 else 0
            ui(cubuk.config, value=int(oran * 1000))
            ui(satir_yaz, sira, durum=f"%{int(100 * b['i'] / b['n'])}")
            ui(bilgi.config, text=f"geçen {sure_yaz(gecen)} · kalan ≈ {sure_yaz(kalan)} · hız: gerçek zamanın {hiz:.1f} katı")
        elif tur == "bolum_bitti":
            durum["biten_harf"] += kitap.sonuc.bolumler[b["sira"]].harf
            ui(satir_yaz, b["sira"], durum=f"✔ {sure_yaz(b['ses_sn'])}")
        elif tur == "durdu":
            ui(satir_yaz, b["sira"], durum="durduruldu")
        elif tur == "bitti":
            gecen = time.perf_counter() - durum["t0"]
            ui(bitir, f"Bitti: {sure_yaz(b['toplam_ses_sn'])} ses, {sure_yaz(gecen)} sürdü. Dosyalar: {durum['klasor'].name}")

    def bitir(mesaj):
        durum["calisiyor"] = False
        basla_dugme.config(text="Sesli kitabı üret", state="normal")
        sec_dugme.config(state="normal")
        klasor_dugme.config(state="normal")
        bilgi.config(text=mesaj)
        if not durum["dur"]:
            cubuk.config(value=1000)

    def basla():
        if durum["calisiyor"]:
            durum["dur"] = True
            basla_dugme.config(state="disabled")
            return
        kitap: Kitap = durum["kitap"]
        secili = sorted(durum["secili"])
        if not kitap or not secili:
            return
        durum.update(calisiyor=True, dur=False, t0=time.perf_counter(), biten_harf=0,
                     toplam_harf=sum(kitap.sonuc.bolumler[i].harf for i in secili))
        basla_dugme.config(text="Durdur")
        sec_dugme.config(state="disabled")
        cubuk.config(value=0)

        def is_():
            try:
                uret(kitap, durum["klasor"], ses_sec.get(), secili, dipnot_sec.get(), olay, lambda: durum["dur"])
            except Exception as h:  # noqa: BLE001
                ui(bitir, f"✘ Hata: {h}")

        threading.Thread(target=is_, daemon=True).start()

    def klasor_ac():
        import os
        if durum["klasor"] and durum["klasor"].exists():
            os.startfile(durum["klasor"])  # noqa: S606

    sec_dugme.config(command=dosya_sec)
    basla_dugme.config(command=basla)
    onizle_dugme.config(command=onizle)
    klasor_dugme.config(command=klasor_ac)
    kok.protocol("WM_DELETE_WINDOW", lambda: (durum.update(dur=True), kok.destroy()))
    if ilk_dosya:
        kok.after(200, lambda: yukle(ilk_dosya))
    kok.mainloop()


def main() -> None:
    ap = argparse.ArgumentParser(description="PDF / EPUB / TXT → bölüm bölüm Türkçe MP3")
    ap.add_argument("dosya", nargs="?")
    ap.add_argument("--penceresiz", action="store_true")
    ap.add_argument("--yalniz-temizle", action="store_true", help="ses üretme; temiz-metin.txt ve rapor.txt yaz")
    ap.add_argument("--ses", choices=["ema", "antalia"], default="ema")
    ap.add_argument("--dipnot", action="store_true", help="dipnotları bölüm sonunda oku")
    ap.add_argument("--cikti")
    # kayıt / deneme için: pencereyi kendiliğinden sürer (README'de anlatılmaz)
    ap.add_argument("--konum", help="pencere konumu, ör. +4000+100 (ekran dışı)")
    ap.add_argument("--oto-onizle", type=int, metavar="SAYFA", help="açılınca 'Temizliği göster'i şu sayfada aç")
    ap.add_argument("--oto-cevir", type=int, default=0, help="önizlemede kaç sayfa ileri çevrilsin")
    ap.add_argument("--oto-uret", action="store_true", help="açılınca üretimi başlat")
    ap.add_argument("--oto-bekle", type=float, default=1.5)
    ap.add_argument("--oto-tik", type=int, help="şu sıradaki bölümün işaretini kaldırıp geri koy")
    ap.add_argument("--oto-ses2", choices=["ema", "antalia"], help="öbür sesi seçip geri dön")
    ap.add_argument("--buyut", type=float, default=1.0, help="pencereyi büyüt (kayıt için)")
    a = ap.parse_args()
    if not a.penceresiz and not a.yalniz_temizle:
        pencere(a.dosya, {"konum": a.konum, "onizle": a.oto_onizle, "cevir": a.oto_cevir, "uret": a.oto_uret,
                          "bekle": a.oto_bekle, "ses": a.ses if a.oto_uret else None, "tik": a.oto_tik,
                          "ses2": a.oto_ses2, "buyut": a.buyut, "cikti": a.cikti})
        return
    if not a.dosya:
        ap.error("dosya gerekli")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        kitap = dosya_ac(a.dosya)
    except (cikar.MetinYok, ValueError) as h:
        print("✘", h)
        sys.exit(2)
    klasor = Path(a.cikti) if a.cikti else kitap.yol.parent / f"{guvenli_ad(kitap.ad)} - sesli kitap"
    temiz_metin_yaz(kitap, klasor)
    print((klasor / "rapor.txt").read_text(encoding="utf-8"))
    if a.yalniz_temizle:
        return

    def olay(tur, **b):
        if tur == "bolum_bitti":
            print(f"  ✔ {b['dosya']}  ses {b['ses_sn']:.0f} sn, üretim {b['uretim_sn']:.0f} sn")
        elif tur == "bitti":
            print(f"Bitti: ses {sure_yaz(b['toplam_ses_sn'])}, üretim {sure_yaz(b['toplam_uretim_sn'])}")

    uret(kitap, klasor, a.ses, None, a.dipnot, olay)


if __name__ == "__main__":
    main()
