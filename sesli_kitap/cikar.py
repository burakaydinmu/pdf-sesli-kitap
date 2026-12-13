"""Dosyadan metin çıkarma: PDF (pypdf), EPUB ve TXT (yalnız Python'un kendi kitaplığı).

PDF için her sayfa, konumu ve puntosu bilinen satırlar olarak döner; temizlik `temizle.py` içinde yapılır.
EPUB / TXT zaten düz metindir: doğrudan (başlık, paragraflar) blokları döner.
"""
from __future__ import annotations

import math
import re
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree as ET


@dataclass
class Satir:
    metin: str
    x: float          # sol kenar (punto)
    y: float          # sayfanın ÜSTÜNDEN uzaklık (punto)
    punto: float
    x2: float = 0.0   # tahmini sağ kenar
    tur: str = "govde"   # govde | ustbilgi | sayfano | dipnot | baslik | icindekiler | bos


@dataclass
class Sayfa:
    no: int
    genislik: float
    yukseklik: float
    satirlar: list[Satir] = field(default_factory=list)
    ust_simge: int = 0       # silinen dipnot işareti sayısı


DUZELT = {";": ";", "­": "-", "‐": "-", "‑": "-", "−": "-",
          "ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl"}


class MetinYok(Exception):
    """PDF'te seçilebilir metin yok (büyük olasılıkla taranmış sayfa resmi)."""


def pdf_oku(yol: str | Path, ilerleme=None) -> tuple[list[Sayfa], list[tuple[str, int]]]:
    """PDF → sayfalar ve (varsa) yer imleri [(başlık, sayfa no)]."""
    from pypdf import PdfReader

    okur = PdfReader(str(yol))
    if okur.is_encrypted:
        try:
            okur.decrypt("")
        except Exception as h:  # noqa: BLE001
            raise MetinYok("PDF şifreli; açılamadı.") from h
    sayfalar: list[Sayfa] = []
    toplam_harf = 0
    for i, s in enumerate(okur.pages):
        kutu = s.mediabox
        gen, yuk = float(kutu.width), float(kutu.height)
        parcalar: list[tuple[str, float, float, float]] = []

        def ziyaret(metin, cm, tm, _font, punto, parcalar=parcalar, yuk=yuk):
            if not metin or not metin.strip():
                return
            x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
            y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            olcek = math.hypot(tm[2], tm[3]) * math.hypot(cm[2], cm[3]) or 1.0
            p = abs(float(punto or 0) * olcek) or 10.0
            for k, dilim in enumerate(metin.split("\n")):
                if dilim.strip():
                    # aynı işlemde alt satıra geçildiyse konum kesin değil: satır aralığı kadar aşağı say
                    parcalar.append((dilim, float(x), yuk - float(y) + k * p * 1.2, p))

        try:
            s.extract_text(visitor_text=ziyaret)
        except Exception:  # noqa: BLE001  (bozuk sayfa: boş geç, raporda görünür)
            parcalar.clear()
        sayfa = Sayfa(i + 1, gen, yuk, _satirla(parcalar))
        toplam_harf += sum(len(t.metin) for t in sayfa.satirlar)
        sayfalar.append(sayfa)
        if ilerleme:
            ilerleme(i + 1, len(okur.pages))
    if sayfalar and toplam_harf < 20 * len(sayfalar):
        raise MetinYok(
            "Bu PDF'te seçilebilir metin yok (sayfalar resim olarak taranmış). "
            "Bu program resimden yazı okuyamaz."
        )
    return sayfalar, _yer_imleri(okur)


def _yer_imleri(okur) -> list[tuple[str, int]]:
    cikti: list[tuple[str, int]] = []

    def gez(dugumler):
        for d in dugumler:
            if isinstance(d, list):
                continue          # yalnız en üst düzey başlıklar
            try:
                cikti.append((str(d.title).strip(), okur.get_destination_page_number(d) + 1))
            except Exception:  # noqa: BLE001
                pass

    try:
        gez(okur.outline)
    except Exception:  # noqa: BLE001
        pass
    return cikti


