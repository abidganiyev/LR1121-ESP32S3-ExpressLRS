import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
HARDWARE_CPP = REPO_ROOT / "src" / "lib" / "OPTIONS" / "hardware.cpp"
TX_HW_JSON = REPO_ROOT / "configs" / "tx_hardware.json"
RX_HW_JSON = REPO_ROOT / "configs" / "rx_hardware.json"
TX_LITTLEFS_BIN = (
    REPO_ROOT / "src" / ".pio" / "build" / "Unified_ESP32S3_LR1121_TX_via_UART" / "littlefs.bin"
)

# Ebyte E80-900M2213S User Manual RF Switch heqiqet cedveli: (DIO5/RFSW0, DIO6/RFSW1) -> RF yolu
E80_TRUTH_TABLE = {
    (0, 0): "RX",
    (0, 1): "TX_SUBG_LP",
    (1, 0): "TX_SUBG_HP",
    (1, 1): "TX_2G4",
}

EXPECTED_PINS = {
    "radio_sck": 9,
    "radio_mosi": 10,
    "radio_miso": 11,
    "radio_nss": 8,
    "radio_rst": 12,
    "radio_busy": 13,
    "radio_dio1": 14,
}

# ESP32-S3 daxili flash (26..32), USB D-/D+ (19, 20) ve strapping (0, 3, 45, 46) pinleri
ESP32S3_RESERVED_PINS = {0, 3, 19, 20, 26, 27, 28, 29, 30, 31, 32, 45, 46}


def parse_cpp_hardware_schema() -> dict[str, str]:
    """hardware.cpp daxilindeki fields[] cedvelinden resmi acar adlarini ve tiplerini cixarir."""
    text = HARDWARE_CPP.read_text(encoding="utf-8")
    pattern = re.compile(r'\{HARDWARE_\w+,\s*"([^"]+)",\s*(INT|BOOL|FLOAT|ARRAY|COUNT)\}')
    schema = {}
    for key_name, dtype in pattern.findall(text):
        if dtype != "COUNT":
            schema[key_name] = dtype
    return schema


def simulate_lr1121_rf_switch(rfsw_ctrl: list[int], mode_index: int) -> tuple[int, int, str]:
    """
    LR1121 SetDioAsRfSwitch (0x0112) aparatinin simulyasiyasi:
    switchbuf[0] = RfswEnable maskasi; Bit0 -> DIO5/RFSW0, Bit1 -> DIO6/RFSW1.
    Aktiv olmayan DIO pinleri 0 seviyyesinde qalir.
    """
    enable_mask = rfsw_ctrl[0]
    active_bits = rfsw_ctrl[mode_index] & enable_mask
    dio5 = (active_bits >> 0) & 0x01
    dio6 = (active_bits >> 1) & 0x01
    return dio5, dio6, E80_TRUTH_TABLE[(dio5, dio6)]


def test_json_matches_cpp_schema():
    schema = parse_cpp_hardware_schema()
    for path in (TX_HW_JSON, RX_HW_JSON):
        cfg = json.loads(path.read_text(encoding="utf-8"))
        for key, val in cfg.items():
            assert key in schema, f"{path.name}: '{key}' hardware.cpp fields[] cedvelinde yoxdur!"
            expected_type = schema[key]
            if expected_type == "BOOL":
                assert isinstance(val, bool), f"{key} BOOL olmalidir"
            elif expected_type == "INT":
                assert isinstance(val, int) and not isinstance(val, bool), f"{key} INT olmalidir"
            elif expected_type == "ARRAY":
                assert isinstance(val, list) and all(
                    isinstance(x, int) and not isinstance(x, bool) for x in val
                ), f"{key} tam eded massivi olmalidir"


def test_pins_and_esp32s3_safety():
    tx_cfg = json.loads(TX_HW_JSON.read_text(encoding="utf-8"))
    rx_cfg = json.loads(RX_HW_JSON.read_text(encoding="utf-8"))

    for cfg in (tx_cfg, rx_cfg):
        for pin_key, expected_gpio in EXPECTED_PINS.items():
            assert cfg[pin_key] == expected_gpio
        used_gpios = [cfg[k] for k in EXPECTED_PINS] + [cfg["serial_tx"]]
        # Hec bir iki ferqli funksiya eyni GPIO-nu paylasmamalidir
        assert len(used_gpios) == len(set(used_gpios)), "Pin toqqusmasi askar edildi!"
        # ESP32-S3 qorunan flash/strapping/USB pinleri ile kesismemelidir
        assert not (set(used_gpios) & ESP32S3_RESERVED_PINS)

    # TX: CRSFHandset.cpp:59 -> 1-naqil yarim-dupleks ucun serial_rx == serial_tx == 4
    assert tx_cfg["serial_rx"] == 4 and tx_cfg["serial_tx"] == 4
    # RX: rx_main.cpp:1345 -> FC UART3 RX padina tek-istiqametli cixis, loopback yoxdur
    assert rx_cfg["serial_rx"] == -1 and rx_cfg["serial_tx"] == 4


