# Sesli Kitap Yap

PDF, EPUB ya da TXT dosyasını bölüm bölüm **Türkçe MP3**'e çevirir. Kurulumdan sonra **internet gerekmez**, ücretsizdir,
ekran kartı istemez. Dosyaların bilgisayarından dışarı çıkmaz.

> Yalnız hakkına sahip olduğun metinlerle kullan: telif süresi dolmuş kitaplar, kendi ders notun, kendi belgen.
> Satılan bir kitabı sesli kitaba çevirip paylaşmak telif ihlalidir.

## Kurulum (bir kez)

1. Bu klasörü indir, bir yere çıkar.
2. `KUR.bat` dosyasına çift tıkla. Python yoksa sorar ve kurar; paketleri (~1 GB) ve iki Türkçe ses modelini (~70 MB) indirir.
3. Bitti. Hiçbir şey indirmeden ne yapacağını görmek için: `KUR.bat -Dene`.

## Kullanım

Kitap dosyasını `SESLI-KITAP.bat` simgesinin üstüne **sürükle-bırak** (ya da çift tıklayıp "Dosya seç" de).

1. Program dosyayı okur, temizler ve bulduğu bölümleri listeler. İstemediğin bölümün ✔ işaretine tıklayıp kaldır.
2. "Temizliği göster": hangi satırların atıldığını sayfa sayfa, renkli gösterir.
3. Sesi seç: **Doğal** (kadın ses) ya da **Hızlı** (erkek ses).
4. "Sesli kitabı üret". Yarıda durdurursan kaldığı bölümden sürer.

Çıktı, kitabın yanındaki `<kitap adı> - sesli kitap` klasörüdür:

    01 - Bölüm adı.mp3, 02 - …      bölüm başlıklı ses dosyaları (telefona kopyala, dinle)
    temiz-metin.txt                  okunan metin
    rapor.txt                        neler temizlendi, elle bakılacak yerler

## PDF'ten neleri temizler?

| Sorun | Ne yapar |
|---|---|
| Üst / alt bilgi (her sayfada yinelenen kitap ve bölüm adı) | siler |
| Sayfa numarası | siler |
| Dipnot | metinden ayırır; istersen bölüm sonunda okur |
| Satır sonu tiresi (`mühen-` / `dislik`) | birleştirir: `mühendislik` |
| İçindekiler satırları (`Giriş ........ 5`) | atlar |
| Sayı, tarih, yüzde, birim, kısaltma | okunuşa çevirir: `29.10.1923` → "yirmi dokuz Ekim bin dokuz yüz yirmi üç", `%3,5` → "yüzde üç virgül beş", `vb.` → "ve benzeri" |

Bir sözcüğü yanlış okuyorsa `okunus.txt` dosyasına `yazılış = okunuş` satırı ekle.

## Yapamadıkları (dürüst sınırlar)

- **Taranmış PDF** (sayfaları fotoğraf olan): içinde yazı yoktur, program uyarıp durur.
- **Şiir, formül, tablo:** düz yazı gibi okur; anlamlı çıkmaz.
- **İki sütunlu, karmaşık dizgi:** satır sırası karışabilir.
- Tek ses, tek ton: diyalogda kişiler ayrılmaz. Yabancı adlar Türkçe gibi okunur (`okunus.txt` ile düzelt).
- Dipnot ayırma her PDF'te tutmaz; şüpheli yerler `rapor.txt` içinde.

## İçindekiler ve lisanslar

- Program: MIT (`LICENSE`).
- Ses modelleri: EMA Lightning ve Antalia-2 Mini, ikisi de Apache-2.0; `KUR.bat` yayıncılarının sayfasından indirir.
- Paketler: PyTorch (BSD), NumPy (BSD), pypdf (BSD), lameenc (LGPL; MP3 yazımı, ayrı ffmpeg gerekmez).

## Komut satırı (isteğe bağlı)

    .venv\Scripts\python -m sesli_kitap.uygulama kitap.pdf --penceresiz --ses ema
    .venv\Scripts\python -m sesli_kitap.uygulama kitap.pdf --yalniz-temizle
