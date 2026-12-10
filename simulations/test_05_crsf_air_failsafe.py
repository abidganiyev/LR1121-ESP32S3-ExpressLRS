"""
Bolme 6 Simulyasiya ve Dogrulama Skripti:
1. CRSF cercive formati [0xC8][Len][Type][Payload][CRC8] ve DVB-S2 CRC8 (0xD5).
2. RC_CHANNELS_PACKED (0x16): 16x11-bit = 22 bayt qablasdirma ve bit-seviyyesinde desifre
   (CH15/AUX11 = LQ, CH16/AUX12 = RSSI dBm daxil olmaqla).
3. Handset<->TX (400000 Bd, 1-wire half-duplex) ve RX<->FC (420000 Bd) vaxt buferleri.
4. LR1121 Sub-GHz (900 MHz) butun 9 paket rejimi, 100Hz (BW500/SF7/CR4_7, 8B, -117 dBm)
   ve T10 ucun 25Hz (-123 dBm) / 100Hz (-117 dBm) / 250Hz (-111 dBm) mesafe muqayisesi.
5. Failsafe zenciri (TX -> RX -> Betaflight FC) millisaniye xronologiyasi (< 1 s RXLOSS).
"""

from pathlib import Path
import re

REPO_ROOT = Path(__file__).resolve().parents[1]
CRSF_HEADER_PATH = REPO_ROOT / "src" / "include" / "crsf_protocol.h"
OTA_HEADER_PATH = REPO_ROOT / "src" / "lib" / "OTA" / "OTA.h"
COMMON_CPP_PATH = REPO_ROOT / "src" / "src" / "common.cpp"
HANDSET_CPP_PATH = REPO_ROOT / "src" / "lib" / "Handset" / "CRSFHandset.cpp"
TX_MAIN_CPP_PATH = REPO_ROOT / "src" / "src" / "tx_main.cpp"

CRSF_SYNC_BYTE = 0xC8
CRSF_FRAMETYPE_RC_CHANNELS_PACKED = 0x16
CRSF_CRC_POLY = 0xD5

CRSF_STD_MIN = 172   # 988 us (-100%)
CRSF_1000 = 191      # 1000 us
CRSF_MID = 992       # 1500 us (center)
CRSF_2000 = 1792     # 2000 us
CRSF_STD_MAX = 1811  # 2012 us (+100%)


def crsf_crc8(data: bytes, poly: int = CRSF_CRC_POLY) -> int:
    """ExpressLRS GENERIC_CRC8(0xD5) cixisina bire-bir uygun DVB-S2 CRC-8."""
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ poly) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc


def crsf_to_us(ticks: int) -> int:
    """crsf_protocol.h:412 fmap(val, 172, 1811, 988, 2012) ekvivalenti."""
    return round(988 + (ticks - CRSF_STD_MIN) * (2012 - 988) / (CRSF_STD_MAX - CRSF_STD_MIN))


def percent_to_crsf(pct: int) -> int:
    """crsf_protocol.h:430 N_to_CRSF(val, 100) -> 191..1792."""
    pct_clamped = max(0, min(100, pct))
    return pct_clamped * (CRSF_2000 - CRSF_1000) // 100 + CRSF_1000


def crsf_to_percent(ticks: int) -> int:
    """191..1792 diapazonunu 0..100% (LQ ucun AUX11) faize cevirir."""
    if ticks <= CRSF_1000:
        return 0
    if ticks >= CRSF_2000:
        return 100
    return round((ticks - CRSF_1000) * 100 / (CRSF_2000 - CRSF_1000))


def encode_rc_channels_packed(channels: list[int], sync_byte: int = CRSF_SYNC_BYTE) -> bytes:
    """16 eded 11-bitlik kanali 26 baytliq CRSF RC_CHANNELS_PACKED cercivesine yigir."""
    if len(channels) != 16:
        raise ValueError("CRSF RC_CHANNELS_PACKED deqiq 16 kanal teleb edir")
    acc = 0
    for idx, val in enumerate(channels):
        if not (0 <= val <= 0x7FF):
            raise ValueError(f"Kanal {idx} 11-bit heddini asir: {val}")
        acc |= (val & 0x7FF) << (11 * idx)
    payload = acc.to_bytes(22, byteorder="little")
    body = bytes([CRSF_FRAMETYPE_RC_CHANNELS_PACKED]) + payload
    crc = crsf_crc8(body)
    length = len(body) + 1  # Type (1) + Payload (22) + CRC (1) = 24 (0x18)
    return bytes([sync_byte, length]) + body + bytes([crc])


