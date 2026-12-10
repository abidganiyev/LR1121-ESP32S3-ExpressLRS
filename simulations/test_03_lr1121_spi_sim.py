import re
import struct
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKETCH_CPP = REPO_ROOT / "spi_test_sketch" / "src" / "main.cpp"
SKETCH_BIN = (
    REPO_ROOT
    / "spi_test_sketch"
    / ".pio"
    / "build"
    / "esp32s3_lr1121_spi_test"
    / "firmware.bin"
)

# Semtech LR1121 Sistem Opcode-lari
OPCODE_GET_STATUS = 0x0100
OPCODE_GET_VERSION = 0x0101
OPCODE_GET_ERRORS = 0x010D
OPCODE_CLEAR_ERRORS = 0x010E
OPCODE_SET_STANDBY = 0x011C

ERR_LF_RC_CALIB = 1 << 0       # 0x0001
ERR_HF_XOSC_START = 1 << 5     # 0x0020 - 32 MHz XOSC kvars xetasi!


class VirtualLR1121Chip:
    """
    Semtech LR1121 SPI dovlet masininin mikrosaniye deqiqliyinde emulyatoru.
    - NRESET sonrasi BUSY ~230,000 us yuksek qalir.
    - NSS qalxdigdan sonra BUSY t_busy_delay_us (1.5 us) gecikme ile yukselir.
    - BUSY=1 iken NSS asagi cekilerse emr redd edilir ve CMD_FAIL (0) yazilir.
    """

    def __init__(
        self,
        hw_ver: int = 0x22,
        fw_type: int = 0xF3,
        fw_ver: int = 0x0104,
        bootloader_mode: bool = False,
        xosc_fault: bool = False,
    ):
        self.hw_ver = hw_ver
        self.fw_type = 0xDF if bootloader_mode else fw_type
        self.fw_ver = fw_ver
        self.is_flash = 0 if bootloader_mode else 1
        self.xosc_fault = xosc_fault

        self.t_us: float = 0.0
        self.busy_rise_us: float = 0.0
        self.busy_fall_us: float = 0.0
        self.t_busy_delay_us: float = 1.5

        self.cmd_status: int = 0x2  # CMD_OK
        self.irq_status: int = 0
        self.reset_src: int = 0x1   # POR
        self.chip_mode: int = 0x1   # STDBY_RC
        self.error_stat: int = ERR_LF_RC_CALIB
        self.response_queue: list[int] | None = None
        self.wire_time_us: float = 0.0

    def _pack_stat1(self, cmd_stat_override: int | None = None) -> int:
        cs = self.cmd_status if cmd_stat_override is None else cmd_stat_override
        irq_bit = 1 if self.irq_status != 0 else 0
        return ((cs & 0x07) << 1) | irq_bit

    def _pack_stat2(self) -> int:
        return ((self.reset_src & 0x0F) << 4) | ((self.chip_mode & 0x07) << 1) | (self.is_flash & 0x01)

    @property
    def busy_pin(self) -> int:
        return 1 if (self.busy_rise_us <= self.t_us < self.busy_fall_us) else 0

    def advance_us(self, dt_us: float) -> None:
        self.t_us += dt_us

    def pulse_nreset(self, low_us: float = 2000.0) -> None:
        self.t_us += low_us
        boot_duration = 15000.0 if self.is_flash == 0 else 230000.0
        self.busy_rise_us = self.t_us + 0.5
        self.busy_fall_us = self.t_us + boot_duration
        self.reset_src = 0x2  # EXTERNAL NRESET
        self.chip_mode = 0x0 if self.is_flash == 0 else 0x1  # STDBY_RC
        self.cmd_status = 0x2
        self.error_stat = ERR_LF_RC_CALIB
        self.response_queue = None

    def spi_frame(self, mosi: list[int], spi_hz: int) -> list[int]:
        frame_wire_us = (len(mosi) * 8 * 1_000_000.0) / float(spi_hz)
        self.wire_time_us += frame_wire_us

        # BUSY yuksek iken NSS asagi cekilerse SPI emri pozulur -> CMD_FAIL!
        if self.busy_pin == 1:
            self.t_us += frame_wire_us
            self.cmd_status = 0x0  # CMD_FAIL
            self.response_queue = None
            return [0x00] * len(mosi)

        # 2-ci SPI tranzaksiyasi: NOP (0x00) saatlama ile hazirlanmis cavabin oxunmasi
        if self.response_queue is not None and all(b == 0x00 for b in mosi):
            miso = [self._pack_stat1(0x3)] + self.response_queue
            if len(miso) < len(mosi):
                miso += [0x00] * (len(mosi) - len(miso))
            miso = miso[: len(mosi)]
            self.response_queue = None
            self.cmd_status = 0x2  # Oxunduqdan sonra CMD_OK
            self.t_us += frame_wire_us
            self.busy_rise_us = self.t_us + self.t_busy_delay_us
            self.busy_fall_us = self.busy_rise_us + 2.0
            return miso

        # 1-ci SPI tranzaksiyasi: Emr basligi (Opcode MSB, Opcode LSB + parametrler)
        s1 = self._pack_stat1()
        s2 = self._pack_stat2()
        opcode = (mosi[0] << 8) | mosi[1]
        params = mosi[2:]
        self.t_us += frame_wire_us

        if opcode == OPCODE_GET_STATUS:
            irq_bytes = [
                (self.irq_status >> 24) & 0xFF,
                (self.irq_status >> 16) & 0xFF,
                (self.irq_status >> 8) & 0xFF,
                self.irq_status & 0xFF,
            ]
            full = [s1, s2] + irq_bytes
            self.cmd_status = 0x2
            self.busy_rise_us = self.t_us + self.t_busy_delay_us
            self.busy_fall_us = self.busy_rise_us + 3.0
            return (full + [0x00] * len(mosi))[: len(mosi)]

        exec_us = 10.0
        if opcode == OPCODE_GET_VERSION:
            self.response_queue = [
                self.hw_ver,
                self.fw_type,
                (self.fw_ver >> 8) & 0xFF,
                self.fw_ver & 0xFF,
            ]
            self.cmd_status = 0x3  # CMD_DAT
            exec_us = 18.0
        elif opcode == OPCODE_GET_ERRORS:
            self.response_queue = [(self.error_stat >> 8) & 0xFF, self.error_stat & 0xFF]
            self.cmd_status = 0x3  # CMD_DAT
            exec_us = 12.0
        elif opcode == OPCODE_CLEAR_ERRORS:
            self.error_stat = 0x0000
            self.reset_src = 0x0  # CLEARED
            self.cmd_status = 0x2
            exec_us = 10.0
        elif opcode == OPCODE_SET_STANDBY:
            if len(params) != 1 or params[0] not in (0x00, 0x01):
                self.cmd_status = 0x1  # CMD_PERR
                exec_us = 8.0
            elif params[0] == 0x00:
                self.chip_mode = 0x1  # STDBY_RC
                self.cmd_status = 0x2
                exec_us = 15.0
            else:
                if self.xosc_fault:
                    self.error_stat |= ERR_HF_XOSC_START  # Bit 5 = 0x0020
                    self.chip_mode = 0x1  # STDBY_RC-de qalir
                    self.cmd_status = 0x0  # CMD_FAIL
                    exec_us = 350.0
                else:
                    self.chip_mode = 0x2  # STDBY_XOSC (32 MHz kvars aktiv)
                    self.cmd_status = 0x2
                    exec_us = 120.0
        else:
            self.cmd_status = 0x1  # CMD_PERR

        self.busy_rise_us = self.t_us + self.t_busy_delay_us
        self.busy_fall_us = self.busy_rise_us + exec_us
        return ([s1, s2] + [0x00] * len(params))[: len(mosi)]