def _satirla(parcalar: list[tuple[str, float, float, float]]) -> list[Satir]:
    """Metin parçalarını taban çizgisine göre satırlara toplar."""
    if not parcalar:
        return []
    parcalar = sorted(parcalar, key=lambda p: (round(p[2], 1), p[1]))
    satirlar: list[list[tuple[str, float, float, float]]] = []
    for p in parcalar:
        son = satirlar[-1] if satirlar else None
        if son and abs(son[-1][2] - p[2]) <= 0.3 * max(son[-1][3], p[3]):
            son.append(p)
        else:
            satirlar.append([p])
    cikti = []
    for s in satirlar:
        s.sort(key=lambda p: p[1])
        metin = ""
        for d in s:
            ek = d[0]
            if metin and not metin.endswith(" ") and not ek.startswith(" "):
                # pypdf sözcük arası boşluğu çoğu zaman kendi koyar; koymadıysa parça sınırı boşluk sayılır
                metin += " "
            metin += ek
        metin = re.sub(r"[ \t ]+", " ", metin).strip()
        for eski, yeni in DUZELT.items():      # yazı tipinden gelen ikiz karakterler
            metin = metin.replace(eski, yeni)
        if not metin:
            continue
        punto = max(s, key=lambda p: len(p[0]))[3]
        x = s[0][1]
        cikti.append(Satir(metin, x, s[0][2], punto, x + len(metin) * punto * 0.5))
    return cikti


# ---------------------------------------------------------------- EPUB / TXT
class _Html(HTMLParser):
    BLOK = {"p", "div", "li", "blockquote", "h1", "h2", "h3", "h4", "h5", "h6", "br", "tr"}
    ATLA = {"sup", "script", "style", "aside", "nav", "head"}

    def __init__(self):
        super().__init__()
        self.bloklar: list[tuple[str, str]] = []
        self._metin: list[str] = []
        self._tur = "p"
        self._atla = 0

    def _kapat(self):
        m = re.sub(r"\s+", " ", "".join(self._metin)).strip()
        if m:
            self.bloklar.append((self._tur, m))
        self._metin = []

    def handle_starttag(self, tag, attrs):
        if tag in self.ATLA:
            self._atla += 1
        if tag in self.BLOK:
            self._kapat()
            self._tur = "h" if tag in ("h1", "h2", "h3") else "p"

    def handle_endtag(self, tag):
        if tag in self.ATLA and self._atla:
            self._atla -= 1
        if tag in self.BLOK:
            self._kapat()
            self._tur = "p"

    def handle_data(self, data):
        if not self._atla:
            self._metin.append(data)


def epub_oku(yol: str | Path) -> list[tuple[str, str]]:
    """EPUB → [("h" | "p", metin)] okuma sırasıyla."""
    ad = {"c": "urn:oasis:names:tc:opendocument:xmlns:container", "o": "http://www.idpf.org/2007/opf"}
    bloklar: list[tuple[str, str]] = []
    with zipfile.ZipFile(yol) as z:
        kap = ET.fromstring(z.read("META-INF/container.xml"))
        opf_yol = kap.find(".//c:rootfile", ad).attrib["full-path"]
        opf = ET.fromstring(z.read(opf_yol))
        kok = opf_yol.rsplit("/", 1)[0] + "/" if "/" in opf_yol else ""
        kalemler = {k.attrib["id"]: k.attrib["href"] for k in opf.findall(".//o:manifest/o:item", ad)}
        for sira in opf.findall(".//o:spine/o:itemref", ad):
            href = kalemler.get(sira.attrib.get("idref", ""))
            if not href:
                continue
            try:
                ham = z.read(kok + href.split("#")[0]).decode("utf-8", "replace")
            except KeyError:
                continue
            ayik = _Html()
            ayik.feed(ham)
            ayik.close()
            ayik._kapat()
            bloklar += ayik.bloklar
    return bloklar


def txt_oku(yol: str | Path) -> list[tuple[str, str]]:
    ham = Path(yol).read_bytes()
    for kod in ("utf-8-sig", "cp1254"):
        try:
            metin = ham.decode(kod)
            break
        except UnicodeDecodeError:
            continue
    else:
        metin = ham.decode("utf-8", "replace")
    bloklar = []
    for par in re.split(r"\n\s*\n", metin.replace("\r", "")):
        par = re.sub(r"\s+", " ", par).strip()
        if not par:
            continue
        if par.startswith("#"):
            bloklar.append(("h", par.lstrip("# ").strip()))
        else:
            bloklar.append(("p", par))
    return bloklar