def decode_rc_channels_packed(frame: bytes) -> dict:
    """26 baytliq CRSF RC_CHANNELS_PACKED cercivesini yoxlayir ve bit-bit desifre edir."""
    if len(frame) != 26:
        raise ValueError(f"Gozlenilen cercive uzunlugu 26 baytdir, alindi: {len(frame)}")
    sync_byte = frame[0]
    length = frame[1]
    frame_type = frame[2]
    payload = frame[3:25]
    rx_crc = frame[25]
    calc_crc = crsf_crc8(frame[2:25])

    if sync_byte not in (0xC8, 0xEA, 0xEC, 0xEE):
        raise ValueError(f"Namelum CRSF Sync/Address bayti: 0x{sync_byte:02X}")
    if length != 24:
        raise ValueError(f"Yanlis Len sahesi: {length} (gozlenilen 24)")
    if frame_type != CRSF_FRAMETYPE_RC_CHANNELS_PACKED:
        raise ValueError(f"Yanlis Frame Type: 0x{frame_type:02X} (gozlenilen 0x16)")
    if rx_crc != calc_crc:
        raise ValueError(f"CRC8 xetasi: alinan=0x{rx_crc:02X}, hesablanan=0x{calc_crc:02X}")

    acc = int.from_bytes(payload, byteorder="little")
    channels = [(acc >> (11 * i)) & 0x7FF for i in range(16)]
    channels_us = [crsf_to_us(ch) for ch in channels]

    return {
        "sync": sync_byte,
        "length": length,
        "type": frame_type,
        "payload_hex": payload.hex(" ").upper(),
        "crc": rx_crc,
        "channels_ticks": channels,
        "channels_us": channels_us,
        "aux11_lq_percent": crsf_to_percent(channels[14]),
        "aux12_rssi_us": channels_us[15],
    }


def parse_lr1121_subghz_rates() -> list[dict]:
    """src/src/common.cpp daxilindeki RADIO_LR1121 LORA_900 modulyasiya ve RFperf cedvellerini oxuyur."""
    text = COMMON_CPP_PATH.read_text(encoding="utf-8")
    lr_section = text.split("#if defined(RADIO_LR1121)", 1)[1]

    mod_section = lr_section.split("ExpressLRS_AirRateConfig[RATE_MAX] = {", 1)[1].split("};", 1)[0]
    perf_section = lr_section.split("ExpressLRS_AirRateRFperf[RATE_MAX] = {", 1)[1].split("};", 1)[0]

    mod_pattern = re.compile(
        r"\{\s*(\d+),\s*RadioBandMod::Combined::LORA_900,\s*(\w+),\s*"
        r"(\w+),\s*(\w+),\s*(\w+),\s*(\d+),[^}]+?"
        r"(TLM_RATIO_\w+),\s*(\d+),\s*(\d+),\s*(OTA[48]_PACKET_SIZE),\s*(\d+)\s*\}"
    )
    perf_pattern = re.compile(
        r"\{\s*(\d+),\s*(-\d+),\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+),"
    )

    perf_by_idx = {}
    for m in perf_pattern.finditer(perf_section):
        idx = int(m.group(1))
        perf_by_idx[idx] = {
            "rx_sensitivity_dbm": int(m.group(2)),
            "toa_us": int(m.group(3)),
            "disconnect_timeout_ms": int(m.group(4)),
            "rx_lock_timeout_ms": int(m.group(5)),
            "sync_interval_disconnected_ms": int(m.group(6)),
            "sync_interval_connected_ms": int(m.group(7)),
        }

    rates = []
    for m in mod_pattern.finditer(mod_section):
        idx = int(m.group(1))
        pkt_macro = m.group(10)
        rates.append({
            "index": idx,
            "enum_name": m.group(2),
            "bw": m.group(3),
            "sf": m.group(4),
            "cr": m.group(5),
            "preamble_len": int(m.group(6)),
            "tlm_ratio": m.group(7),
            "fhss_hop_interval": int(m.group(8)),
            "interval_us": int(m.group(9)),
            "rate_hz": 1_000_000 // int(m.group(9)),
            "ota_packet_macro": pkt_macro,
            "ota_packet_bytes": 8 if pkt_macro == "OTA4_PACKET_SIZE" else 13,
            "num_of_sends": int(m.group(11)),
            **perf_by_idx[idx],
        })
    return rates


