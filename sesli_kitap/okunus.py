"""Yazıyı okunuşa çevirir (sayı, tarih, yüzde, birim, kısaltma) ve ses modeline uygun parçalara böler.

Ses modeli rakam ve kısaltmada tahmin yürütmesin diye çeviri burada, kural ile yapılır: aynı girdi hep aynı çıktıyı verir.
Kısaltma sözlüğü program klasöründeki `okunus.txt` dosyasından okunur (`yazılış = okunuş`); kullanıcı ekleyebilir.
"""
from __future__ import annotations

import re
from pathlib import Path

BIRLER = ["", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz"]
ONLAR = ["", "on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan"]
BINLER = ["", "bin", "milyon", "milyar", "trilyon", "katrilyon"]
AYLAR = ["", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
SIRA_EKI = {
    "sıfır": "sıfırıncı", "bir": "birinci", "iki": "ikinci", "üç": "üçüncü", "dört": "dördüncü", "beş": "beşinci",
    "altı": "altıncı", "yedi": "yedinci", "sekiz": "sekizinci", "dokuz": "dokuzuncu", "on": "onuncu",
    "yirmi": "yirminci", "otuz": "otuzuncu", "kırk": "kırkıncı", "elli": "ellinci", "altmış": "altmışıncı",
    "yetmiş": "yetmişinci", "seksen": "sekseninci", "doksan": "doksanıncı", "yüz": "yüzüncü", "bin": "bininci",
    "milyon": "milyonuncu", "milyar": "milyarıncı", "trilyon": "trilyonuncu", "katrilyon": "katrilyonuncu",
}
BIRIMLER = {
    "kg/m³": "kilogram bölü metreküp", "kg/m3": "kilogram bölü metreküp", "kg/cm²": "kilogram bölü santimetrekare",
    "kg/cm2": "kilogram bölü santimetrekare", "N/mm²": "newton bölü milimetrekare", "N/mm2": "newton bölü milimetrekare",
    "m³/sa": "metreküp bölü saat", "m3/sa": "metreküp bölü saat", "m/s²": "metre bölü saniye kare", "m/s2": "metre bölü saniye kare",
    "dev/dk": "devir bölü dakika", "d/dk": "devir bölü dakika",
    "km/sa": "kilometre bölü saat", "km/h": "kilometre bölü saat", "m/s": "metre bölü saniye",
    "km²": "kilometrekare", "km2": "kilometrekare", "m²": "metrekare", "m2": "metrekare", "m³": "metreküp", "m3": "metreküp",
    "cm²": "santimetrekare", "cm2": "santimetrekare", "mm²": "milimetrekare", "mm2": "milimetrekare",
    "°C": "santigrat derece", "kWh": "kilovatsaat", "kW": "kilovat", "MW": "megavat", "MPa": "megapaskal", "kPa": "kilopaskal",
    "kg": "kilogram", "gr": "gram", "mg": "miligram", "km": "kilometre", "cm": "santimetre", "mm": "milimetre",
    "ml": "mililitre", "lt": "litre", "dk": "dakika", "sn": "saniye", "Hz": "hertz", "GB": "gigabayt", "MB": "megabayt",
    "Nm": "newton metre", "TL": "lira", "₺": "lira", "$": "dolar", "€": "avro", "m": "metre", "g": "gram", "t": "ton", "V": "volt", "W": "vat", "N": "newton",
}
HARF_ADI = {"A": "a", "B": "be", "C": "ce", "Ç": "çe", "D": "de", "E": "e", "F": "fe", "G": "ge", "Ğ": "yumuşak ge", "H": "he",
            "I": "ı", "İ": "i", "J": "je", "K": "ke", "L": "le", "M": "me", "N": "ne", "O": "o", "Ö": "ö", "P": "pe", "R": "re",
            "S": "se", "Ş": "şe", "T": "te", "U": "u", "Ü": "ü", "V": "ve", "Y": "ye", "Z": "ze", "Q": "kü", "W": "çift ve", "X": "iks"}
SIMGE = {"π": "pi", "ρ": "ro", "η": "eta", "σ": "sigma", "τ": "tau", "α": "alfa", "β": "beta", "γ": "gama", "Δ": "delta", "δ": "delta",
         "λ": "lamda", "μ": "mü", "ω": "omega", "Ω": "om", "θ": "teta", "φ": "fi", "√": "karekök", "≈": "yaklaşık", "≤": "küçük eşit",
         "≥": "büyük eşit", "±": "artı eksi", "×": "çarpı", "÷": "bölü", "·": "çarpı", "ꞏ": "çarpı", "∑": "toplam", "∞": "sonsuz",
         "→": "ok", "§": "madde", "@": "et", "½": "yarım", "¼": "çeyrek"}
ROMA = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
ROMA_SONRASI = (
    "Dünya|Murat|Murad|Selim|Mehmet|Mehmed|Ahmet|Ahmed|Mahmut|Mahmud|Abdülhamit|Abdülhamid|Bayezit|Bayezid|Osman|Mustafa|"
    "Süleyman|Meşrutiyet|Bölüm|Kısım|Cilt|Kitap|Perde|Sahne|Dönem|Meclis|Ordu|Kolordu|Henry|Elizabeth|Wilhelm|Napolyon"
)
HARF = "A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû"
EK, BAS = "\ue000", "\ue001"       # geçici işaretler: sayıya bitişik ek, cümle başı
VARSAYILAN_KISALTMA = """
vb. = ve benzeri
vs. = vesaire
vd. = ve diğerleri
bkz. = bakınız
Bkz. = Bakınız
örn. = örneğin
Örn. = Örneğin
yy. = yüzyıl
s. = sayfa
c. = cilt
Dr. = Doktor
Prof. = Profesör
Doç. = Doçent
Av. = Avukat
Müh. = Mühendis
Sn. = Sayın
Yrd. = Yardımcı
Alb. = Albay
Gen. = General
Hz. = Hazreti
M.Ö. = milattan önce
MÖ = milattan önce
M.S. = milattan sonra
MS = milattan sonra
T.C. = Türkiye Cumhuriyeti
TBMM = Türkiye Büyük Millet Meclisi
ABD = A Be De
AB = Avrupa Birliği
TDK = Te De Ka
KDV = Ka De Ve
PDF = Pe De Fe
Cad. = Caddesi
Sok. = Sokağı
Mah. = Mahallesi
No. = numara
no. = numara
Tel. = telefon
Ltd. = limitet
Şti. = şirketi
A.Ş. = anonim şirketi
& = ve
"""


def sayi_oku(n: int) -> str:
    if n == 0:
        return "sıfır"
    if n < 0:
        return "eksi " + sayi_oku(-n)
    parcalar, i = [], 0
    while n and i < len(BINLER):
        n, uc = divmod(n, 1000)
        if uc:
            y, k = divmod(uc, 100)
            o, b = divmod(k, 10)
            soz = []
            if y:
                soz += ([BIRLER[y]] if y > 1 else []) + ["yüz"]
            if o:
                soz.append(ONLAR[o])
            if b:
                soz.append(BIRLER[b])
            if i == 1 and uc == 1:
                soz = []                      # "bir bin" değil "bin"
            parcalar.append(" ".join(soz + ([BINLER[i]] if i else [])))
        i += 1
    return " ".join(reversed(parcalar))


def sira_oku(n: int) -> str:
    sozler = sayi_oku(n).split()
    sozler[-1] = SIRA_EKI.get(sozler[-1], sozler[-1])
    return " ".join(sozler)


def _rakam_dizisi(s: str) -> str:
    """Başında sıfır olan ya da çok uzun diziler (telefon, kod) rakam rakam okunur."""
    if len(s) > 15 or (len(s) > 1 and s[0] == "0"):
        return " ".join(sayi_oku(int(c)) for c in s)
    return sayi_oku(int(s))


def _ondalik(tam: str, kesir: str) -> str:
    sifir = len(kesir) - len(kesir.lstrip("0"))
    kalan = kesir.lstrip("0")
    soz = ["sıfır"] * sifir + ([sayi_oku(int(kalan))] if kalan else [])
    return f"{_rakam_dizisi(tam)} virgül {' '.join(soz)}"


def _roma(s: str) -> int | None:
    toplam, onceki = 0, 0
    for c in reversed(s):
        d = ROMA.get(c)
        if d is None:
            return None
        toplam += -d if d < onceki else d
        onceki = max(onceki, d)
    return toplam if 0 < toplam < 4000 else None


def kisaltma_yukle(yol: str | Path | None = None) -> list[tuple[re.Pattern, str]]:
    metin = VARSAYILAN_KISALTMA
    if yol and Path(yol).exists():
        metin += "\n" + Path(yol).read_text(encoding="utf-8-sig")
    sozluk: dict[str, str] = {}
    for satir in metin.splitlines():
        satir = satir.strip()
        if "=" in satir and not satir.startswith("#"):
            a, b = satir.split("=", 1)
            if a.strip():
                sozluk[a.strip()] = b.strip()
    kurallar = []
    for a in sorted(sozluk, key=len, reverse=True):
        once = rf"(?<![{HARF}\d])" if a[0].isalnum() else ""
        sonra = rf"(?![{HARF}\d])" if a[-1].isalnum() else ""
        kurallar.append((re.compile(once + re.escape(a) + sonra), sozluk[a]))
    return kurallar


def _nokta_kalsin(e: re.Match) -> str:
    """"vb." cümleyi bitiriyorsa (ardından büyük harf ya da metin sonu) nokta yerinde kalır."""
    if e[0] in ("vb.", "vs.", "vd.") and re.match(r"\s*(?:$|[\"'(]*[A-ZÇĞİÖŞÜ])", e.string[e.end():]):
        return "."
    return ""


def okunusa_cevir(metin: str, kisaltmalar: list[tuple[re.Pattern, str]] | None = None) -> str:
    m = metin
    m = m.replace("­", "").replace("…", "...").replace("’", "'").replace("‘", "'")
    m = re.sub(r"[“”«»„]", '"', m)
    m = re.sub(r"(\d)'(?=[a-zçğıöşü])", r"\1" + EK, m)                  # 1923'te → ek bitişik okunur
    m = re.sub(r"(^|[.!?][\"')]*\s+)(?=\d|[IVXLCDM]+\.\s)", r"\1" + BAS, m)  # cümle başındaki sayı büyük harfle
    # harf + rakam kodları harf harf okunur: M12 → "me 12", DN50 → "de ne 50", C25/30 → "ce 25 30"
    m = re.sub(rf"(?<![{HARF}\d])([A-ZÇĞİÖŞÜ]{{1,3}})(?=\d)",
               lambda e: " ".join(HARF_ADI.get(c, c) for c in e[1]) + " ", m)
    m = re.sub(rf"(?<=[{HARF}])(?=\d)", " ", m)
    for kalip, okunus in (kisaltmalar if kisaltmalar is not None else kisaltma_yukle()):
        m = kalip.sub(lambda e, o=okunus: o + _nokta_kalsin(e), m)

    # tarih: 29.10.1923 / 29/10/1923
    def tarih(e):
        g, a, y = int(e[1]), int(e[2]), int(e[3])
        if 1 <= g <= 31 and 1 <= a <= 12:
            return f"{sayi_oku(g)} {AYLAR[a]} {sayi_oku(y)}"
        return e[0]

    m = re.sub(r"(?<!\d)(\d{1,2})[./](\d{1,2})[./](\d{4})(?!\d)", tarih, m)
    # saat: 14:30, "saat 14.30"
    def saat(e):
        s, d = int(e[1]), int(e[2])
        if s < 24 and d < 60:
            return sayi_oku(s) + ("" if d == 0 else " " + ("sıfır " if d < 10 else "") + sayi_oku(d))
        return e[0]

    m = re.sub(r"(?<!\d)(\d{1,2}):(\d{2})(?!\d)", saat, m)
    m = re.sub(r"(?<=[Ss]aat )(\d{1,2})\.(\d{2})(?!\d)", saat, m)
    # binlik nokta: 12.500 → 12500
    m = re.sub(r"(?<![\d.,])\d{1,3}(?:\.\d{3})+(?![\d])", lambda e: e[0].replace(".", ""), m)
    # yüzde
    m = re.sub(r"%\s?(\d+(?:,\d+)?)", r"yüzde \1", m)
    m = re.sub(r"(\d+(?:,\d+)?)\s?%", r"yüzde \1", m)
    # para simgesi başta: $5 → 5 dolar
    m = re.sub(r"([$€₺])\s?(\d+(?:,\d+)?)", r"\2 \1", m)
    # birimler (yalnız sayıdan sonra)
    birim_kalip = "|".join(re.escape(b) for b in sorted(BIRIMLER, key=len, reverse=True))
    m = re.sub(rf"(\d\s?(?:{birim_kalip}))'(?=[a-zçğıöşü])", r"\1" + EK, m)      # 190 Nm'dir → … metredir
    m = re.sub(rf"(\d)\s?({birim_kalip})(?![{HARF}\d])", lambda e: f"{e[1]} {BIRIMLER[e[2]]}", m)
    # kalan bölü işaretleri ve üst simgeler: 25/30 → "25 30", a/b → "a bölü b", x² → "x kare"
    m = re.sub(r"(\d)\s?/\s?(\d)", r"\1 \2", m)
    m = re.sub(rf"(?<=[{HARF}\d])\s?/\s?(?=[{HARF}])", " bölü ", m)
    m = m.replace("²", " kare").replace("³", " küp")
    # çarpı, aralık, işaretler
    m = re.sub(r"(\d)\s?[x×]\s?(\d)", r"\1 çarpı \2", m)
    m = re.sub(r"(\d)\s?[-–—]\s?(\d)", r"\1 ile \2", m)
    m = re.sub(r"(\d)\s?\+\s?(\d)", r"\1 artı \2", m)
    m = re.sub(r"\s=\s", " eşittir ", m)
    m = m.replace("°", " derece ")
    # Roma rakamı + nokta: "II. Mahmut", "XIX. yüzyıl"
    def roma(e):
        d = _roma(e[1])
        return f"{sira_oku(d)} " if d else e[0]

    m = re.sub(rf"(?<![{HARF}])([IVXLCDM]{{2,7}})\.\s+(?=[{HARF}])", roma, m)
    m = re.sub(rf"(?<![{HARF}])([IVX])\.\s+(?=(?:{ROMA_SONRASI}|yüzyıl|asır))", roma, m)
    # sıra sayısı: "3. bölüm", "19'uncu"
    m = re.sub(r"(?<![\d,])(\d{1,4})['\ue000]?(?:inci|ıncı|uncu|üncü|nci|ncı|ncu|ncü)(?![a-zçğıöşü])", lambda e: sira_oku(int(e[1])), m)
    m = re.sub(r"(?<![\d,.])(\d{1,4})\.(?=\s+[a-zçğıöşü])", lambda e: sira_oku(int(e[1])), m)
    # ondalık
    m = re.sub(r"(?<![\d,])(\d+),(\d+)(?![\d,])", lambda e: _ondalik(e[1], e[2]), m)
    # noktalı ondalık (teknik yazım: "8.8 kalite")
    m = re.sub(r"(?<![\d.])(\d+)\.(\d+)(?![\d.])", lambda e: _ondalik(e[1], e[2]).replace("virgül", "nokta"), m)
    # kalan tam sayılar
    m = re.sub(r"\d+", lambda e: _rakam_dizisi(e[0]), m)
    m = m.replace(EK, "")
    m = re.sub(BAS + r"\s*(\w)", lambda e: "İ" if e[1] == "i" else e[1].upper(), m).replace(BAS, "")
    # modeli şaşırtan işaretler
    for simge, soz in SIMGE.items():
        m = m.replace(simge, f" {soz} ")
    m = re.sub(r"[*_#|<>\[\]{}\\^~`]", " ", m)
    # ses modelinin tanımadığı her karakter atılır (yoksa model karakterin kodunu okumaya kalkıyor)
    m = re.sub(rf"[^{HARF}\s.,;:!?'\"()\-–—]", " ", m)
    m = re.sub(r"\s*[–—]\s*", ", ", m)
    m = re.sub(r"^[,\s]+", "", m)
    m = re.sub(r"\s+([,.;:!?])", r"\1", m)
    m = re.sub(r",\s*,", ",", m)
    return re.sub(r"\s+", " ", m).strip()


_CUMLE_SONU = re.compile(rf"(?<=[.!?])[\"')]*\s+(?=[\"'(]*[A-ZÇĞİÖŞÜÂÎÛ\d])")


def cumlelere_bol(metin: str) -> list[str]:
    parcalar = _CUMLE_SONU.split(metin)
    cikti: list[str] = []
    for p in parcalar:
        p = p.strip()
        if not p:
            continue
        # "A. Hamdi" gibi tek harfli kısaltmadan sonra bölünmez
        if cikti and re.search(rf"(?:^|\s)[{HARF}]\.$", cikti[-1]):
            cikti[-1] += " " + p
        else:
            cikti.append(p)
    return cikti


def parcala(metin: str, en_cok: int = 200) -> list[str]:
    """Okunuşa çevrilmiş paragrafı ses modeline verilecek parçalara böler (cümle sınırı öncelikli)."""
    parcalar: list[str] = []
    for cumle in cumlelere_bol(metin):
        if len(cumle) <= en_cok:
            if parcalar and len(parcalar[-1]) + 1 + len(cumle) <= en_cok and len(parcalar[-1]) < 60:
                parcalar[-1] += " " + cumle        # çok kısa cümleyi öncekine ekle
            else:
                parcalar.append(cumle)
            continue
        biriken = ""
        for dilim in re.split(r"(?<=[,;:])\s+", cumle):
            while len(dilim) > en_cok:               # virgülsüz upuzun dilim: boşluktan böl
                kes = dilim.rfind(" ", 0, en_cok)
                kes = kes if kes > 0 else en_cok
                if biriken:
                    parcalar.append(biriken)
                    biriken = ""
                parcalar.append(dilim[:kes])
                dilim = dilim[kes:].strip()
            if biriken and len(biriken) + 1 + len(dilim) > en_cok:
                parcalar.append(biriken)
                biriken = dilim
            else:
                biriken = (biriken + " " + dilim).strip()
        if biriken:
            parcalar.append(biriken)
    return parcalar