@dataclass
class HostTestResult:
    spi_hz: int
    reset_busy_us: float
    seq_elapsed_us: float
    wire_only_us: float
    ver_resp: list[int]
    err1_resp: list[int]
    clr_stat: list[int]
    stby_stat: list[int]
    err2_resp: list[int]
    status_resp: list[int]


class HostSpiDriver:
    """spi_test_sketch/src/main.cpp daxilindeki 4 funksiyanin bire-bir host ekvivalenti."""

    def __init__(self, chip: VirtualLR1121Chip, spi_hz: int, settle_us: float = 3.0):
        self.chip = chip
        self.spi_hz = spi_hz
        self.settle_us = settle_us
        self.last_stat1 = 0
        self.last_stat2 = 0

    def lr_reset(self) -> None:
        self.chip.pulse_nreset(2000.0)
        self.chip.advance_us(self.settle_us)

    def lr_wait_busy(self, timeout_us: float) -> bool:
        waited = 0.0
        step = 0.5
        while self.chip.busy_pin == 1:
            if waited >= timeout_us:
                return False
            self.chip.advance_us(step)
            waited += step
        return True

    def lr_write(self, opcode: int, params: list[int] | None = None) -> bool:
        if not self.lr_wait_busy(10000.0):
            return False
        payload = [(opcode >> 8) & 0xFF, opcode & 0xFF] + (params or [])
        miso = self.chip.spi_frame(payload, self.spi_hz)
        self.last_stat1, self.last_stat2 = miso[0], miso[1]
        self.chip.advance_us(self.settle_us)
        return True

    def lr_read(self, opcode: int, params: list[int] | None, out_len: int) -> list[int]:
        if opcode == OPCODE_GET_STATUS:
            assert self.lr_wait_busy(10000.0)
            frame = [(opcode >> 8) & 0xFF, opcode & 0xFF] + [0x00] * (out_len - 2)
            out = self.chip.spi_frame(frame, self.spi_hz)
            self.chip.advance_us(self.settle_us)
            self.last_stat1, self.last_stat2 = out[0], out[1]
            return out

        assert self.lr_write(opcode, params)
        assert self.lr_wait_busy(10000.0)
        out = self.chip.spi_frame([0x00] * out_len, self.spi_hz)
        self.chip.advance_us(self.settle_us)
        return out