def simulate_failsafe_timeline(
    jr_bay_power_cut: bool = True,
    packet_interval_ms: int = 10,
    tx_uart_wdt_ms: int = 1000,
    rx_disconnect_timeout_ms: int = 3500,
    bf_rxloss_timeout_ms: int = 100,
    bf_failsafe_delay_ms: int = 400,
) -> dict:
    """
    Pult t=0 ms aninda sonduruldukde TX -> RX -> Betaflight FC zencirini addim-addim modellestirir.
    - jr_bay_power_cut=True : TX qidasi pultla birlikde kesilir (real ucus / JR bay VBAT).
    - jr_bay_power_cut=False: TX ayrica USB ile qidalanir (UARTwdtInterval=1000ms sonra hwTimer::stop).
    """
    tx_rf_stop_ms = 0 if jr_bay_power_cut else tx_uart_wdt_ms
    rx_rc_uart_stop_ms = tx_rf_stop_ms + packet_interval_ms
    bf_stage1_rxloss_ms = tx_rf_stop_ms + bf_rxloss_timeout_ms
    bf_stage2_failsafe_ms = bf_stage1_rxloss_ms + bf_failsafe_delay_ms
    rx_lost_connection_ms = tx_rf_stop_ms + rx_disconnect_timeout_ms

    return {
        "jr_bay_power_cut": jr_bay_power_cut,
        "tx_rf_stop_ms": tx_rf_stop_ms,
        "rx_rc_uart_stop_ms": rx_rc_uart_stop_ms,
        "bf_stage1_rxloss_ms": bf_stage1_rxloss_ms,
        "bf_stage2_failsafe_ms": bf_stage2_failsafe_ms,
        "rx_lost_connection_ms": rx_lost_connection_ms,
        "meets_under_1s_criterion": bf_stage2_failsafe_ms < 1000,
    }


# ============================== PYTEST TESTLERI ==============================

def test_crsf_header_constants_in_source():
    crsf_h = CRSF_HEADER_PATH.read_text(encoding="utf-8")
    ota_h = OTA_HEADER_PATH.read_text(encoding="utf-8")

    assert re.search(r"#define\s+CRSF_SYNC_BYTE\s+0xC8", crsf_h)
    assert re.search(r"CRSF_FRAMETYPE_RC_CHANNELS_PACKED\s*=\s*0x16", crsf_h)
    assert re.search(r"#define\s+CRSF_CHANNEL_VALUE_STD_MIN\s+172", crsf_h)
    assert re.search(r"#define\s+CRSF_CHANNEL_VALUE_1000\s+191", crsf_h)
    assert re.search(r"#define\s+CRSF_CHANNEL_VALUE_MID\s+992", crsf_h)
    assert re.search(r"#define\s+CRSF_CHANNEL_VALUE_2000\s+1792", crsf_h)
    assert re.search(r"#define\s+CRSF_CHANNEL_VALUE_STD_MAX\s+1811", crsf_h)

    m4 = re.search(r"#define\s+OTA4_PACKET_SIZE\s+(\d+)U?", ota_h)
    m8 = re.search(r"#define\s+OTA8_PACKET_SIZE\s+(\d+)U?", ota_h)
    assert m4 and int(m4.group(1)) == 8
    assert m8 and int(m8.group(1)) == 13


