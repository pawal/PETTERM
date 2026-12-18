#!/usr/bin/env python3
"""Run PETTERM in a 6502 emulator and check what it does.

The tests assemble the 40-column BASIC build with dasm, load it into a
py65 6502, call its subroutines directly, and look at screen memory and at
the bytes it sends on the (fake) serial line. No interrupts run: the test
plays the part of the serial interrupt and the keyboard.

Needs dasm and py65 (pip install py65). Run from anywhere:
    python3 tests/test_petterm.py
"""
import os
import re
import subprocess
import unittest
from collections import deque

from py65.devices.mpu6502 import MPU

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "build")
PRG = os.path.join(BUILD, "test40.prg")
SYM = os.path.join(BUILD, "test40.sym")

COLS = 40
SCREEN = 0x8000
TRAMPOLINE = 0xC000  # BASIC ROM on a real PET; free RAM in the emulator
SOB = 0x0401

SOH, EOT, ACK, NAK, CAN = 0x01, 0x04, 0x06, 0x15, 0x18
CLR_HOME = 0xF0  # PETTERM's code for the CLR/HOME (menu) key


def assemble():
    os.makedirs(BUILD, exist_ok=True)
    r = subprocess.run(
        ["dasm", "petterm.s", "-DBASIC", "-f1", "-o" + PRG, "-s" + SYM],
        cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(PRG):
        raise RuntimeError("dasm failed:\n" + r.stdout + r.stderr)
    syms = {}
    with open(SYM) as f:
        for line in f:
            m = re.match(r"^(\w+)\s+\$?([0-9a-fA-F]+)\s", line)
            if m:
                syms[m.group(1)] = int(m.group(2), 16)
    with open(PRG, "rb") as f:
        return f.read(), syms


IMAGE, SYMS = assemble()


class Pet:
    """The assembled PETTERM in a 6502, with a fake serial line and keyboard."""

    def __init__(self):
        self.mpu = MPU()
        self.mem = self.mpu.memory
        self.load = IMAGE[0] | IMAGE[1] << 8
        self.mem[self.load:self.load + len(IMAGE) - 2] = IMAGE[2:]
        self.rx = deque()  # bytes the host sent that are not in RXBUF yet
        self.tx = []       # bytes PETTERM sent
        self.host = None   # called with each byte PETTERM sends
        self.a = {k: SYMS[k] for k in (
            "TXNEW", "TXBYTE", "RXBUFW", "RXBUFR", "RXBUF")}
        self.poke("SP", 0xEE)  # stack depth XERROR/exit unwind to

    # memory -------------------------------------------------------------
    def peek(self, name):
        return self.mem[SYMS[name]]

    def poke(self, name, value):
        self.mem[SYMS[name]] = value & 0xFF

    def word(self, addr):
        return self.mem[addr] | self.mem[addr + 1] << 8

    def read(self, addr, n):
        return bytes(self.mem[addr:addr + n])

    def write(self, addr, data):
        self.mem[addr:addr + len(data)] = data

    # running ------------------------------------------------------------
    def step(self):
        m, a = self.mem, self.a
        if m[a["TXNEW"]] == 0xFF:  # a byte is queued to send: "send" it
            m[a["TXNEW"]] = 0
            b = m[a["TXBYTE"]]
            self.tx.append(b)
            if self.host:
                self.host(b)
        if self.rx:  # deliver one received byte, like the RX interrupt
            w, r = m[a["RXBUFW"]], m[a["RXBUFR"]]
            if (w + 1) & 0xFF != r:
                m[a["RXBUF"] + w] = self.rx.popleft()
                m[a["RXBUFW"]] = (w + 1) & 0xFF
        self.mpu.step()

    def run(self, until, max_steps=2_000_000):
        for _ in range(max_steps):
            if until():
                return
            self.step()
        raise AssertionError("still running after %d steps (PC=$%04X)"
                             % (max_steps, self.mpu.pc))

    def call(self, label, a=0, until=None, max_steps=2_000_000):
        """JSR to a label and run until it returns (or `until` is true)."""
        target = SYMS[label]
        self.write(TRAMPOLINE, bytes([0x20, target & 0xFF, target >> 8]))
        self.mpu.pc = TRAMPOLINE
        self.mpu.sp = 0xF0
        self.mpu.a = a
        done = lambda: self.mpu.pc == TRAMPOLINE + 3
        self.run(lambda: done() or (until is not None and until()), max_steps)

    def press(self, key):
        self.poke("KBDBYTE", key)
        self.poke("KBDNEW", 0xFF)

    # terminal -----------------------------------------------------------
    def terminal(self):
        """Empty screen, cursor home, uppercase mode, no escape code open."""
        for name in ("COL", "ROW", "DLYSCROLL", "ANSIIN", "ANSIINOS",
                     "ANSISTKI", "ATTR", "MODE1"):
            self.poke(name, 0)
        self.mem[SYMS["CURLOC"]] = SCREEN & 0xFF
        self.mem[SYMS["CURLOC"] + 1] = SCREEN >> 8
        self.call("CASEINIT")
        self.call("CLRSCR")

    def send(self, text):
        """The host sends text; it goes through the ANSI parser."""
        for ch in text.encode("latin-1"):
            self.call("ANSICH", a=ch)

    def row(self, r):
        """Screen row as text (uppercase mode), trailing spaces removed."""
        codes = self.read(SCREEN + r * COLS, COLS)
        return "".join(screen_char(c) for c in codes).rstrip()


def screen_char(code):
    if code == 0:
        return "@"
    if 1 <= code <= 26:
        return chr(code + 0x40)
    if 0x20 <= code <= 0x3F:
        return chr(code)
    return "?"


# 40 printable characters: exactly one screen line
LINE = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789:;<="


class ScreenTest(unittest.TestCase):
    def setUp(self):
        self.pet = Pet()
        self.pet.terminal()

    def test_plain_text(self):
        self.pet.send("HELLO 123\r\nNEXT")
        self.assertEqual(self.pet.row(0), "HELLO 123")
        self.assertEqual(self.pet.row(1), "NEXT")

    def test_uppercase_z(self):
        # 'Z' fell through to the table and showed a graphics character
        self.pet.send("AZaz")
        self.assertEqual(self.pet.row(0), "AZAZ")

    def test_title_ended_by_bel(self):
        # Used to hide all further output: only ESC \ ended a title
        self.pet.send("\x1b]0;my title\x07HELLO")
        self.assertEqual(self.pet.row(0), "HELLO")

    def test_title_ended_by_st_keeps_next_char(self):
        self.pet.send("\x1b]0;my title\x1b\\HI")
        self.assertEqual(self.pet.row(0), "HI")

    def test_lone_st_does_not_hide_output(self):
        self.pet.send("\x1b\\HI")
        self.assertEqual(self.pet.row(0), "HI")

    def test_insert_char_stays_in_line(self):
        # The last character used to land in column 0 of the next line
        self.pet.send(LINE + "NEXT\x1b[1;1H\x1b[@")
        self.assertEqual(self.pet.row(0), " " + LINE[:39])
        self.assertEqual(self.pet.row(1), "NEXT")

    def test_insert_more_than_room(self):
        self.pet.send(LINE + "NEXT\x1b[1;36H\x1b[10@")
        self.assertEqual(self.pet.row(0), LINE[:35])
        self.assertEqual(self.pet.row(1), "NEXT")

    def test_delete_chars_in_middle(self):
        self.pet.send("ABCDEF\x1b[1;2H\x1b[2P")
        self.assertEqual(self.pet.row(0), "ADEF")

    def test_delete_char_at_last_column(self):
        # Used to shift the next ~6 lines one place left
        self.pet.send(LINE + "NEXT\r\nMORE\x1b[1;40H\x1b[P")
        self.assertEqual(self.pet.row(0), LINE[:39])
        self.assertEqual(self.pet.row(1), "NEXT")
        self.assertEqual(self.pet.row(2), "MORE")

    def test_delete_more_than_room(self):
        self.pet.send(LINE + "NEXT\x1b[1;36H\x1b[10P")
        self.assertEqual(self.pet.row(0), LINE[:35])
        self.assertEqual(self.pet.row(1), "NEXT")

    def test_vertical_absolute_keeps_column(self):
        # ESC[nd (vpa in the ansi terminfo) moved one column left
        self.pet.send("\x1b[3;11H\x1b[6dX")
        self.assertEqual(self.pet.row(5), " " * 10 + "X")

    def test_horizontal_absolute_keeps_row(self):
        self.pet.send("\x1b[3;1H\x1b[11`X")
        self.assertEqual(self.pet.row(2), " " * 10 + "X")


class MenuTest(unittest.TestCase):
    def test_exit_returns_to_basic_at_once(self):
        # [X] used to wait for one more key and send it to the host
        pet = Pet()
        pet.press(ord("X"))
        pet.call("INIT", max_steps=500_000)
        self.assertEqual(pet.tx, [])


# XMODEM ------------------------------------------------------------------

def crc16(data):
    crc = 0
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
    return crc


def packet(n, data, complement=None):
    data = data.ljust(128, b"\x1a")
    c = crc16(data)
    inv = (~n & 0xFF) if complement is None else complement
    return bytes([SOH, n & 0xFF, inv]) + data + bytes([c >> 8, c & 0xFF])


def packets(data):
    return [packet(i + 1, data[i * 128:(i + 1) * 128])
            for i in range((len(data) + 127) // 128)]


def basic_program(count):
    """A tokenized BASIC program at $0401: `count` REM lines, 26 bytes each."""
    out, addr = bytearray(), SOB
    for i in range(1, count + 1):
        body = b"\x8f" + b"LINE %02d PADDING TEXT" % i  # $8F = REM
        nxt = addr + 4 + len(body) + 1
        out += bytes([nxt & 0xFF, nxt >> 8, i * 10, 0]) + body + b"\x00"
        addr = nxt
    return bytes(out + b"\x00\x00")


PROGRAM = basic_program(8)  # 210 bytes: two XMODEM blocks with the address


class Sender:
    """The host side of an XMODEM send: answers PETTERM's C / NAK / ACK."""

    def __init__(self, pet, pkts, first_try=None):
        self.pet, self.pkts = pet, list(pkts) + [bytes([EOT])]
        self.first_try = dict(first_try or {})  # index -> damaged packet
        self.i = 0
        pet.host = self.reply

    def reply(self, b):
        if b == ACK:
            self.i += 1
        elif b not in (ord("C"), NAK):
            return
        if self.i < len(self.pkts):
            self.pet.rx.extend(self.first_try.pop(self.i, self.pkts[self.i]))


class Receiver:
    """The host side of an XMODEM receive: checks each block and ACKs it."""

    def __init__(self, pet):
        self.pet, self.buf, self.data, self.done = pet, bytearray(), bytearray(), False
        pet.host = self.reply
        pet.rx.append(ord("C"))

    def reply(self, b):
        if not self.buf and b == EOT:
            self.done = True
            self.pet.rx.append(ACK)
            return
        self.buf.append(b)
        if len(self.buf) == 133:
            p, self.buf = bytes(self.buf), bytearray()
            assert p[0] == SOH and p[1] ^ p[2] == 0xFF, p[:3]
            assert crc16(p[3:131]) == p[131] << 8 | p[132], "bad CRC"
            self.data += p[3:131]
            self.pet.rx.append(ACK)


class XmodemTest(unittest.TestCase):
    def setUp(self):
        self.pet = Pet()

    def load(self, pkts, first_try=None):
        Sender(self.pet, pkts, first_try)
        self.pet.poke("LOADB", 1)
        self.pet.press(ord(" "))  # "hit any key when sender is ready"
        self.pet.call("SAVELOAD", until=lambda: CAN in self.pet.tx)

    def assert_loaded(self):
        pet = self.pet
        self.assertNotIn(CAN, pet.tx)
        self.assertEqual(pet.read(SOB, len(PROGRAM)), PROGRAM)
        sov = pet.word(SYMS["BAS4_SOV"])  # BASIC's start of variables
        self.assertGreaterEqual(sov, SOB + len(PROGRAM))
        self.assertLess(sov, SOB + len(PROGRAM) + 128)  # only padding past it

    def test_load(self):
        self.load(packets(b"\x01\x04" + PROGRAM))
        self.assert_loaded()

    def test_load_repeated_block_is_stored_once(self):
        # Sender missed our ACK and sends block 1 again
        p = packets(b"\x01\x04" + PROGRAM)
        self.load([p[0], p[0], p[1]])
        self.assert_loaded()

    def test_load_bad_crc_is_retried(self):
        p = packets(b"\x01\x04" + PROGRAM)
        bad = bytearray(p[1])
        bad[10] ^= 0xFF
        self.load(p, first_try={1: bytes(bad)})
        self.assertIn(NAK, self.pet.tx)
        self.assert_loaded()

    def test_load_damaged_header_is_retried(self):
        p = packets(b"\x01\x04" + PROGRAM)
        self.load(p, first_try={1: packet(2, p[1][3:131], complement=0x00)})
        self.assertIn(NAK, self.pet.tx)
        self.assert_loaded()

    def test_load_too_big_stops_before_petterm(self):
        myorg = SYMS["MYORG"]
        code = self.pet.read(myorg, 256)
        self.load(packets(b"\x01\x04" + b"\x55" * (myorg - SOB + 300)))
        self.assertIn(CAN, self.pet.tx)
        self.assertEqual(self.pet.read(myorg, 256), code)

    def test_clr_home_cancels_waiting_load(self):
        pet = self.pet
        pet.poke("LOADB", 1)
        pet.press(ord(" "))
        pet.call("SAVELOAD", until=lambda: pet.tx == [ord("C")])
        pet.press(CLR_HOME)  # nobody is sending: cancel from the keyboard
        pet.run(lambda: CAN in pet.tx)

    def test_save(self):
        pet = self.pet
        pet.write(SOB, PROGRAM)
        pet.poke("SAVEB", 1)
        r = Receiver(pet)
        pet.call("SAVELOAD")
        self.assertTrue(r.done)
        self.assertEqual(bytes(r.data[:2 + len(PROGRAM)]), b"\x01\x04" + PROGRAM)

    def test_save_cancelled_by_receiver_stops(self):
        # Used to keep sending and then hang waiting for an ACK
        pet = self.pet
        pet.write(SOB, PROGRAM)
        pet.poke("SAVEB", 1)
        pet.rx.append(CAN)
        pet.call("SAVELOAD", until=lambda: CAN in pet.tx)
        self.assertNotIn(SOH, pet.tx)


if __name__ == "__main__":
    unittest.main()