def execute_full_sequence(chip: VirtualLR1121Chip, spi_hz: int) -> HostTestResult:
    drv = HostSpiDriver(chip, spi_hz=spi_hz, settle_us=3.0)
    t0 = chip.t_us
    drv.lr_reset()
    assert drv.lr_wait_busy(500000.0)
    reset_busy_us = chip.t_us - (t0 + 2000.0)

    chip.wire_time_us = 0.0
    t_seq0 = chip.t_us

    ver = drv.lr_read(OPCODE_GET_VERSION, None, 5)
    err1 = drv.lr_read(OPCODE_GET_ERRORS, None, 3)

    assert drv.lr_write(OPCODE_CLEAR_ERRORS)
    assert drv.lr_wait_busy(10000.0)
    clr_stat = [drv.last_stat1, drv.last_stat2]

    assert drv.lr_write(OPCODE_SET_STANDBY, [0x01])
    assert drv.lr_wait_busy(10000.0)
    stby_stat = [drv.last_stat1, drv.last_stat2]

    err2 = drv.lr_read(OPCODE_GET_ERRORS, None, 3)
    stat = drv.lr_read(OPCODE_GET_STATUS, None, 6)
    seq_elapsed = chip.t_us - t_seq0

    return HostTestResult(
        spi_hz=spi_hz,
        reset_busy_us=reset_busy_us,
        seq_elapsed_us=seq_elapsed,
        wire_only_us=chip.wire_time_us,
        ver_resp=ver,
        err1_resp=err1,
        clr_stat=clr_stat,
        stby_stat=stby_stat,
        err2_resp=err2,
        status_resp=stat,
    )


def decode_stat1_stat2(s1: int, s2: int) -> dict:
    return {
        "cmd_status": (s1 >> 1) & 0x07,
        "irq_active": s1 & 0x01,
        "reset_src": (s2 >> 4) & 0x0F,
        "chip_mode": (s2 >> 1) & 0x07,
        "is_flash": s2 & 0x01,
    }


