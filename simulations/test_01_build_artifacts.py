import hashlib
import json
import struct
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BUILD_ROOT = REPO_ROOT / "src" / ".pio" / "build"

TX_ENV = "Unified_ESP32S3_LR1121_TX_via_UART"
RX_ENV = "Unified_ESP32S3_LR1121_RX_via_UART"

EXPECTED_BINDING_DEFINE = '-DMY_BINDING_PHRASE="lr1121-intern-01"'
EXPECTED_UID = list(hashlib.md5(EXPECTED_BINDING_DEFINE.encode("utf-8")).digest()[:6])
EXPECTED_DOMAIN_FCC915 = 1
FLASH_4MB_BYTES = 4 * 1024 * 1024  # 0x400000 = 4,194,304 bayt

ESP_FLASH_SIZE_MAP = {
    0x0: "1MB",
    0x1: "2MB",
    0x2: "4MB",
    0x3: "8MB",
    0x4: "16MB",
}


def parse_esp32_image_header(bin_path: Path) -> dict:
    """ESP32-S3 ikilik imic basligini (ilk 8 bayt) oxuyur."""
    data = bin_path.read_bytes()
    magic, segments, spi_mode, spi_speed_size, entry = struct.unpack("<BBBBI", data[:8])
    flash_size_nibble = (spi_speed_size >> 4) & 0x0F
    return {
        "magic": magic,
        "segments": segments,
        "spi_mode": spi_mode,
        "flash_size_code": flash_size_nibble,
        "flash_size": ESP_FLASH_SIZE_MAP.get(flash_size_nibble, f"UNKNOWN({flash_size_nibble})"),
        "entry": entry,
        "file_size": len(data),
    }


def parse_partitions_bin(part_path: Path) -> list[dict]:
    """ESP-IDF partitions.bin cedvelindeki 32-baytliq qeydleri oxuyur."""
    data = part_path.read_bytes()
    partitions = []
    for offset in range(0, len(data), 32):
        chunk = data[offset : offset + 32]
        if len(chunk) < 32 or chunk[:2] == b"\xeb\xeb" or chunk == b"\xff" * 32:
            continue
        if chunk[:2] == b"\xaaP":
            _, p_type, subtype, p_offset, p_size, raw_label, flags = struct.unpack(
                "<2sBBII16sI", chunk
            )
            label = raw_label.split(b"\x00", 1)[0].decode("ascii")
            partitions.append(
                {
                    "label": label,
                    "type": p_type,
                    "subtype": subtype,
                    "offset": p_offset,
                    "size": p_size,
                    "end": p_offset + p_size,
                    "flags": flags,
                }
            )
    return partitions


def find_firmware_end(data: bytes) -> int:
    """UnifiedConfiguration.py -> findFirmwareEnd() alqoritminin deqiq ekvivalenti."""
    magic, segments, _, _, _ = struct.unpack("<BBBBI", data[:8])
    assert magic == 0xE9, f"Yanlis ESP32 magic bayti: 0x{magic:02X}"

    is8285 = False
    if segments == 2:
        magic, segments, _, _, _ = struct.unpack("<BBBBI", data[0x1000 : 0x1008])
        pos = 0x1008
        is8285 = True
    else:
        pos = 24

    for _ in range(segments):
        _, seg_size = struct.unpack("<II", data[pos : pos + 8])
        pos += 8 + seg_size

    pos = (pos + 16) & ~15
    if not is8285:
        pos += 32
    return pos


def extract_elrs_tail(fw_path: Path) -> dict:
    """firmware.bin sonuna elave edilmis Unified konfiqurasiya blokunu oxuyur."""
    data = fw_path.read_bytes()
    end = find_firmware_end(data)

    product_raw = data[end : end + 128]
    lua_raw = data[end + 128 : end + 144]
    defines_raw = data[end + 144 : end + 656]
    layout_raw = data[end + 656 : end + 2704]

    product_name = product_raw.split(b"\x00", 1)[0].decode("utf-8")
    lua_name = lua_raw.split(b"\x00", 1)[0].decode("utf-8")
    defines_str = defines_raw.split(b"\x00", 1)[0].decode("utf-8")
    options_json = json.loads(defines_str)

    return {
        "sketch_end": end,
        "product_name": product_name,
        "lua_name": lua_name,
        "options": options_json,
        "is_bare_layout": layout_raw == (b"\x00" * 2048),
    }