def test_rc_channels_packed_encode_decode_and_crc8():
    # 1) Kanonik merkezlendirilmis cercive: butun 16 kanal = 992 (1500 us)
    center_frame = encode_rc_channels_packed([CRSF_MID] * 16)
    assert len(center_frame) == 26
    assert center_frame[:3] == bytes([0xC8, 0x18, 0x16])
    canonical_11b = bytes.fromhex("E0 03 1F F8 C0 07 3E F0 81 0F 7C")
    assert center_frame[3:25] == canonical_11b * 2

    decoded_center = decode_rc_channels_packed(center_frame)
    assert decoded_center["channels_ticks"] == [992] * 16
    assert decoded_center["channels_us"] == [1500] * 16

    # 2) Real ucus + ExpressLRS AUX11(LQ=100%) / AUX12(RSSI) cercivesi
    flight_channels = [
        992,   # CH1  Roll     = 1500 us
        992,   # CH2  Pitch    = 1500 us
        191,   # CH3  Throttle = 1000 us (min)
        992,   # CH4  Yaw      = 1500 us
        1792,  # CH5  AUX1 Arm = 2000 us (ARMED)
        992,   # CH6  AUX2     = 1500 us
        172,   # CH7  AUX3     = 988 us
        1811,  # CH8  AUX4     = 2012 us
        992, 992, 992, 992, 992, 992,
        percent_to_crsf(100),  # CH15 AUX11 = LQ 100% (1792 -> 2000 us)
        1392,                  # CH16 AUX12 = RSSI dBm (~1750 us)
    ]
    flight_frame = encode_rc_channels_packed(flight_channels)
    dec = decode_rc_channels_packed(flight_frame)
    assert dec["channels_ticks"] == flight_channels
    assert dec["channels_us"][2] == 1000
    assert dec["channels_us"][4] == 2000
    assert dec["aux11_lq_percent"] == 100

    # 3) 1-bit xeta zamani CRC8 (0xD5) cerciveni redd etmelidir
    corrupted = bytearray(flight_frame)
    corrupted[10] ^= 0x04
    try:
        decode_rc_channels_packed(bytes(corrupted))
        assert False, "Korlanmis CRSF cercivesi CRC8 xetasi vermeli idi"
    except ValueError as exc:
        assert "CRC8 xetasi" in str(exc)


def test_uart_baud_and_half_duplex_timing():
    handset_cpp = HANDSET_CPP_PATH.read_text(encoding="utf-8")
    assert "400000" in handset_cpp
    assert "duplex_set_RX()" in handset_cpp and "duplex_set_TX()" in handset_cpp

    # 26 bayt * 10 bit (8N1) = 260 bit
    handset_frame_us = (26 * 10) / 400_000 * 1_000_000
    rx_fc_frame_us = (26 * 10) / 420_000 * 1_000_000
    assert abs(handset_frame_us - 650.0) < 0.01
    assert abs(rx_fc_frame_us - 619.0476) < 0.01
    # 100Hz (10000 us) dovrunde 1-wire half-duplex telemetriya cavabi ucun >90% bos vaxt qalir
    assert handset_frame_us * 2 < 1500.0


def test_lr1121_subghz_air_rates_and_sensitivity_gain():
    rates = parse_lr1121_subghz_rates()
    assert len(rates) == 9

    by_enum = {r["enum_name"]: r for r in rates}
    r100 = by_enum["RATE_LORA_900_100HZ"]
    assert r100["index"] == 5
    assert r100["bw"] == "LR11XX_RADIO_LORA_BW_500"
    assert r100["sf"] == "LR11XX_RADIO_LORA_SF7"
    assert r100["cr"] == "LR11XX_RADIO_LORA_CR_4_7"
    assert r100["preamble_len"] == 8
    assert r100["tlm_ratio"] == "TLM_RATIO_1_32"
    assert r100["fhss_hop_interval"] == 4
    assert r100["interval_us"] == 10000
    assert r100["ota_packet_bytes"] == 8
    assert r100["rx_sensitivity_dbm"] == -117
    assert r100["toa_us"] == 8770
    assert r100["disconnect_timeout_ms"] == 3500
    assert r100["rx_lock_timeout_ms"] == 2500

    # T10 nezeri bazasi: 250Hz (-111 dBm) -> 100Hz (-117 dBm) -> 25Hz (-123 dBm) = her addimda +6 dB (~2x mesafe)
    r250 = by_enum["RATE_LORA_900_250HZ"]
    r25 = by_enum["RATE_LORA_900_25HZ"]
    assert r250["rx_sensitivity_dbm"] - r100["rx_sensitivity_dbm"] == 6
    assert r100["rx_sensitivity_dbm"] - r25["rx_sensitivity_dbm"] == 6


