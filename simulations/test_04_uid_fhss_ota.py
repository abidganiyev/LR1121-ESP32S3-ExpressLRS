import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TARGETS_H = REPO_ROOT / "src" / "include" / "targets.h"

BINDING_PHRASE = "lr1121-intern-01"
EXPECTED_UID = [27, 145, 247, 170, 205, 123]  # 0x1B, 0x91, 0xF7, 0xAA, 0xCD, 0x7B

# FHSS.cpp:20 -> {"FCC915", 903500000, 926900000, 40, 915000000}
FCC915_FREQ_START_HZ = 903_500_000
FCC915_FREQ_STOP_HZ = 926_900_000
FCC915_FREQ_COUNT = 40
FHSS_SEQUENCE_LEN = 256
MODELMATCH_MASK = 0x3F


def read_ota_version_id() -> int:
    """src/include/targets.h daxilinden OTA_VERSION_ID deyerini birbasa oxuyur."""
    text = TARGETS_H.read_text(encoding="utf-8")
    m = re.search(r"#define\s+OTA_VERSION_ID\s+(\d+)", text)
    assert m is not None, "OTA_VERSION_ID targets.h daxilinde tapilmadi!"
    return int(m.group(1))


def compute_uid_from_phrase(phrase: str) -> list[int]:
    """src/python/build_flags.py:40,68 -> MD5('-DMY_BINDING_PHRASE="<phrase>"')[0:6]."""
    define_line = f'-DMY_BINDING_PHRASE="{phrase}"'
    return list(hashlib.md5(define_line.encode("utf-8")).digest()[:6])


def compute_fhss_seed(uid: list[int], ota_version_id: int) -> int:
    """src/lib/OTA/OTA.cpp:41-45 -> OtaGetUidSeed()."""
    return (
        ((uid[2] & 0xFF) << 24)
        + ((uid[3] & 0xFF) << 16)
        + ((uid[4] & 0xFF) << 8)
        + ((uid[5] & 0xFF) ^ (ota_version_id & 0xFF))
    )


def compute_ota_crc_init(uid: list[int], ota_version_id: int) -> int:
    """src/lib/OTA/OTA.cpp:28-39 -> OtaUpdateCrcInitFromUid()."""
    crc_init = ((uid[4] & 0xFF) << 8) | (uid[5] & 0xFF)
    crc_init ^= (ota_version_id & 0xFFFF) << 8
    return crc_init & 0xFFFF


class ElrsRng:
    """src/lib/FHSS/random.cpp daxilindeki LCG generatorunun bit-bit C++ ekvivalenti."""

    def __init__(self, seed: int = 0):
        self.seed = seed & 0xFFFFFFFF

    def rng(self) -> int:
        m = 2147483648
        a = 214013
        c = 2531011
        self.seed = ((a * self.seed + c) & 0xFFFFFFFF) % m
        return (self.seed >> 16) & 0x7FFF

    def rng_n(self, max_val: int) -> int:
        return self.rng() % max_val


