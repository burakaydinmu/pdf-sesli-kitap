"""PDF satırlarını temiz, bölümlere ayrılmış metne çevirir.

Kurallar (hepsi sayılır; `Sonuc.sayac` içinde):
  1. üst / alt bilgi: sayfaların üst ve alt şeridinde yinelenen satırlar
  2. sayfa numarası
  3. dipnot bloğu (sayfa altı, küçük punto) ve metindeki dipnot işaretleri
  4. satır sonu tiresi: "mühen-" + "dislik" → "mühendislik"
  5. satırları paragrafa birleştirme
  6. içindekiler satırları ("Başlık ........ 12")
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from .cikar import Satir, Sayfa

KUCUK = "abcçdefgğhıijklmnoöprsştuüvyzâîûqwx"
SAYFA_NO = re.compile(r"^(?:[-–—·•\s]*)(?:sayfa\s*)?(\d{1,4}|[ivxlc]{1,7})(?:[-–—·•\s]*)$", re.I)
ICINDEKILER = re.compile(r"(?:\.\s?){4,}\s*\d{1,4}\s*$")
DIPNOT_BASI = re.compile(r"^\s*(?:\(?\d{1,3}\)?[.)]?|\*{1,3}|[¹²³⁴⁵⁶⁷⁸⁹⁰]+)\s*\S")
BOLUM_SOZU = re.compile(r"^(?:BÖLÜM|Bölüm|KISIM|Kısım|BİRİNCİ|İKİNCİ|ÜÇÜNCÜ|DÖRDÜNCÜ|BEŞİNCİ)\b|^\d{1,2}\.\s+\S.{0,60}$")
UST_SIMGE = re.compile(r"^\(?[\d*]{1,3}\)?$")


@dataclass
class Bolum:
    baslik: str
    paragraflar: list[str] = field(default_factory=list)
    dipnotlar: list[str] = field(default_factory=list)
    ilk_sayfa: int = 0

    @property
    def harf(self) -> int:
        return sum(len(p) for p in self.paragraflar)

    @property
    def kelime(self) -> int:
        return sum(len(p.split()) for p in self.paragraflar)


@dataclass
class Sonuc:
    bolumler: list[Bolum]
    sayac: Counter
    supheli: list[str]
    govde_punto: float = 0.0


def _anahtar(metin: str) -> str:
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", metin.strip().lower()))


def _govde_punto(sayfalar: list[Sayfa]) -> float:
    say: Counter = Counter()
    for s in sayfalar:
        for t in s.satirlar:
            say[round(t.punto * 2) / 2] += len(t.metin)
    return say.most_common(1)[0][0] if say else 10.0


def _ust_simgeleri_ayikla(sayfa: Sayfa, govde: float, sayac: Counter) -> None:
    """Satırın biraz üstünde duran küçük rakam / yıldız = dipnot işareti; silinir."""
    kalan: list[Satir] = []
    for t in sayfa.satirlar:
        if UST_SIMGE.match(t.metin) and t.punto < 0.85 * govde:
            ev = [
                o for o in sayfa.satirlar
                if o is not t and 0 < o.y - t.y <= 0.8 * o.punto and o.x - 2 <= t.x <= o.x2 + 3 * o.punto
                and o.punto > t.punto * 1.1
            ]
            if ev:
                sayfa.ust_simge += 1
                sayac["dipnot işareti"] += 1
                continue
        kalan.append(t)
    sayfa.satirlar = kalan
    # satır içinde kalmış (aynı taban çizgisinde) işaretler: "kaşağı 1 ile" ayırt edilemez, dokunulmaz


def isaretle(sayfalar: list[Sayfa]) -> tuple[Counter, list[str], float]:
    """Her satırın türünü belirler (yerinde değiştirir)."""
    sayac: Counter = Counter()
    supheli: list[str] = []
    govde = _govde_punto(sayfalar)
    for s in sayfalar:
        _ust_simgeleri_ayikla(s, govde, sayac)
        s.satirlar.sort(key=lambda t: (t.y, t.x))

    # 1–2: şeritlerde yinelenen satırlar ve sayfa numaraları
    yinelenen: Counter = Counter()
    for s in sayfalar:
        gorulen = set()
        for t in _serit(s):
            gorulen.add(_anahtar(t.metin))
        yinelenen.update(gorulen)
    esik = 3 if len(sayfalar) >= 6 else 2
    for s in sayfalar:
        for t in _serit(s):
            if SAYFA_NO.match(t.metin):
                t.tur = "sayfano"
                sayac["sayfa numarası"] += 1
            elif yinelenen[_anahtar(t.metin)] >= esik and len(t.metin) < 90:
                t.tur = "ustbilgi"
                sayac["üst / alt bilgi satırı"] += 1

    # yinelenmeyen üst bilgi (ör. yalnız bir sayfada görünen bölüm adı): üst şeritte, gövdeden farklı puntoda,
    # altındaki satırdan belirgin boşlukla ayrılmış tek satır; ya da belgedeki bir başlığın aynısı
    basliklar = {_anahtar(t.metin) for s in sayfalar for t in s.satirlar if t.punto >= 1.18 * govde}
    for s in sayfalar:
        sirali = sorted(s.satirlar, key=lambda t: t.y)
        if len(sirali) < 2:
            continue
        araliklar = sorted(b.y - a.y for a, b in zip(sirali, sirali[1:]) if b.y - a.y > 1)
        orta = araliklar[len(araliklar) // 2] if len(araliklar) >= 5 else govde * 1.4
        ilk, ikinci = sirali[0], sirali[1]
        if ilk.tur == "govde" and ilk.y < 0.14 * s.yukseklik and len(ilk.metin) < 90 and ilk.punto < 1.18 * govde:
            ayrik = ikinci.y - ilk.y >= 1.5 * orta
            if (ayrik and abs(ilk.punto - govde) >= 0.5) or (ayrik and _anahtar(ilk.metin) in basliklar):
                ilk.tur = "ustbilgi"
                sayac["üst / alt bilgi satırı"] += 1

    for s in sayfalar:
        govdeler = [t for t in s.satirlar if t.tur == "govde"]
        # 6: içindekiler
        for t in govdeler:
            if ICINDEKILER.search(t.metin):
                t.tur = "icindekiler"
                sayac["içindekiler satırı"] += 1
        govdeler = [t for t in govdeler if t.tur == "govde"]
        # 3: dipnot bloğu: sayfanın altından yukarı doğru kesintisiz küçük puntolu satırlar
        blok: list[Satir] = []
        for t in reversed(govdeler):
            if t.punto <= 0.92 * govde:
                blok.append(t)
            else:
                break
        blok.reverse()
        if blok:
            # blok bir dipnot işaretiyle başlamalı; değilse baştaki satırlar gövdedir
            while blok and not DIPNOT_BASI.match(blok[0].metin) and not s.ust_simge:
                blok.pop(0)
            # işaretle başlamayan blok ancak sayfanın alt yarısındaysa dipnot sayılır
            if blok and not DIPNOT_BASI.match(blok[0].metin) and blok[0].y < 0.45 * s.yukseklik:
                blok = []
            if blok and (DIPNOT_BASI.match(blok[0].metin) or s.ust_simge):
                for t in blok:
                    t.tur = "dipnot"
                sayac["dipnot satırı"] += len(blok)
                sayac["dipnot"] += sum(1 for t in blok if DIPNOT_BASI.match(t.metin)) or 1
        kucukler = [t for t in govdeler if t.tur == "govde" and t.punto <= 0.92 * govde and len(t.metin) > 25]
        if kucukler and not blok:
            supheli.append(f"Sayfa {s.no}: küçük puntolu {len(kucukler)} satır gövdede bırakıldı (dipnot ya da resim altı olabilir).")
        # başlıklar
        for t in s.satirlar:
            if t.tur != "govde":
                continue
            if t.punto >= 1.18 * govde and len(t.metin) < 120:
                t.tur = "baslik"
    return sayac, supheli, govde


def _serit(s: Sayfa) -> list[Satir]:
    """Sayfanın üst ve alt şeridindeki (en çok ikişer) satır."""
    if not s.satirlar:
        return []
    sirali = sorted(s.satirlar, key=lambda t: t.y)
    ust = [t for t in sirali[:2] if t.y < 0.14 * s.yukseklik]
    alt = [t for t in sirali[-2:] if t.y > 0.86 * s.yukseklik]
    return ust + [t for t in alt if t not in ust]


def _tire_birlestir(once: str, sonra: str, sayac: Counter) -> str:
    """İki satırı birleştirir; satır sonu tiresini kaldırır."""
    if not once:
        return sonra
    if once[-1] in "-­‐‑" and len(once) >= 2 and sonra:
        govde = once[:-1]
        if sonra[0] in KUCUK and govde[-1].isalpha() and not govde[-1].isupper():
            sayac["satır sonu tiresi"] += 1
            return govde + sonra
        return once + sonra          # "Türkçe-" + "İngilizce": gerçek tire, kalır
    return once + " " + sonra


def paragrafla(sayfalar: list[Sayfa], govde: float, sayac: Counter, yer_imleri=None) -> list[Bolum]:
    bolumler: list[Bolum] = [Bolum("Giriş", ilk_sayfa=1)]
    par = ""
    onceki: Satir | None = None
    onceki_sayfa = 0

    def par_kapat():
        nonlocal par
        m = re.sub(r"\s+", " ", par).strip()
        m = re.sub(r"(?<=\w) +(?=[,.;:!?])", "", m)      # silinen dipnot işaretinden kalan boşluk
        if m:
            bolumler[-1].paragraflar.append(m)
        par = ""

    for s in sayfalar:
        govdeler = [t for t in s.satirlar if t.tur == "govde"]
        sol = min((t.x for t in govdeler), default=0.0)
        araliklar = sorted(b.y - a.y for a, b in zip(govdeler, govdeler[1:]) if b.y > a.y)
        aralik = araliklar[len(araliklar) // 2] if araliklar else govde * 1.3
        sag = max((t.x2 for t in govdeler), default=0.0)
        baslik_biriken: list[str] = []
        for t in s.satirlar:
            if t.tur == "baslik":
                par_kapat()
                baslik_biriken.append(t.metin)
                onceki = None
                continue
            if t.tur == "dipnot":
                bolumler[-1].dipnotlar.append(t.metin)
                continue
            if t.tur != "govde":
                continue
            if baslik_biriken:
                bolumler.append(Bolum(" ".join(baslik_biriken), ilk_sayfa=s.no))
                baslik_biriken = []
            yeni = False
            if onceki is None:
                yeni = True
            elif t.x - sol > 0.8 * govde:                       # ilk satır girintisi
                yeni = True
            elif onceki_sayfa == s.no and t.y - onceki.y > 1.6 * aralik:   # boş satır
                yeni = True
            elif onceki.metin[-1:] in ".!?:…”\"" and onceki.x2 < sag - 6 * govde and onceki_sayfa == s.no:
                yeni = True                                      # önceki satır kısa bitti
            if yeni:
                par_kapat()
                par = t.metin
            else:
                par = _tire_birlestir(par, t.metin, sayac)
            sayac["birleştirilen satır"] += 0 if yeni else 1
            onceki, onceki_sayfa = t, s.no
        if baslik_biriken:           # sayfada yalnız başlık var (kapak, ara sayfa)
            bolumler.append(Bolum(" ".join(baslik_biriken), ilk_sayfa=s.no))
    par_kapat()

    # gövdesiz başlıkları ele; hiç başlık yoksa yer imlerine ya da eşit parçalara düş
    dolu = [b for b in bolumler if b.harf >= 200]
    bos = [b for b in bolumler if b.harf < 200 and b.baslik != "Giriş"]
    sayac["gövdesiz başlık (atlandı)"] += len(bos)
    if len(dolu) <= 1:
        tum = [p for b in bolumler for p in b.paragraflar]
        dip = [d for b in bolumler for d in b.dipnotlar]
        dolu = _esit_bol(tum)
        if dolu:
            dolu[-1].dipnotlar = dip
    return dolu


def _esit_bol(paragraflar: list[str], hedef_harf: int = 13000) -> list[Bolum]:
    """Başlık bulunamadıysa ~15 dakikalık parçalar."""
    bolumler: list[Bolum] = []
    for p in paragraflar:
        if not bolumler or bolumler[-1].harf >= hedef_harf:
            bolumler.append(Bolum(f"Parça {len(bolumler) + 1}"))
        bolumler[-1].paragraflar.append(p)
    return bolumler


def pdf_temizle(sayfalar: list[Sayfa], yer_imleri=None) -> Sonuc:
    sayac, supheli, govde = isaretle(sayfalar)
    bolumler = paragrafla(sayfalar, govde, sayac, yer_imleri)
    sayac["sayfa"] = len(sayfalar)
    return Sonuc(bolumler, sayac, supheli, govde)


def ham_metin(sayfalar: list[Sayfa]) -> str:
    """Hiç temizlenmemiş metin: satırlar sırayla, olduğu gibi ("önce" kıyası için)."""
    return "\n".join(t.metin for s in sayfalar for t in sorted(s.satirlar, key=lambda t: (t.y, t.x)))


def bloklardan(bloklar: list[tuple[str, str]]) -> Sonuc:
    """EPUB / TXT blokları → bölümler (temizlik gerekmez)."""
    bolumler = [Bolum("Giriş")]
    for tur, metin in bloklar:
        if tur == "h":
            bolumler.append(Bolum(metin))
        else:
            bolumler[-1].paragraflar.append(metin)
    dolu = [b for b in bolumler if b.harf >= 200]
    if len(dolu) <= 1:
        dolu = _esit_bol([p for b in bolumler for p in b.paragraflar])
    return Sonuc(dolu, Counter(), [])
