# Changelog

## 0.7.1 (fork: [pawal/PETTERM](https://github.com/pawal/PETTERM))

Bug fixes, found and made with the help of an LLM (Claude):

- XMODEM never worked in the BASIC builds at $0960 (default and 8K): their
  variables sat at $1AFF, inside the program, on top of the CRC table.
  Variables now follow the code, the 133-byte packet buffer is in cassette
  buffer #1 ($027A), and the build fails if they would pass the top of RAM.
- [X] EXIT returns to BASIC at once. It used to wait for the next key, and
  send that key to the host first.
- XMODEM load: a repeated block (sender missed our ACK) is ACKed and skipped
  instead of stored twice; the last block is no longer stored twice; a damaged
  block header is NAKed. Loads always start at $0401 and stop with an error
  before they would overwrite PETTERM.
- XMODEM load and save: CLR/HOME cancels. Every error sends CAN CAN, waits for
  a key and returns to the menu (they used to hang).
- BASIC's end-of-program pointers are set right after a load. The old check at
  exit looked only at the low byte and missed 1 load in 256.
- ANSI: OS strings (window titles) end on BEL as well as ESC \\, and a stray
  ESC \\ no longer hides all further output.
- ANSI: insert/delete characters (`ESC[n@`, `ESC[nP`) stay within the line.
  `ESC[nd` and ``ESC[n` `` no longer move the cursor one column/row too far.
- Uppercase Z (and lowercase z in inverse mode) display correctly.
- README: correct SYS addresses for the 8K (2400) and 32K (20480) builds.
- `tests/test_petterm.py` runs PETTERM in a 6502 emulator (`make test`).

## 0.7.0

This version now uses the XMODEM protocol to SAVE/LOAD BASIC programs over
serial! By Adam Whitney (K0FFY) - 2022

It is currently written to use XMODEM-CRC, for which each block contains 128
bytes of data with a 16-bit CRC at the end.

## 0.6.1

- Rewrote the RESETVIA and KRESETIO subroutines into a new and clean RESETIO
  subroutine, stripping down to only the essential VIA and PIA reset sequence
  and values.
- Cleaned up the source code formatting for a consistent indentation using tabs.

## 0.6.0

This version adds the option to Exit to BASIC and also SAVE/LOAD BASIC programs
over serial. By Adam Whitney (K0FFY) - 2022

- Added menu options and support for sending or receiving BASIC programs.
  *(This transfer format was replaced by XMODEM in 0.7.0.)*

  The SAVE BASIC PROGRAM option will send the current in-memory BASIC program
  over the serial connection with a header of the following bytes:

      0x00 0x00 0x00 0x53 (S) 0x41 (A) 0x56 (V) 0x45 (E) 0x00

  followed immediately by a program name entered in PETTERM terminated with a
  value of 0x00.

  After the program name string will follow two bytes giving the starting
  address of the BASIC program ($0401 on the Commodore PET), and then finally
  the remainder of the BASIC program stored in the Commodore's memory.

  For example, let's assume the following BASIC program is currently in memory:

      10 PRINT"HI"

  Let's also say the user enters a program name of "HELLO" when saving in
  PETTERM. The SAVE BASIC PROGRAM option will then send the following data
  over serial:

      0x00 0x00 0x00 0x53 0x41 0x56 0x45 0x00
      0x48 0x45 0x4c 0x4c 0x4f 0x00 0x01 0x04
      0x0b 0x04 0x0a 0x00 0x99 0x22 0x48 0x49
      0x22 0x00 0x00

  This is the "000SAVE0" header followed by the program name of "HELLO0".
  After that is the entire contents of the BASIC program, including the first
  two bytes denoting the starting address of $0401 (the start of BASIC on the
  PET), which would be the same bytes saved if this program were written to
  tape or disk.

  The LOAD BASIC PROGRAM option will wait to receive data over the serial
  connection, and then write each byte received to the start of BASIC address
  ($0401 on the PET) until all bytes have been received and stored according
  to the two bytes that specify the memory pointer to the final byte of the
  BASIC code.

  For example, if the 10 PRINT"HI" program from above was loaded using this
  option, then the following bytes would be written to the PET's memory
  starting at address $0401:

      Memory Address: 0401 0402 0403 0404 0405 0406 0407 0408 0409 040a 040b
      Data:           0x0b 0x04 0x0a 0x00 0x99 0x22 0x48 0x49 0x22 0x00 0x00

  The user can exit the LOAD BASIC PROGRAM option at any point by pressing the
  CLR/HOME key.

  Note: The Makefile was modified to build versions of PETTERM that both
  include and do not include these new options. The Makefile also now includes
  options to utilize higher memory portions of 8K, 16K, and 32K PET. These high
  memory versions omit the BASIC loader program, requiring the user to run the
  "SYS" command themselves.
- Included a POSIX C program and Makefile in the test folder that can be used
  for the SAVE BASIC and LOAD BASIC options. *(Not in this repository.)*
- Added an EXIT option to allow the user to exit PETTERM and return to BASIC,
  which was needed to support the LOAD BASIC PROGRAM option.

  To support the EXIT option to return to BASIC, the memory location of this
  program was shifted to starting address of $0C80 (SYS 3200). The program
  extends from this address to memory below the beginning of top of 8K memory
  at $2000, so this should function correctly on 8k PETs.

  The starting address of $0C80 also means that the current maximum size of
  the BASIC programs supported is 2,375 bytes unless you use one of the
  "higher memory" versions (see more details regarding Makefile above).
  *(Outdated: PETTERM now starts at $0960, SYS 2400, which leaves 1,375 bytes
  for BASIC. See the README for the high-memory builds.)*

## 0.5.0

- Re-written, vastly more complete ANSI escape code handler.
- NOW REQUIRES a PET with at least 8kB of RAM (for 4k PETs stick with the 0.4
  series 0.3.1). This was a consequence of the new escape code parser being
  much larger.
- Improved keyboard and serial handling allowing for 2400 baud.
- Optimizations for screen/ansi handling.
- More improved character rendering (backtick and curly braces).
- Added extra shift codes to keyboard:
  Shift-@ = ~, Shift-' = \`, Shift-[ = {, Shift-] = }, Shift-^ (up arrow) = |

If connecting to a *nix shell, set the following environment variables:

    TERM=ansi
    COLUMNS=40
    LINES=25
    LANG=C

These should work well for most programs, PETTERM should support every escape
sequence used by the ansi TERMCAP/TERMINFO.

Tested with: ls, vim, nano, elinks (web-browsing on the PET!), top (not
recommended even at 2400 as it buffers quite a bit of text between keypress
checks), minicom (for nesting your serial terminals of course), alpine (a bit
cramped at 40 columns), nethack (seems to work just fine).

## 0.4.0

- Re-wrote serial receive routines to use interrupt triggered start bit.
  Now requires a jumper between pin B and C on the userport header. This is
  the same as most VIC-20 and C64 serial adapters so little change should be
  required.
- Allows for significantly faster serial code with less overhead as we don't
  have to oversample by 3x anymore.
- 600 and 1200 baud works and appears to be stable. 80 column PETs may have an
  issue at 1200 baud if too many newlines are sent in a row due to the time
  needed to scroll the screen.
- Significantly optimized screen handling code.
- Fixed keyboard arrow keys bug.
- Improved character rendering, all ASCII characters should look as close to
  correct as possible (~ is rendered as an inverted T block drawing character).

## 0.3.1

- Re-wrote keyboard scanning code, old one was too slow and caused desync.
- Added simple inverted cursor.
- Optimizations.

## 0.3.0

- Re-wrote keyboard shift handling.
- Added compile time support for 80 column, business layout machines.
- Made _ and | display correctly in PETSCII.
- Completely broke on real hardware: the keyboard scan routine takes ~1943
  cycles to complete, but the interrupt handler needs to be called every 1111
  to not lose bits at 300 baud!

## 0.2.2

- Inverted mixed-case, was backwards compared with real hardware.

## 0.2.1

- Added control key support (OFF/RVS key).
- Added ability to re-open menu (CLR/HOME key).

## 0.2.0

- First semi-public release.
- Added configuration menu for baud, mixed case support.