def test_compiled_spi_sketch_binary_and_sources():
    assert SKETCH_CPP.exists() and SKETCH_BIN.exists()
    code = SKETCH_CPP.read_text(encoding="utf-8")
    for fn in ("lr_reset", "lr_wait_busy", "lr_write", "lr_read"):
        assert re.search(rf"\b{fn}\s*\(", code), f"{fn}() funksiyasi main.cpp-de tapilmadi!"
    for freq in ("16000000UL", "4000000UL"):
        assert freq in code

    hdr = SKETCH_BIN.read_bytes()[:8]
    magic, _, _, spi_speed_size, _ = struct.unpack("<BBBBI", hdr)
    assert magic == 0xE9
    assert ((spi_speed_size >> 4) & 0x0F) == 0x2  # 4MB flash basligi


def test_full_sequence_16mhz_and_4mhz_comparison():
    r16 = execute_full_sequence(VirtualLR1121Chip(fw_type=0xF3, fw_ver=0x0104), 16_000_000)
    r4 = execute_full_sequence(VirtualLR1121Chip(fw_type=0xF3, fw_ver=0x0104), 4_000_000)

    # Her iki tezlikde oxunan registr cavablari tam eyni olmalidir
    assert r16.ver_resp == r4.ver_resp == [0x06, 0x22, 0xF3, 0x01, 0x04]
    assert r16.err1_resp == [0x06, 0x00, 0x01]  # ClearErrors oncesi 0x0001
    assert r16.err2_resp == [0x06, 0x00, 0x00]  # ClearErrors + XOSC sonrasi 0x0000
    assert r16.status_resp == r4.status_resp

    # 16 MHz SPI xett oturmesi 4 MHz-den deqiq 4 defe suretlidir (14.0 us vs 56.0 us)
    assert abs(r16.wire_only_us * 4.0 - r4.wire_only_us) < 1e-6
    assert r16.seq_elapsed_us < r4.seq_elapsed_us
    assert 229000.0 <= r16.reset_busy_us <= 231000.0


def test_two_phase_read_and_stat1_stat2_decoding():
    res = execute_full_sequence(VirtualLR1121Chip(fw_type=0x03, fw_ver=0x0103), 16_000_000)
    assert res.ver_resp[1:] == [0x22, 0x03, 0x01, 0x03]  # Zavod LR1121 (type=0x03)

    # ClearErrors zamani qayidan evvelki Stat2-de ResetSrc = 2 (EXTERNAL NRESET), Mode = 1 (STDBY_RC)
    before_clr = decode_stat1_stat2(res.clr_stat[0], res.clr_stat[1])
    assert before_clr["reset_src"] == 0x2 and before_clr["chip_mode"] == 0x1

    # Yekun GetStatus: Cmd = 2 (CMD_OK), ResetSrc = 0 (CLEARED), ChipMode = 2 (STDBY_XOSC), Flash = 1
    final_dec = decode_stat1_stat2(res.status_resp[0], res.status_resp[1])
    assert final_dec == {
        "cmd_status": 0x2,
        "irq_active": 0x0,
        "reset_src": 0x0,
        "chip_mode": 0x2,
        "is_flash": 0x1,
    }


def test_xosc_crystal_failure_sets_hf_xosc_start_err_bit5():
    chip = VirtualLR1121Chip(xosc_fault=True)
    res = execute_full_sequence(chip, 16_000_000)
    err_after = (res.err2_resp[1] << 8) | res.err2_resp[2]
    assert (err_after & ERR_HF_XOSC_START) == 0x0020  # Bit 5: HF_XOSC_START_ERR!
    final_dec = decode_stat1_stat2(res.status_resp[0], res.status_resp[1])
    assert final_dec["chip_mode"] == 0x1  # Kvars islemeyende STDBY_RC-de qalir


def test_bootloader_mode_detection():
    chip = VirtualLR1121Chip(bootloader_mode=True)
    drv = HostSpiDriver(chip, spi_hz=16_000_000)
    drv.lr_reset()
    assert drv.lr_wait_busy(500000.0)
    ver = drv.lr_read(OPCODE_GET_VERSION, None, 5)
    stat = drv.lr_read(OPCODE_GET_STATUS, None, 6)
    assert ver[2] == 0xDF  # Bootloader type
    assert decode_stat1_stat2(stat[0], stat[1])["is_flash"] == 0  # Stat2[0] = 0 (Bootloader)


