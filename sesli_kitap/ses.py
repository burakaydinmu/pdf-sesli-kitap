"""Ses üretimi (EMA Lightning / Antalia-2 Mini, yalnız işlemci) ve MP3 yazımı (lameenc)."""
from __future__ import annotations

import os
import shutil
import subprocess
import time
import wave
from pathlib import Path

import numpy as np

KOK = Path(__file__).resolve().parent.parent
MODELLER = Path(os.environ.get("SESLI_KITAP_MODELLER", KOK / "modeller"))
SESLER = {"ema": "Doğal (kadın ses)", "antalia": "Hızlı (erkek ses)"}
ORNEK = 48000


def ffmpeg_bul() -> str | None:
    ortam = os.environ.get("SESLI_KITAP_FFMPEG")
    if ortam and Path(ortam).exists():
        return ortam
    return shutil.which("ffmpeg")


class Motor:
    def __init__(self, ad: str = "ema", izlek: int | None = None):
        import torch

        izlek = izlek or max(1, min(6, (os.cpu_count() or 4) // 2))
        torch.set_num_threads(izlek)
        self.torch, self.ad, self.izlek = torch, ad, izlek
        if ad == "antalia":
            from antalia_mini import Antalia
            self.tts = Antalia(str(MODELLER / "antalia-mini"), device="cpu")
            self.sr = int(self.tts.sample_rate)
        elif ad == "ema":
            from ema_lightning.api import EMA
            from ema_lightning.decoder import load_decoder
            from ema_lightning.frontend import Frontend
            from ema_lightning.model import load_acoustic
            k = MODELLER / "ema-lightning"
            m = load_acoustic(str(k / "ema.pt"), "cpu")
            self.tts = EMA._from_parts(m, load_decoder(str(k / "decoder.pt"), "cpu"), Frontend(m.vocab), "cpu")
            self.tts._batch_size = 1
            self.sr = ORNEK
        else:
            raise ValueError("ses: ema ya da antalia")
        self.soyle("Hazırım.")        # ilk çağrı yavaştır: ısıt

    def soyle(self, metin: str) -> np.ndarray:
        with self.torch.inference_mode():
            if self.ad == "antalia":
                s = self.tts.say(metin, seed=0)
            else:
                s = self.tts.say(metin, seed=1234, sample_rate=self.sr)
        return np.asarray(s.audio if hasattr(s, "audio") else s, dtype=np.float32).reshape(-1)


def sessizlik(sn: float, sr: int) -> np.ndarray:
    return np.zeros(int(sn * sr), dtype=np.float32)


def _pcm(ses: np.ndarray) -> bytes:
    return (np.clip(ses, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()


ID3 = {"title": "TIT2", "album": "TALB", "track": "TRCK", "genre": "TCON", "artist": "TPE1"}


def id3(etiket: dict[str, str]) -> bytes:
    """ID3v2.3 etiketi (başlık, albüm, sıra); ek paket gerektirmez."""
    govde = b""
    for k, v in etiket.items():
        if k in ID3 and v:
            veri = bytes([1]) + v.encode("utf-16")
            govde += ID3[k].encode() + len(veri).to_bytes(4, "big") + bytes(2) + veri
    n = len(govde)
    boy = bytes([(n >> 21) & 127, (n >> 14) & 127, (n >> 7) & 127, n & 127])
    return b"ID3" + bytes([3, 0, 0]) + boy + govde


class Yazici:
    """Sesi parça parça diske yazar: lameenc ile MP3 (yoksa ffmpeg ile MP3, o da yoksa WAV)."""

    def __init__(self, hedef: Path, sr: int, etiket: dict[str, str] | None = None, kbit: int = 64):
        self.sr, self.ornek = sr, 0
        self.lame = self.surec = self.wav = self.dosya = None
        try:
            import lameenc
            self.lame = lameenc.Encoder()
            self.lame.set_bit_rate(kbit)
            self.lame.set_in_sample_rate(sr)
            self.lame.set_channels(1)
            self.lame.set_quality(2)
        except ImportError:
            pass
        self.ffmpeg = None if self.lame else ffmpeg_bul()
        self.son = hedef.with_suffix(".mp3" if (self.lame or self.ffmpeg) else ".wav")
        self.gecici = self.son.with_name(self.son.stem + ".yarim" + self.son.suffix)
        if self.lame:
            self.dosya = open(self.gecici, "wb")
            self.dosya.write(id3(etiket or {}))
        elif self.ffmpeg:
            komut = [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "s16le", "-ar", str(sr), "-ac", "1",
                     "-i", "pipe:0", "-c:a", "libmp3lame", "-b:a", f"{kbit}k", "-ar", "44100", "-id3v2_version", "3"]
            for k, v in (etiket or {}).items():
                komut += ["-metadata", f"{k}={v}"]
            komut += ["-f", "mp3", str(self.gecici)]
            self.surec = subprocess.Popen(komut, stdin=subprocess.PIPE,
                                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        else:
            self.wav = wave.open(str(self.gecici), "wb")
            self.wav.setnchannels(1)
            self.wav.setsampwidth(2)
            self.wav.setframerate(sr)

    def yaz(self, ses: np.ndarray) -> None:
        self.ornek += len(ses)
        if self.lame:
            self.dosya.write(bytes(self.lame.encode(_pcm(ses))))
        elif self.surec:
            self.surec.stdin.write(_pcm(ses))
        else:
            self.wav.writeframes(_pcm(ses))

    @property
    def sure(self) -> float:
        return self.ornek / self.sr

    def kapat(self, tamam: bool = True) -> Path | None:
        if self.lame:
            self.dosya.write(bytes(self.lame.flush()))
            self.dosya.close()
        elif self.surec:
            self.surec.stdin.close()
            self.surec.wait()
        else:
            self.wav.close()
        if tamam:
            os.replace(self.gecici, self.son)
            return self.son
        self.gecici.unlink(missing_ok=True)
        return None


def bolum_seslendir(motor: Motor, parcalar: list[tuple[str, float]], hedef: Path, etiket: dict[str, str],
                    ilerleme=None, dur=None) -> tuple[Path | None, float, float]:
    """parcalar: [(okunacak metin, ardından sessizlik sn)] → (dosya, ses süresi sn, üretim süresi sn)."""
    yazici = Yazici(hedef, motor.sr, etiket)
    t0 = time.perf_counter()
    try:
        for i, (metin, bosluk) in enumerate(parcalar):
            if dur and dur():
                yazici.kapat(False)
                return None, yazici.sure, time.perf_counter() - t0
            if metin:
                yazici.yaz(motor.soyle(metin))
            if bosluk:
                yazici.yaz(sessizlik(bosluk, motor.sr))
            if ilerleme:
                ilerleme(i + 1, len(parcalar), yazici.sure, time.perf_counter() - t0)
    except BaseException:
        yazici.kapat(False)
        raise
    return yazici.kapat(True), yazici.sure, time.perf_counter() - t0