def build_fhss_sequence(
    seed: int, freq_count: int = FCC915_FREQ_COUNT
) -> tuple[list[int], int, int]:
    """src/lib/FHSS/FHSS.cpp:144-178 -> FHSSrandomiseFHSSsequenceBuild()."""
    sync_channel = freq_count // 2
    seq_count = (FHSS_SEQUENCE_LEN // freq_count) * freq_count
    seq = [0] * seq_count

    for i in range(seq_count):
        if i % freq_count == 0:
            seq[i] = sync_channel
        elif i % freq_count == sync_channel:
            seq[i] = 0
        else:
            seq[i] = i % freq_count

    prng = ElrsRng(seed)
    for i in range(seq_count):
        if i % freq_count != 0:
            offset = (i // freq_count) * freq_count
            rand_idx = prng.rng_n(freq_count - 1) + 1
            seq[i], seq[offset + rand_idx] = seq[offset + rand_idx], seq[i]

    freq_spread = (FCC915_FREQ_STOP_HZ - FCC915_FREQ_START_HZ) // (freq_count - 1)
    return seq, sync_channel, freq_spread


def channel_to_freq_hz(ch: int, freq_spread: int) -> int:
    return FCC915_FREQ_START_HZ + ch * freq_spread


def calc_ota_crc16(payload: bytes, crc_init: int, nonce: int) -> int:
    """OTA paketi ucun (OtaCrcInitializer ^ nonce) toxumlu 16-bit CRC (polinom 0x3D65)."""
    crc = (crc_init ^ (nonce & 0xFFFF)) & 0xFFFF
    poly = 0x3D65
    for byte in payload:
        crc ^= (byte << 8) & 0xFFFF
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ poly) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


@dataclass
class AirPacket:
    freq_hz: int
    is_sync: bool
    fhss_index: int
    nonce: int
    uid4: int
    uid5: int
    invert_iq_subghz: bool
    invert_iq_flag: bool
    payload: bytes
    crc: int


def simulate_tx_rx_link(tx_phrase: str, rx_phrase: str, total_ticks: int = 100, hop_interval: int = 4) -> dict:
    """
    100Hz rejiminde TX -> RX efir paket oturmesini 4 qat uzre simulyasiya edir:
    1) Tezlik / FHSS kanali, 2) IQ polarizasiyasi, 3) OTA CRC, 4) SYNC UID4/UID5 yoxlamasi.
    """
    ota_ver = read_ota_version_id()

    tx_uid = compute_uid_from_phrase(tx_phrase)
    rx_uid = compute_uid_from_phrase(rx_phrase)

    tx_seed = compute_fhss_seed(tx_uid, ota_ver)
    rx_seed = compute_fhss_seed(rx_uid, ota_ver)

    tx_crc_init = compute_ota_crc_init(tx_uid, ota_ver)
    rx_crc_init = compute_ota_crc_init(rx_uid, ota_ver)

    tx_seq, sync_ch, spread = build_fhss_sequence(tx_seed)
    rx_seq, _, _ = build_fhss_sequence(rx_seed)

    # LR1121.cpp:188-191 -> 900 MHz Sub-GHz LoRa-da fiziki IQ her zaman STANDARD-dir,
    # amma mentiqi bayraq UID[5] & 1 ile hesablanir (tx_main.cpp:437, rx_main.cpp:308).
    tx_iq_flag = bool(tx_uid[5] & 0x01)
    rx_iq_flag = bool(rx_uid[5] & 0x01)

    tx_fhss_ptr = 0
    rx_fhss_ptr = 0
    rx_connected = False
    rx_nonce = 0

    accepted = 0
    crc_failures = 0
    uid_sync_failures = 0
    freq_misses = 0

    for nonce in range(total_ticks):
        if nonce > 0 and (nonce % hop_interval == 0):
            tx_fhss_ptr = (tx_fhss_ptr + 1) % len(tx_seq)
            if rx_connected:
                rx_fhss_ptr = (rx_fhss_ptr + 1) % len(rx_seq)

        tx_ch = tx_seq[tx_fhss_ptr]
        tx_freq = channel_to_freq_hz(tx_ch, spread)
        rx_ch = rx_seq[rx_fhss_ptr] if rx_connected else sync_ch
        rx_freq = channel_to_freq_hz(rx_ch, spread)

        is_sync = (tx_ch == sync_ch) or (nonce == 0)
        raw_payload = bytes([0xA5 if is_sync else 0x5A, tx_fhss_ptr, nonce & 0xFF, tx_uid[4], tx_uid[5]])
        pkt = AirPacket(
            freq_hz=tx_freq,
            is_sync=is_sync,
            fhss_index=tx_fhss_ptr,
            nonce=nonce,
            uid4=tx_uid[4],
            uid5=tx_uid[5],
            invert_iq_subghz=False,
            invert_iq_flag=tx_iq_flag,
            payload=raw_payload,
            crc=calc_ota_crc16(raw_payload, tx_crc_init, nonce if not is_sync else 0),
        )

        # Qat 1: RX eyni tezlikdedirmi?
        if pkt.freq_hz != rx_freq:
            freq_misses += 1
            continue

        # Qat 2: OTA CRC yoxlamasi (bagli deyilse nonce=0 sync gozleyir, baglidirsa rx_nonce)
        expected_nonce = rx_nonce if rx_connected and not pkt.is_sync else 0
        rx_calc_crc = calc_ota_crc16(pkt.payload, rx_crc_init, expected_nonce)
        if rx_calc_crc != pkt.crc:
            crc_failures += 1
            continue

        # Qat 3: SYNC paketinde UID4 ve UID5 (ilk 18 bit) yoxlamasi (rx_main.cpp:1004-1011)
        if pkt.is_sync:
            if pkt.uid4 != rx_uid[4] or (pkt.uid5 & ~MODELMATCH_MASK) != (rx_uid[5] & ~MODELMATCH_MASK):
                uid_sync_failures += 1
                continue
            rx_connected = True
            rx_fhss_ptr = pkt.fhss_index
            rx_nonce = pkt.nonce

        accepted += 1
        rx_nonce = nonce + 1

    return {
        "accepted": accepted,
        "total": total_ticks,
        "lq_percent": (accepted * 100.0) / total_ticks,
        "rx_connected": rx_connected,
        "freq_misses": freq_misses,
        "crc_failures": crc_failures,
        "uid_sync_failures": uid_sync_failures,
        "tx_iq_flag": tx_iq_flag,
        "rx_iq_flag": rx_iq_flag,
    }


def test_uid_and_hash_input_sensitivity():
    uid = compute_uid_from_phrase("lr1121-intern-01")
    assert uid == EXPECTED_UID
    # Yanlis giris (yalniz ciplag phrase heslenseydi) tamam ferqli netice vererdi:
    wrong_bare_md5 = list(hashlib.md5(b"lr1121-intern-01").digest()[:6])
    assert wrong_bare_md5 != EXPECTED_UID


def test_fhss_seed_and_crc_init_hex_values():
    ota_ver = read_ota_version_id()
    assert ota_ver == 4
    seed = compute_fhss_seed(EXPECTED_UID, ota_ver)
    crc_init = compute_ota_crc_init(EXPECTED_UID, ota_ver)
    assert seed == 0xF7AACD7F
    assert crc_init == 0xC97B


def test_fcc915_fhss_sequence_invariants():
    seed = compute_fhss_seed(EXPECTED_UID, read_ota_version_id())
    seq, sync_ch, spread = build_fhss_sequence(seed)

    assert len(seq) == 240  # (256 // 40) * 40
    assert sync_ch == 20
    assert spread == 600_000  # 600 kHz kanal addimi
    assert channel_to_freq_hz(0, spread) == 903_500_000
    assert channel_to_freq_hz(20, spread) == 915_500_000
    assert channel_to_freq_hz(39, spread) == 926_900_000

    # Her 40 siqrayisdan bir mutleq sync_channel (20) olmalidir
    for i in range(0, len(seq), FCC915_FREQ_COUNT):
        assert seq[i] == sync_ch

    # Butun 40 kanalin her biri 240-liq dovrde deqiq 6 defe istifade olunur
    for ch in range(FCC915_FREQ_COUNT):
        assert seq.count(ch) == 6


def test_matching_binding_phrase_achieves_100_percent_lq():
    res = simulate_tx_rx_link("lr1121-intern-01", "lr1121-intern-01", total_ticks=100)
    assert res["rx_connected"] is True
    assert res["accepted"] == 100
    assert res["lq_percent"] == 100.0


def test_mismatched_binding_phrase_fails_completely():
    res = simulate_tx_rx_link("lr1121-intern-01", "lr1121-intern-02", total_ticks=100)
    assert res["rx_connected"] is False
    assert res["accepted"] == 0
    assert res["lq_percent"] == 0.0
    assert res["crc_failures"] > 0


if __name__ == "__main__":
    ota_ver = read_ota_version_id()
    uid = compute_uid_from_phrase(BINDING_PHRASE)
    seed = compute_fhss_seed(uid, ota_ver)
    crc_init = compute_ota_crc_init(uid, ota_ver)
    seq, sync_ch, spread = build_fhss_sequence(seed)

    print("=== Bolme 5: Binding Phrase -> UID, FHSS ve OTA Simulyasiyasi ===")
    print(f"Binding phrase     : {BINDING_PHRASE}")
    print(f"MD5 giris setri    : -DMY_BINDING_PHRASE=\"{BINDING_PHRASE}\"")
    print(f"UID (onluq)        : {','.join(map(str, uid))}")
    print(f"UID (hex)          : {' '.join(f'0x{b:02X}' for b in uid)}")
    print(f"OTA_VERSION_ID     : {ota_ver} (0x{ota_ver:02X})")
    print(f"FHSS Seed          : 0x{seed:08X} ({seed})")
    print(f"OtaCrcInitializer  : 0x{crc_init:04X} ({crc_init})")
    print(f"InvertIQ bayragi   : UID[5] & 1 = {uid[5] & 1} (900MHz LoRa-da fiziki STANDARD)")
    print(f"FCC915 Sync kanali : ch={sync_ch} -> {channel_to_freq_hz(sync_ch, spread)/1e6:.3f} MHz (addim {spread/1e3:.0f} kHz)")
    first_10 = [f"ch{c:02d}({channel_to_freq_hz(c, spread)/1e6:.1f})" for c in seq[:10]]
    print(f"Ilk 10 FHSS kanali : {', '.join(first_10)}")

    ok_link = simulate_tx_rx_link("lr1121-intern-01", "lr1121-intern-01", 100)
    bad_link = simulate_tx_rx_link("lr1121-intern-01", "lr1121-intern-02", 100)
    print(f"\n[Eyni Phrase]   TX='lr1121-intern-01' <-> RX='lr1121-intern-01' : LQ={ok_link['lq_percent']:.0f}% ({ok_link['accepted']}/100 paket)")
    print(f"[Ferqli Phrase] TX='lr1121-intern-01' <-> RX='lr1121-intern-02' : LQ={bad_link['lq_percent']:.0f}% ({bad_link['accepted']}/100 paket, CRC redd={bad_link['crc_failures']}, Tezlik ferqi={bad_link['freq_misses']})")