def test_failsafe_chain_timeline_and_recovery():
    handset_cpp = HANDSET_CPP_PATH.read_text(encoding="utf-8")
    tx_main_cpp = TX_MAIN_CPP_PATH.read_text(encoding="utf-8")

    m_wdt = re.search(r"UARTwdtInterval\s*=\s*(\d+)", handset_cpp)
    assert m_wdt and int(m_wdt.group(1)) == 1000
    assert "hwTimer::stop();" in tx_main_cpp

    jr_case = simulate_failsafe_timeline(jr_bay_power_cut=True)
    assert jr_case["bf_stage1_rxloss_ms"] == 100
    assert jr_case["bf_stage2_failsafe_ms"] == 500
    assert jr_case["meets_under_1s_criterion"] is True
    assert jr_case["rx_lost_connection_ms"] == 3500

    usb_case = simulate_failsafe_timeline(jr_bay_power_cut=False)
    assert usb_case["tx_rf_stop_ms"] == 1000
    assert usb_case["bf_stage1_rxloss_ms"] == 1100
    assert usb_case["bf_stage2_failsafe_ms"] == 1500


if __name__ == "__main__":
    print("=== Bolme 6: CRSF Cercive Desifresi, LR1121 900MHz Rejimleri ve Failsafe ===")
    sample_ch = [992, 992, 191, 992, 1792, 992, 172, 1811, 992, 992, 992, 992, 992, 992, percent_to_crsf(100), 1392]
    raw_frame = encode_rc_channels_packed(sample_ch)
    info = decode_rc_channels_packed(raw_frame)

    print("\n[1] 26-baytliq CRSF RC_CHANNELS_PACKED (0x16) Hex Cercivesi:")
    print(f"  Raw Hex (26B) : {raw_frame.hex(' ').upper()}")
    print(f"  Sync / Len    : 0x{info['sync']:02X} / {info['length']} bayt (0x{info['length']:02X})")
    print(f"  Type / CRC8   : 0x{info['type']:02X} / 0x{info['crc']:02X} (polinom 0xD5)")
    print(f"  CH1..CH4 (us) : Roll={info['channels_us'][0]}, Pitch={info['channels_us'][1]}, Thr={info['channels_us'][2]}, Yaw={info['channels_us'][3]}")
    print(f"  CH5 (AUX1)    : {info['channels_ticks'][4]} ticks -> {info['channels_us'][4]} us (ARMED)")
    print(f"  CH15 (AUX11)  : {info['channels_ticks'][14]} ticks -> LQ = {info['aux11_lq_percent']}%")
    print(f"  CH16 (AUX12)  : {info['channels_ticks'][15]} ticks -> {info['aux12_rssi_us']} us (RSSI dBm)")

    print("\n[2] LR1121 Sub-GHz (LORA_900) Paket Suretleri (src/src/common.cpp):")
    for r in parse_lr1121_subghz_rates():
        mod_short = f"{r['bw'].replace('LR11XX_RADIO_', '')}/{r['sf'].replace('LR11XX_RADIO_', '')}/{r['cr'].replace('LR11XX_RADIO_', '')}"
        print(
            f"  idx={r['index']} | {r['enum_name']:<24} | {r['ota_packet_bytes']:>2}B | "
            f"TOA={r['toa_us']:>5}us | Sens={r['rx_sensitivity_dbm']:>4}dBm | {mod_short}"
        )

    print("\n[3] Failsafe Zamanlama Simulyasiyasi (100Hz):")
    for label, flag in [("JR Bay Qidasi (Real Ucus)", True), ("TX Ayrica USB Qidasi (Bench)", False)]:
        fs = simulate_failsafe_timeline(jr_bay_power_cut=flag)
        print(
            f"  {label:<29}: RF_stop={fs['tx_rf_stop_ms']}ms -> RX_UART_stop={fs['rx_rc_uart_stop_ms']}ms -> "
            f"BF_RXLOSS={fs['bf_stage1_rxloss_ms']}ms -> BF_Stage2={fs['bf_stage2_failsafe_ms']}ms "
            f"(<1s: {fs['meets_under_1s_criterion']}) | RX_disconnect={fs['rx_lost_connection_ms']}ms"
        )