import re
from datetime import datetime, timedelta, timezone

WIB = timezone(timedelta(hours=7))

BULAN = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]
BULAN_SINGKAT = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


def sekarang():
    """Waktu sekarang (WIB), tanpa tzinfo supaya cocok dengan kolom DateTime."""
    return datetime.now(WIB).replace(tzinfo=None)


def periode_sekarang():
    return sekarang().strftime("%Y-%m")


def parse_periode(teks):
    """'2026-12' -> (2026, 12). Selain format itu -> None."""
    cocok = re.fullmatch(r"(\d{4})-(0[1-9]|1[0-2])", (teks or "").strip())
    return (int(cocok.group(1)), int(cocok.group(2))) if cocok else None


def nama_periode(teks):
    """'2026-12' -> 'Desember 2026'. Label bebas (iuran insidental) dikembalikan apa adanya."""
    p = parse_periode(teks)
    return f"{BULAN[p[1] - 1]} {p[0]}" if p else teks


def geser_bulan(tahun, bulan, selisih):
    """Geser (tahun, bulan) sebanyak `selisih` bulan, boleh negatif."""
    index = tahun * 12 + (bulan - 1) + selisih
    return index // 12, index % 12 + 1


def tanggal_pendek(nilai):
    """date/datetime -> '10 Des 2026'."""
    return f"{nilai.day:02d} {BULAN_SINGKAT[nilai.month - 1]} {nilai.year}"


def ke_int(teks):
    """'50.000' / '50000' -> 50000. Tidak valid -> None."""
    try:
        return int(str(teks).strip().replace(".", ""))
    except (TypeError, ValueError):
        return None


def rupiah(angka):
    return "Rp " + "{:,.0f}".format(angka or 0).replace(",", ".")


def inisial(nama):
    bagian = (nama or "?").split()
    return "".join(b[0] for b in bagian[:2]).upper()