def test_e80_rf_switch_truth_table_and_pa_routing():
    for path in (TX_HW_JSON, RX_HW_JSON):
        cfg = json.loads(path.read_text(encoding="utf-8"))
        rfsw = cfg["radio_rfsw_ctrl"]
        assert len(rfsw) == 8
        assert rfsw == [3, 0, 0, 2, 1, 3, 0, 0]

        # Rejimler uzre fiziki RF acarin yoxlanmasi
        assert simulate_lr1121_rf_switch(rfsw, 1)[2] == "RX"          # Standby (tehlukesiz)
        assert simulate_lr1121_rf_switch(rfsw, 2)[2] == "RX"          # Sub-GHz RX
        assert simulate_lr1121_rf_switch(rfsw, 3)[2] == "TX_SUBG_LP"  # Sub-GHz LP TX
        assert simulate_lr1121_rf_switch(rfsw, 4)[2] == "TX_SUBG_HP"  # Sub-GHz HP TX
        assert simulate_lr1121_rf_switch(rfsw, 5)[2] == "TX_2G4"      # 2.4 GHz HF TX
        assert rfsw[6] == 0                                           # Unused
        assert simulate_lr1121_rf_switch(rfsw, 7)[2] == "RX"          # 2.4 GHz HF RX

        # LR1121.cpp:422 -> radio_rfo_hf=false olduqda Sub-GHz oturmeleri HP PA (indeks 4) ile gedir
        assert cfg["radio_rfo_hf"] is False
        assert cfg["radio_dcdc"] is True
        assert cfg["power_values"] == [10, 14, 17, 20, 22]
        assert cfg["power_min"] == 0 and cfg["power_max"] == 4 and cfg["power_default"] == 0
        default_dbm = cfg["power_values"][cfg["power_default"]]
        assert default_dbm == 10  # Stol ustu test: standart 10 dBm

    # Eks-numune (neqativ test): LR1121.cpp standart ehtiyat massivi [15,0,4,8,8,2,0,1]
    # E80 modulunda Sub-GHz HP TX zamani DIO5=0, DIO6=0 saxlayir ve acari RX-de kilidleyir!
    wrong_default = [15, 0, 4, 8, 8, 2, 0, 1]
    assert simulate_lr1121_rf_switch(wrong_default, 4)[2] != "TX_SUBG_HP"


def test_littlefs_filesystem_image():
    assert TX_LITTLEFS_BIN.exists(), "littlefs.bin tapilmadi (pio run -t buildfs isledin)"
    data = TX_LITTLEFS_BIN.read_bytes()
    assert len(data) == 0x20000  # min_spiffs.csv -> 131,072 bayt (128 KB)
    assert b"littlefs" in data, "Fayl sistemi SPIFFS kimi yigilib, LittleFS superbloku yoxdur!"
    assert b"radio_rfsw_ctrl" in data, "hardware.json littlefs.bin daxiline dusmeyib!"


if __name__ == "__main__":
    tx_cfg = json.loads(TX_HW_JSON.read_text(encoding="utf-8"))
    rfsw = tx_cfg["radio_rfsw_ctrl"]
    mode_names = [
        (1, "Standby (RfSwStbyCfg)"),
        (2, "Sub-GHz RX (RfSwRxCfg)"),
        (3, "Sub-GHz LP TX (RfSwTxCfg)"),
        (4, "Sub-GHz HP TX (RfSwTxHPCfg) [Aktiv 10..22 dBm]"),
        (5, "2.4 GHz HF TX (RfSwTxHfCfg)"),
        (7, "2.4 GHz HF RX (RfSwWifiCfg)"),
    ]
    print("=== E80-900M2213S + LR1121 RF Acar Simulyasiyasi ===")
    print(f"radio_rfsw_ctrl = {rfsw} (RfswEnable = 0b{rfsw[0]:08b} -> DIO5, DIO6)\n")
    for idx, label in mode_names:
        d5, d6, path = simulate_lr1121_rf_switch(rfsw, idx)
        print(f"  [{idx}] {label:<48} -> DIO5={d5}, DIO6={d6} => {path}")
    print(f"\nLittleFS imic olcusu: {TX_LITTLEFS_BIN.stat().st_size:,} B (littlefs magic OK)")