def test_uid_matches_manual_md5():
    assert EXPECTED_UID == [27, 145, 247, 170, 205, 123]


def test_tx_and_rx_4mb_headers():
    for env_name in (TX_ENV, RX_ENV):
        env_dir = BUILD_ROOT / env_name
        for bin_name in ("bootloader.bin", "firmware.bin"):
            hdr = parse_esp32_image_header(env_dir / bin_name)
            assert hdr["magic"] == 0xE9
            assert hdr["flash_size"] == "4MB", (
                f"{env_name}/{bin_name} basliginda flash olcusu 4MB deyil: {hdr['flash_size']}"
            )


def test_partition_table_fits_4mb_and_firmware():
    for env_name in (TX_ENV, RX_ENV):
        env_dir = BUILD_ROOT / env_name
        parts = parse_partitions_bin(env_dir / "partitions.bin")
        labels = {p["label"]: p for p in parts}

        assert {"nvs", "otadata", "app0", "app1", "spiffs"}.issubset(labels.keys())
        max_end = max(p["end"] for p in parts)
        assert max_end <= FLASH_4MB_BYTES, (
            f"Bolmeler cedveli 4MB heddini asir: 0x{max_end:X}"
        )

        fw_size = (env_dir / "firmware.bin").stat().st_size
        app0_size = labels["app0"]["size"]
        assert fw_size <= app0_size, (
            f"{env_name} firmware.bin ({fw_size} B) app0 ({app0_size} B) bolmesine sigmir!"
        )


def test_embedded_elrs_options_and_bare_layout():
    for env_name, is_rx in ((TX_ENV, False), (RX_ENV, True)):
        tail = extract_elrs_tail(BUILD_ROOT / env_name / "firmware.bin")
        assert tail["product_name"] == "Unified"
        assert tail["lua_name"] == "Unified"
        assert tail["is_bare_layout"] is True, (
            f"{env_name} bare deyil! Zavod hardware.json qarisib."
        )

        opts = tail["options"]
        assert opts["uid"] == [27, 145, 247, 170, 205, 123]
        assert opts["domain"] == EXPECTED_DOMAIN_FCC915
        assert opts["wifi-on-interval"] == 60
        if is_rx:
            assert opts.get("lock-on-first-connection") is True


if __name__ == "__main__":
    print("=== ExpressLRS ESP32-S3 + LR1121 Ikilik Imic Dogrulamasi ===")
    print(f"Hesablanmis UID: {EXPECTED_UID} -> {[f'0x{b:02X}' for b in EXPECTED_UID]}\n")
    for env_name in (TX_ENV, RX_ENV):
        env_dir = BUILD_ROOT / env_name
        fw_hdr = parse_esp32_image_header(env_dir / "firmware.bin")
        parts = parse_partitions_bin(env_dir / "partitions.bin")
        tail = extract_elrs_tail(env_dir / "firmware.bin")
        app0 = next(p for p in parts if p["label"] == "app0")
        spiffs = next(p for p in parts if p["label"] == "spiffs")
        max_end = max(p["end"] for p in parts)

        print(f"[{env_name}]")
        print(f"  Header Magic / Flash : 0x{fw_hdr['magic']:02X} / {fw_hdr['flash_size']}")
        print(f"  Firmware / app0      : {fw_hdr['file_size']:,} B / {app0['size']:,} B ({fw_hdr['file_size']*100/app0['size']:.1f}%)")
        print(f"  LittleFS (spiffs)    : offset=0x{spiffs['offset']:X}, size={spiffs['size']:,} B")
        print(f"  Son flash unvani     : 0x{max_end:X} ({max_end:,} B <= 4,194,304 B)")
        print(f"  Product / Bare layout: {tail['product_name']} / bare={tail['is_bare_layout']}")
        print(f"  Embedded OPTIONS_JSON: {tail['options']}\n")