# Sesli Kitap Yap: kurulum (Windows 10 / 11)
# KUR.bat bunu çalıştırır. Yalnız bu klasöre kurar; sistem ayarına dokunmaz.
#   -Dene    : hiçbir şey indirmeden ne yapılacağını gösterir
#   -Sessiz  : hiçbir şey sormaz (Python yoksa kurmadan durur)
param([switch]$Dene, [switch]$Sessiz)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$Kok = Split-Path -Parent $PSScriptRoot
$Venv = Join-Path $Kok ".venv"
$Modeller = Join-Path $Kok "modeller"
$Adim = 0
function Baslik($t) { $script:Adim++; Write-Host ""; Write-Host "[$script:Adim/4] $t" -ForegroundColor Yellow }
function Tamam($t) { Write-Host "   + $t" -ForegroundColor Green }
function Bilgi($t) { Write-Host "   $t" }
function Sor($t) { if ($Sessiz) { Bilgi "(sessiz kip) soru: $t -> hayır"; return $false }; if ($Dene) { Bilgi "(deneme) soru: $t -> evet sayıldı"; return $true }; $c = Read-Host "   $t [E/H]"; return $c -match '^[eEyY]' }

Write-Host "Sesli Kitap Yap · PDF'i internetsiz Türkçe sesli kitaba çevirir · kurulum" -ForegroundColor Cyan
if ($Dene) { Write-Host "DENEME KİPİ: hiçbir şey indirilmeyecek, kurulmayacak." -ForegroundColor Magenta }

# ------------------------------------------------------------------ 1. bilgisayar
Baslik "Bilgisayar denetleniyor"
$os = Get-CimInstance Win32_OperatingSystem
$ram = [math]::Round($os.TotalVisibleMemorySize / 1MB)
$disk = [math]::Round((Get-PSDrive ($Kok.Substring(0, 1))).Free / 1GB)
Bilgi "Bellek: $ram GB · bu diskte boş yer: $disk GB"
if ($disk -lt 3) { Write-Host "   ! En az 3 GB boş yer gerekiyor." -ForegroundColor Red; if (-not $Dene) { exit 1 } }
Tamam "uygun (ekran kartı gerekmez)"

# ------------------------------------------------------------------ 2. Python
Baslik "Python aranıyor (3.11 – 3.14)"
$Py = $null
foreach ($s in "3.12", "3.13", "3.11", "3.14") {
    try { $y = & py "-$s" -c "import sys;print(sys.executable)" 2>$null; if ($LASTEXITCODE -eq 0 -and $y) { $Py = $y.Trim(); break } } catch {}
}
if (-not $Py) {
    try { $y = & python -c "import sys;print(sys.executable) if (3,11)<=sys.version_info[:2]<=(3,14) else None" 2>$null; if ($y -and $y.Trim() -ne "None") { $Py = $y.Trim() } } catch {}
}
if (-not $Py) {
    Bilgi "Python bulunamadı."
    if (Sor "Python 3.12 senin hesabına kurulsun mu? (winget, python.org'un resmi paketi, ~30 MB)") {
        if (-not $Dene) {
            winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
            $Py = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"
        }
    } else { Write-Host "Python olmadan kurulum sürmez. python.org'dan 3.12 kurup yeniden çalıştır." -ForegroundColor Red; exit 1 }
}
Tamam "Python bulundu"

# ------------------------------------------------------------------ 3. paketler
Baslik "Python ortamı ve paketler (torch işlemci sürümü dahil, ~1 GB)"
if ($Dene) { Bilgi "(deneme) .venv kurulacak; requirements.txt paketleri yüklenecek" }
else {
    if (-not (Test-Path (Join-Path $Venv "Scripts\python.exe"))) { & $Py -m venv $Venv }
    $VPy = Join-Path $Venv "Scripts\python.exe"
    Bilgi "pip güncelleniyor…"
    & $VPy -m pip install --upgrade pip --quiet
    Bilgi "torch indiriliyor (en uzun adım; birkaç dakika sürebilir)…"
    & $VPy -m pip install torch --index-url https://download.pytorch.org/whl/cpu --quiet
    Bilgi "öteki paketler indiriliyor…"
    & $VPy -m pip install -r (Join-Path $Kok "requirements.txt") --quiet
    if ($LASTEXITCODE -ne 0) { Write-Host "Paketler kurulamadı. İnternet bağlantını kontrol edip yeniden dene." -ForegroundColor Red; exit 1 }
}
Tamam "paketler hazır"

# ------------------------------------------------------------------ 4. ses modelleri
Baslik "Türkçe ses modelleri (iki ses, toplam ~70 MB)"
$Dosyalar = @(
    @("ema-lightning", "canberkkkkkk/ema-lightning", @("config.json", "ema.pt", "decoder.pt")),
    @("antalia-mini", "cloud0day3/antalia-mini", @("config.json", "acoustic.safetensors", "vocoder.safetensors", "LICENSE", "NOTICE"))
)
foreach ($d in $Dosyalar) {
    $hedef = Join-Path $Modeller $d[0]
    if (-not $Dene) { New-Item -ItemType Directory -Force $hedef | Out-Null }
    foreach ($f in $d[2]) {
        $yol = Join-Path $hedef $f
        if (Test-Path $yol) { continue }
        $url = "https://huggingface.co/$($d[1])/resolve/main/$f"
        if ($Dene) { Bilgi "(deneme) indirilecek: $url" } else { Bilgi "indiriliyor: $($d[0])/$f"; Invoke-WebRequest $url -OutFile $yol -UseBasicParsing }
    }
}
Tamam "ses modelleri hazır (Apache-2.0)"

Write-Host ""
Write-Host "KURULUM BİTTİ." -ForegroundColor Green
Write-Host "Kullanım: PDF, EPUB ya da TXT dosyasını SESLI-KITAP.bat simgesinin üstüne sürükle-bırak."
Write-Host "Bundan sonra internet gerekmez."