def test_busy_delayed_rise_and_violation_behavior():
    # NSS qalxandan sonra settle gozlemeden (settle_us=0) derhal BUSY yoxlamaq tehlukelidir:
    chip = VirtualLR1121Chip()
    chip.pulse_nreset()
    chip.advance_us(231000.0)  # Reset bitdi

    # 1-ci faza GetVersion gonderilir (NSS qalxanda t_busy_delay = 1.5 us sonra BUSY qalxacaq)
    chip.spi_frame([0x01, 0x01], 16_000_000)
    # 0.2 us sonra yoxladiqda BUSY hele 0 gorunur (gecikmeli qalxma!)
    chip.advance_us(0.2)
    assert chip.busy_pin == 0

    # 2.0 us sonra BUSY artiq 1-dir; bu anda NSS asagi cekilerse emr pozulur -> CMD_FAIL (0)
    chip.advance_us(1.8)
    assert chip.busy_pin == 1
    bad_resp = chip.spi_frame([0x00, 0x00, 0x00, 0x00, 0x00], 16_000_000)
    assert bad_resp == [0, 0, 0, 0, 0]
    assert chip.cmd_status == 0x0  # CMD_FAIL


if __name__ == "__main__":
    r16 = execute_full_sequence(VirtualLR1121Chip(fw_type=0xF3, fw_ver=0x0104), 16_000_000)
    r4 = execute_full_sequence(VirtualLR1121Chip(fw_type=0xF3, fw_ver=0x0104), 4_000_000)

    def hx(b: list[int]) -> str:
        return " ".join(f"{x:02X}" for x in b)

    print("=== Virtual LR1121 SPI Test Eskizi Simulyasiyasi (Serial Cixisi) ===")
    for r in (r16, r4):
        dec = decode_stat1_stat2(r.status_resp[0], r.status_resp[1])
        print(f"\n--- SPI Tezliyi: {r.spi_hz // 1_000_000} MHz ---")
        print(f"  [1] Reset BUSY muddeti     : {r.reset_busy_us:.1f} us ({r.reset_busy_us/1000:.2f} ms)")
        print(f"  [2] GetVersion (0x0101)    : {hx(r.ver_resp)} -> HW=0x{r.ver_resp[1]:02X}, Type=0x{r.ver_resp[2]:02X}, FW=0x{(r.ver_resp[3]<<8)|r.ver_resp[4]:04X}")
        print(f"  [3] GetErrors #1 (0x010D)  : {hx(r.err1_resp)} -> ErrorStat=0x{(r.err1_resp[1]<<8)|r.err1_resp[2]:04X}")
        print(f"  [4] ClearErrors (0x010E)   : MISO Stat=[{hx(r.clr_stat)}]")
        print(f"  [5] SetStandby(XOSC=0x01)  : MISO Stat=[{hx(r.stby_stat)}]")
        print(f"  [6] GetErrors #2 (0x010D)  : {hx(r.err2_resp)} -> ErrorStat=0x{(r.err2_resp[1]<<8)|r.err2_resp[2]:04X} (TEMIZ)")
        print(f"  [7] GetStatus (0x0100)     : {hx(r.status_resp)} -> Cmd={dec['cmd_status']} (CMD_OK), Mode={dec['chip_mode']} (STDBY_XOSC), Reset={dec['reset_src']} (CLEARED), Flash={dec['is_flash']}")
        print(f"  Xalis SPI naqil vaxti      : {r.wire_only_us:.1f} us | Umumi ardicilliq: {r.seq_elapsed_us:.1f} us")

    print("\n=== GetVersion (0x0101) 2-Fazali Mentiq Analizatoru Zaman Diaqrami ===")
    print("NSS  : ──┐        ┌───────────────────┐                     ┌───")
    print("         └────────┘                   └─────────────────────┘   ")
    print("SCK  : ___||||||||_____________________|||||||||||||||||||||____")
    print("MOSI : ---[01][01]---------------------[00][00][00][00][00]-----")
    print("MISO : ---[S1][S2]---------------------[06][22][F3][01][04]-----")
    print("BUSY : ─────────────┐               ┌───────────────────────────")
    print("       _(t_BUSY)____└───(18.0 us)───┘                           ")