#!/usr/bin/env python3
#
# UTD Register Programming Practice Tool
#
# Companion to mempractice.  Students practice programming memory mapped
# control registers for three example circuits from the Embedded Systems
# lectures (ADC, Timer_A, H-bridge motor control).
#
# Question types:
#   Write  - given requirements, write the C statement that programs the register
#   Read   - given a register value, decode what the hardware will do
#   Modify - change part of a register without disturbing the other bits
#
# "Show Answer" uses turtle graphics to walk from each control signal in the
# schematic to its field in the register and fill in the bits.
#
# Requires Python 3.8 or later with tkinter (standard library only).
#
# Usage:
#   regpractice.py [low_res] [libpath <dir>] [seed <n>] [selftest] [help]
#

import os
import random
import re
import sys

VERSION = "1.0"

# ---------------------------------------------------------------------------
# Colors (dark = text/schematic label, light = register cell tint).
# These match the colors used in the lecture slides.
# ---------------------------------------------------------------------------
PAL = {
    "blue": ("#1F5FAD", "#D6E4F5"), "orange": ("#C2570C", "#FBE3CF"),
    "purple": ("#6B3FA0", "#E6DCF3"), "teal": ("#0E7C7B", "#D2EEEC"),
    "red": ("#B42318", "#F8D9D6"), "olive": ("#5E6B0E", "#E9EDC6"),
    "magenta": ("#A0306E", "#F6D8E8"), "brown": ("#7A5230", "#EEE0D2"),
    "gold": ("#946500", "#F7EBC6"), "slate": ("#33526B", "#DCE5EC"),
    None: ("#808080", "#F2F2F2"),
}

# Schematic drawings are 5.8in x 3.7in; label anchors below are in those units.
SCH_W_IN, SCH_H_IN = 5.8, 3.7


# ===========================================================================
# Register model
# ===========================================================================
class Field:
    """A bit field inside a register."""

    def __init__(self, name, hi, lo, color=None, meanings=None, macro=None,
                 anchor=None, status=False, desc=""):
        self.name = name
        self.hi = hi
        self.lo = lo
        self.color = color
        self.meanings = meanings or {}      # code -> text
        self.macro = macro                  # "INCH_%d" or "REFON" or "DUTY(%d)"
        self.anchor = anchor                # (x, y) in schematic inches
        self.status = status                # hardware status flag
        self.desc = desc

    @property
    def width(self):
        return self.hi - self.lo + 1

    @property
    def mask(self):
        return ((1 << self.width) - 1) << self.lo

    @property
    def reserved(self):
        return self.color is None

    def get(self, value):
        return (value >> self.lo) & ((1 << self.width) - 1)

    def put(self, value, code):
        return (value & ~self.mask) | ((code << self.lo) & self.mask)

    def bits(self, code):
        return format(code, "0%db" % self.width)

    def meaning(self, code):
        if code in self.meanings:
            return self.meanings[code]
        if self.width == 1:
            return "set" if code else "clear"
        return str(code)

    def macro_for(self, code):
        """C macro expression for this field holding code (None if zero)."""
        if self.reserved or code == 0:
            return None
        if self.width == 1:
            return self.macro
        return self.macro % code


class Register:
    def __init__(self, name, address, fields, width=16):
        self.name = name
        self.address = address
        self.fields = fields
        self.width = width
        self.mask = (1 << width) - 1

    def field(self, name):
        for f in self.fields:
            if f.name == name:
                return f
        raise KeyError(name)

    def compose(self, codes):
        v = 0
        for name, code in codes.items():
            v = self.field(name).put(v, code)
        return v

    def decompose(self, value):
        return dict((f.name, f.get(value)) for f in self.fields)

    def grouped_binary(self, value):
        return "_".join(f.bits(f.get(value)) for f in self.fields)

    def nibbles(self, value):
        s = format(value & self.mask, "0%db" % self.width)
        return " ".join(s[i:i + 4] for i in range(0, self.width, 4))

    def macro_expr(self, value):
        parts = []
        for f in self.fields:
            m = f.macro_for(f.get(value))
            if m:
                parts.append(m)
        return " | ".join(parts) if parts else "0"

    def field_table(self, value, only=None):
        lines = []
        for f in self.fields:
            if only is not None and f.name not in only:
                continue
            code = f.get(value)
            rng = "%d" % f.hi if f.width == 1 else "%d:%d" % (f.hi, f.lo)
            name = f.name if not f.reserved else "(unused)"
            lines.append("  %-8s [%-5s] = %-8s %s" % (
                name, rng, f.bits(code), "" if f.reserved else f.meaning(code)))
        return "\n".join(lines)

    def diff_fields(self, a, b):
        return [f.name for f in self.fields
                if not f.reserved and f.get(a) != f.get(b)]


# ===========================================================================
# Safe C expression evaluator (no eval()).
# Supports: integer literals (dec, 0x, 0b, with U/L suffixes), macro names,
# function-like macros, the register name itself, ( ), ~ - + unary,
# * / % + - << >> & ^ |
# ===========================================================================
class CError(Exception):
    pass


_TOKEN_RE = re.compile(r"\s*(?:(0[xX][0-9A-Fa-f]+|0[bB][01]+|\d+)[uUlL]*|"
                       r"([A-Za-z_]\w*)|(<<|>>|[~&|^()+\-*/%,]))")


def _tokenize(text):
    pos, out = 0, []
    text = text.rstrip()
    while pos < len(text):
        m = _TOKEN_RE.match(text, pos)
        if not m or m.end() == pos:
            raise CError("cannot understand '%s'" % text[pos:].strip())
        if m.group(1):
            out.append(("num", int(m.group(1), 0)))
        elif m.group(2):
            out.append(("id", m.group(2)))
        else:
            out.append(("op", m.group(3)))
        pos = m.end()
    return out


class _Parser:
    BINARY = [("|",), ("^",), ("&",), ("<<", ">>"), ("+", "-"), ("*", "/", "%")]

    def __init__(self, tokens, names, funcs):
        self.toks = tokens
        self.i = 0
        self.names = names
        self.funcs = funcs

    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else (None, None)

    def take(self):
        tok = self.peek()
        self.i += 1
        return tok

    def parse(self):
        v = self.binary(0)
        if self.i != len(self.toks):
            raise CError("unexpected '%s'" % (self.peek()[1],))
        return v

    def binary(self, level):
        if level == len(self.BINARY):
            return self.unary()
        v = self.binary(level + 1)
        while True:
            kind, op = self.peek()
            if kind == "op" and op in self.BINARY[level]:
                self.take()
                rhs = self.binary(level + 1)
                if op == "|":
                    v |= rhs
                elif op == "^":
                    v ^= rhs
                elif op == "&":
                    v &= rhs
                elif op == "<<":
                    v <<= rhs
                elif op == ">>":
                    v >>= rhs
                elif op == "+":
                    v += rhs
                elif op == "-":
                    v -= rhs
                elif op == "*":
                    v *= rhs
                else:
                    if rhs == 0:
                        raise CError("division by zero")
                    v = v // rhs if op == "/" else v % rhs
            else:
                return v

    def unary(self):
        kind, op = self.peek()
        if kind == "op" and op in ("~", "-", "+"):
            self.take()
            v = self.unary()
            return ~v if op == "~" else (-v if op == "-" else v)
        return self.primary()

    def primary(self):
        kind, val = self.take()
        if kind == "num":
            return val
        if kind == "op" and val == "(":
            v = self.binary(0)
            self.expect(")")
            return v
        if kind == "id":
            if val in self.funcs:
                self.expect("(")
                arg = self.binary(0)
                self.expect(")")
                return self.funcs[val](arg)
            if val in self.names:
                return self.names[val]
            raise CError("unknown name '%s' (see the C Header)" % val)
        raise CError("expression is incomplete")

    def expect(self, op):
        kind, val = self.take()
        if kind != "op" or val != op:
            raise CError("expected '%s'" % op)


def c_eval(text, names, funcs):
    return _Parser(_tokenize(text), names, funcs).parse()


# ===========================================================================
# Circuits
# ===========================================================================
def _onoff(off, on):
    return {0: off, 1: on}


def norm(s):
    return re.sub(r"[\s_\-./:÷%]", "", s.strip().lower())


def first_number(s):
    m = re.search(r"[-+]?\d+(?:\.\d+)?", s.replace(",", ""))
    return float(m.group(0)) if m else None


def yes_no(answer, truth):
    n = norm(answer)
    yes = n in ("yes", "y", "1", "true", "on", "enabled", "enable", "set")
    no = n in ("no", "n", "0", "false", "off", "disabled", "disable", "clear")
    return (yes and truth) or (no and not truth)


class Question:
    def __init__(self, text, kind, reg=None, initial=0, expected=None,
                 check=None, canonical="", explanation="", display=None,
                 focus=None, extra_note=""):
        self.text = text
        self.kind = kind            # "value" or "choice"
        self.reg = reg              # register written (value questions)
        self.initial = initial      # register contents before the statement
        self.expected = expected    # expected final value (value questions)
        self.check = check          # callable(answer) -> bool (choice questions)
        self.canonical = canonical
        self.explanation = explanation
        self.display = display      # value drawn in the register on Show Answer
        self.focus = focus          # field names highlighted on Show Answer
        self.extra_note = extra_note
        self.scored = False


class Circuit:
    key = ""
    title = ""
    image = ""
    header_name = ""

    def __init__(self):
        self.reg = None
        self.extra_regs = []

    # -- names usable in C answers ------------------------------------------
    def macros(self):
        names = {}
        for f in self.reg.fields:
            if f.reserved or f.macro is None or "(" in (f.macro or ""):
                continue
            if f.width == 1:
                names[f.macro] = f.mask
            else:
                for code in range(1 << f.width):
                    names[f.macro % code] = code << f.lo
        return names

    def funcs(self):
        return {}

    def header(self):
        lines = ["/* %s */" % self.header_name, ""]
        regs = [self.reg] + self.extra_regs
        for r in regs:
            lines.append("#define %-10s (*(volatile unsigned short *)0x%04X)"
                         % (r.name, r.address))
        lines.append("")
        for f in self.reg.fields:
            if f.reserved:
                continue
            rng = "bit %d" % f.hi if f.width == 1 else "bits %d-%d" % (f.hi, f.lo)
            lines.append("/* %s  %s : %s */" % (f.name, rng, f.desc))
            if f.macro is None:
                continue
            if "(" in f.macro:
                lines.append("#define %-12s (((n) & 0x%X) << %d)" %
                             (f.macro.replace("%d", "n"), (1 << f.width) - 1, f.lo))
            elif f.width == 1:
                lines.append("#define %-12s (0x%04X)" % (f.macro, f.mask))
            else:
                for code in range(min(1 << f.width, 16)):
                    note = f.meanings.get(code, "")
                    lines.append("#define %-12s (0x%04X)  /* %s */" %
                                 (f.macro % code, code << f.lo, note))
            lines.append("")
        lines += self.header_notes()
        return "\n".join(lines)

    def header_notes(self):
        return []

    # -- question helpers ----------------------------------------------------
    def value_question(self, text, initial, expected, explanation_top, reg=None,
                       canonical_expr=None, op="="):
        reg = reg or self.reg
        if canonical_expr is None:
            canonical_expr = "0x%04X" % expected
        canonical = "%s %s %s;" % (reg.name, op, canonical_expr)
        expl = explanation_top
        if reg is self.reg:
            expl += ("\n\nBinary by field:  %s\nNibbles:  %s  =  0x%04X\n\n"
                     "%s = 0x%04X;\n%s = %s;" %
                     (reg.grouped_binary(expected), reg.nibbles(expected), expected,
                      reg.name, expected, reg.name, reg.macro_expr(expected)))
        return Question(text, "value", reg=reg.name, initial=initial,
                        expected=expected, canonical=canonical,
                        explanation=expl, display=expected)

    def gen(self, mode, rng):
        if mode == "Mixed":
            mode = rng.choice(["Write", "Read", "Modify"])
        if mode == "Write":
            return self.gen_write(rng)
        if mode == "Read":
            return self.gen_read(rng)
        return self.gen_modify(rng)

    def bullet(self, items):
        return "\n".join("  • " + s for s in items)


# ---------------------------------------------------------------------------
class ADCCircuit(Circuit):
    key = "ADC"
    title = "ADC"
    image = "adc"
    header_name = "adc.h : ADC teaching register (simplified, not a real part)"
    SOURCES = ["the light sensor (A0)", "the temperature sensor (A1)",
               "the potentiometer (A2)", "spare input A3"]
    SRC_TOKENS = [("a0", "light"), ("a1", "temp"), ("a2", "pot"), ("a3", "spare")]
    SHT = {0: 4, 1: 8, 2: 16, 3: 64}

    def __init__(self):
        Circuit.__init__(self)
        chan = {0: "A0 light sensor", 1: "A1 temperature sensor",
                2: "A2 potentiometer", 3: "A3 spare"}
        for c in range(4, 16):
            chan[c] = "A%d (not connected)" % c
        self.reg = Register("ADCCTL", 0x01B0, [
            Field("INCHx", 15, 12, "blue", chan, "INCH_%d", (2.06, 3.5),
                  desc="input channel select (analog mux)"),
            Field("SHTx", 11, 10, "orange",
                  dict((k, "sample %d ADCCLK cycles" % v) for k, v in self.SHT.items()),
                  "SHT_%d", (2.55, 3.5), desc="sample-and-hold time"),
            Field("DIVx", 9, 8, "purple",
                  {0: "ADCCLK ÷1", 1: "ADCCLK ÷2", 2: "ADCCLK ÷4", 3: "ADCCLK ÷8"},
                  "DIV_%d", (2.575, 0.52), desc="ADC clock divider"),
            Field("REFON", 7, 7, "teal", _onoff("reference off", "reference on"),
                  "REFON", (2.78, 1.6), desc="internal reference on"),
            Field("ADCON", 6, 6, "red", _onoff("ADC off", "ADC on"),
                  "ADCON", (3.5, 3.5), desc="ADC core on"),
            Field("ENC", 5, 5, "olive", _onoff("conversions disabled", "conversions enabled"),
                  "ENC", (4.05, 3.5), desc="enable conversion"),
            Field("SC", 4, 4, "magenta", _onoff("no start", "start conversion"),
                  "SC", (2.97, 3.5), desc="start conversion (needs ENC = 1)"),
            Field("IE", 3, 3, "brown", _onoff("interrupt disabled", "interrupt enabled"),
                  "IE", (4.8, 0.52), desc="interrupt enable"),
            Field("IFG", 2, 2, "gold", _onoff("no result pending", "conversion done"),
                  "IFG", (4.71, 1.72), status=True, desc="interrupt flag (set by hardware)"),
            Field("BUSY", 1, 1, "slate", _onoff("idle", "converting"),
                  "BUSY", (4.85, 2.85), status=True, desc="conversion in progress (read only)"),
            Field("-", 0, 0, None),
        ])

    def header_notes(self):
        return ["/* ADCMEM holds the 10-bit result. */",
                "/* A0 = light sensor, A1 = temperature sensor, A2 = potentiometer */"]

    def random_config(self, rng, status=False):
        enc = rng.random() < 0.8
        codes = {"INCHx": rng.randrange(4), "SHTx": rng.randrange(4),
                 "DIVx": rng.randrange(4), "REFON": rng.randrange(2), "ADCON": 1,
                 "ENC": int(enc), "SC": int(enc and rng.random() < 0.5),
                 "IE": rng.randrange(2)}
        if status:
            codes["IFG"] = int(rng.random() < 0.3)
        return self.reg.compose(codes)

    def gen_write(self, rng):
        v = self.random_config(rng)
        c = self.reg.decompose(v)
        d = 1 << c["DIVx"]
        req = ["convert " + self.SOURCES[c["INCHx"]],
               "sample the input for %d ADCCLK cycles" % self.SHT[c["SHTx"]],
               "run the ADC from ADCCLK ÷ %d" % d,
               "turn the internal reference ON" if c["REFON"] else "leave the internal reference OFF",
               "power on the ADC core",
               "enable conversions" if c["ENC"] else "leave conversions disabled (ENC = 0)",
               "start a conversion now" if c["SC"] else "do not start a conversion yet",
               "enable the conversion-complete interrupt" if c["IE"] else "disable the interrupt"]
        text = ("Starting from reset (ADCCTL = 0x0000), write the C statement that "
                "configures the ADC to:\n%s\nWrite 0 to the status bits IFG and BUSY."
                % self.bullet(req))
        expl = "Field values from the requirements:\n" + self.reg.field_table(v)
        return self.value_question(text, 0, v, expl)

    def gen_read(self, rng):
        v = self.random_config(rng, status=True)
        c = self.reg.decompose(v)
        pick = rng.choice(["chan", "sht", "div", "ie", "ref"])
        lead = "ADCCTL contains 0x%04X.  " % v
        if pick == "chan":
            k = c["INCHx"]
            toks = self.SRC_TOKENS[k]
            q = Question(lead + "Which input (sensor) is the ADC converting?", "choice",
                         check=lambda a, k=k, toks=toks: norm(a) == str(k) or
                         any(t in norm(a) for t in toks),
                         canonical="A%d - %s" % (k, self.SOURCES[k]), focus=["INCHx"])
        elif pick == "sht":
            n = self.SHT[c["SHTx"]]
            q = Question(lead + "For how many ADCCLK cycles is the input sampled?",
                         "choice", check=lambda a, n=n: first_number(a) == n,
                         canonical="%d cycles" % n, focus=["SHTx"])
        elif pick == "div":
            d = 1 << c["DIVx"]
            q = Question(lead + "ADCCLK is divided by what factor before reaching the converter?",
                         "choice", check=lambda a, d=d: first_number(a) == d,
                         canonical="÷ %d" % d, focus=["DIVx"])
        elif pick == "ie":
            t = bool(c["IE"])
            q = Question(lead + "Will the ADC raise an interrupt when a conversion finishes? (yes/no)",
                         "choice", check=lambda a, t=t: yes_no(a, t),
                         canonical="yes" if t else "no", focus=["IE"])
        else:
            t = bool(c["REFON"])
            q = Question(lead + "Is the internal voltage reference turned on? (yes/no)",
                         "choice", check=lambda a, t=t: yes_no(a, t),
                         canonical="yes" if t else "no", focus=["REFON"])
        q.display = v
        q.explanation = ("0x%04X = %s\nBy field: %s\n\n%s" %
                         (v, self.reg.nibbles(v), self.reg.grouped_binary(v),
                          self.reg.field_table(v, only=q.focus)))
        return q

    def gen_modify(self, rng):
        reg = self.reg
        pick = rng.choice(["start", "chan", "ie", "ref", "div"])
        v = self.random_config(rng, status=True)
        if pick == "start":
            v = reg.field("ENC").put(reg.field("SC").put(v, 0), 1)
            new = v | reg.field("SC").mask
            text, expr, op = "start a new conversion", "SC", "|="
        elif pick == "chan":
            old = reg.field("INCHx").get(v)
            k = rng.choice([x for x in range(4) if x != old])
            new = reg.field("INCHx").put(v, k)
            text = "switch the ADC to " + self.SOURCES[k]
            expr, op = "(ADCCTL & ~INCH_15) | INCH_%d" % k, "="
        elif pick == "ie":
            v = reg.field("IE").put(v, 1)
            new = reg.field("IE").put(v, 0)
            text, expr, op = "disable the ADC interrupt", "~IE", "&="
        elif pick == "ref":
            v = reg.field("REFON").put(v, 0)
            new = reg.field("REFON").put(v, 1)
            text, expr, op = "turn on the internal reference", "REFON", "|="
        else:
            old = reg.field("DIVx").get(v)
            k = rng.choice([x for x in range(4) if x != old])
            new = reg.field("DIVx").put(v, k)
            text = "change the ADC clock to ADCCLK ÷ %d" % (1 << k)
            expr, op = "(ADCCTL & ~DIV_3) | DIV_%d" % k, "="
        return modify_question(self, reg, v, new, text, op, expr)


# ---------------------------------------------------------------------------
class TimerCircuit(Circuit):
    key = "Timer_A"
    title = "Timer_A"
    image = "timer"
    header_name = "timer.h : MSP430 Timer_A control register (TACTL)"
    SRC = {0: "TACLK", 1: "ACLK", 2: "SMCLK", 3: "INCLK"}
    MODES = {0: "stop", 1: "up", 2: "continuous", 3: "up/down"}
    MODE_TEXT = {0: "keep the timer stopped", 1: "count in up mode (0 to TACCR0)",
                 2: "count in continuous mode (0 to 0xFFFF)", 3: "count in up/down mode"}

    def __init__(self):
        Circuit.__init__(self)
        self.reg = Register("TACTL", 0x0160, [
            Field("-", 15, 10, None),
            Field("TASSELx", 9, 8, "blue", self.SRC, "TASSEL_%d", (1.16, 3.5),
                  desc="clock source select"),
            Field("IDx", 7, 6, "purple",
                  {0: "÷1", 1: "÷2", 2: "÷4", 3: "÷8"}, "ID_%d", (2.01, 3.5),
                  desc="input divider"),
            Field("MCx", 5, 4, "orange",
                  {0: "stop", 1: "up mode", 2: "continuous mode", 3: "up/down mode"},
                  "MC_%d", (3.05, 3.5), desc="mode control"),
            Field("-", 3, 3, None),
            Field("TACLR", 2, 2, "teal", _onoff("no clear", "clear TAR"), "TACLR",
                  (3.55, 3.5), desc="clear TAR and divider (reads back as 0)"),
            Field("TAIE", 1, 1, "brown", _onoff("interrupt disabled", "interrupt enabled"),
                  "TAIE", (4.88, 3.5), desc="interrupt enable"),
            Field("TAIFG", 0, 0, "gold", _onoff("no rollover", "rollover occurred"),
                  "TAIFG", (4.54, 2.72), status=True, desc="interrupt flag (set by hardware)"),
        ])
        self.ccr0 = Register("TACCR0", 0x0172, [Field("TACCR0", 15, 0, "blue")])
        self.extra_regs = [self.ccr0]

    def header_notes(self):
        return ["/* TACCR0 sets the period in up mode: TAR counts 0, 1, ... TACCR0, 0, ...",
                "   so one period = (TACCR0 + 1) timer clocks. */"]

    def random_config(self, rng, status=False):
        codes = {"TASSELx": rng.choice([1, 2, 2, 0, 3]), "IDx": rng.randrange(4),
                 "MCx": rng.randrange(4), "TAIE": rng.randrange(2)}
        if status:
            codes["TAIFG"] = int(rng.random() < 0.3)
        return self.reg.compose(codes)

    def gen_write(self, rng):
        if rng.random() < 0.3:
            return self.gen_period(rng)
        v = self.random_config(rng)
        v = self.reg.field("TACLR").put(v, int(rng.random() < 0.5))
        c = self.reg.decompose(v)
        req = ["clock the timer from %s" % self.SRC[c["TASSELx"]],
               "divide the timer clock by %d" % (1 << c["IDx"]),
               self.MODE_TEXT[c["MCx"]],
               "clear TAR and the divider" if c["TACLR"] else "do not clear TAR",
               "enable the TAIFG interrupt" if c["TAIE"] else "disable the timer interrupt"]
        text = ("Starting from reset (TACTL = 0x0000), write the C statement that "
                "configures Timer_A to:\n%s\nWrite 0 to TAIFG." % self.bullet(req))
        expl = "Field values from the requirements:\n" + self.reg.field_table(v)
        return self.value_question(text, 0, v, expl)

    def gen_period(self, rng):
        choices = []
        for d in (1, 2, 4, 8):
            for ms in (1, 2, 4, 5, 10, 20, 25, 40, 50, 100, 200, 250, 400, 500):
                counts = 1000000 // d * ms // 1000
                if (1000000 * ms) % (d * 1000) == 0 and 2 <= counts <= 65536:
                    choices.append(("SMCLK", 1000000, "1 MHz", d, ms, counts))
            for ms in (125, 250, 500, 1000, 2000):
                if (32768 * ms) % (d * 1000) == 0:
                    counts = 32768 * ms // (d * 1000)
                    if 2 <= counts <= 65536:
                        choices.append(("ACLK", 32768, "32768 Hz", d, ms, counts))
        src, f, ftxt, d, ms, counts = rng.choice(choices)
        tactl = self.reg.compose({"TASSELx": 1 if src == "ACLK" else 2,
                                  "IDx": d.bit_length() - 1, "MCx": 1})
        ans = counts - 1
        period = "%d ms" % ms if ms < 1000 else "%g s" % (ms / 1000.0)
        text = ("%s runs at %s.  Timer_A is clocked from %s ÷ %d in up mode, "
                "so TACTL = 0x%04X.\nWhat value must be written to TACCR0 so that the "
                "timer rolls over (and the LED output toggles) every %s?"
                % (src, ftxt, src, d, tactl, period))
        expl = ("Timer clock = %d Hz / %d = %g Hz\n"
                "Counts per period = %g Hz x %s = %d\n"
                "In up mode TAR counts 0 .. TACCR0, which is TACCR0 + 1 clocks,\n"
                "so TACCR0 = %d - 1 = %d (0x%04X).\n\nTACTL = %s;"
                % (f, d, f / d, f / d, period, counts, counts, ans, ans,
                   self.reg.macro_expr(tactl)))
        q = Question(text, "value", reg="TACCR0", initial=0, expected=ans,
                     canonical="TACCR0 = %d;" % ans, explanation=expl, display=tactl,
                     extra_note="TACCR0 = %d" % ans)
        return q

    def gen_read(self, rng):
        v = self.random_config(rng, status=True)
        c = self.reg.decompose(v)
        pick = rng.choice(["src", "div", "mode", "ie"])
        lead = "TACTL contains 0x%04X.  " % v
        if pick == "src":
            s = self.SRC[c["TASSELx"]].lower()
            q = Question(lead + "Which clock source drives the timer?", "choice",
                         check=lambda a, s=s: norm(a) == s,
                         canonical=self.SRC[c["TASSELx"]], focus=["TASSELx"])
        elif pick == "div":
            d = 1 << c["IDx"]
            q = Question(lead + "The selected clock is divided by what factor?", "choice",
                         check=lambda a, d=d: first_number(a) == d,
                         canonical="÷ %d" % d, focus=["IDx"])
        elif pick == "mode":
            m = self.MODES[c["MCx"]]
            q = Question(lead + "In which mode is the timer counting? "
                         "(stop, up, continuous, up/down)", "choice",
                         check=lambda a, m=m: norm(a).replace("mode", "") in
                         (norm(m), norm(m)[:4] if m == "continuous" else norm(m)),
                         canonical=m, focus=["MCx"])
        else:
            t = bool(c["TAIE"])
            q = Question(lead + "Will a rollover of TAR cause an interrupt? (yes/no)", "choice",
                         check=lambda a, t=t: yes_no(a, t),
                         canonical="yes" if t else "no", focus=["TAIE"])
        q.display = v
        q.explanation = ("0x%04X = %s\nBy field: %s\n\n%s" %
                         (v, self.reg.nibbles(v), self.reg.grouped_binary(v),
                          self.reg.field_table(v, only=q.focus)))
        return q

    def gen_modify(self, rng):
        reg = self.reg
        v = self.random_config(rng, status=True)
        pick = rng.choice(["stop", "cont", "ie", "flag", "src"])
        if pick == "stop":
            if reg.field("MCx").get(v) == 0:
                v = reg.field("MCx").put(v, 1)
            new = reg.field("MCx").put(v, 0)
            text, op, expr = "stop the timer", "&=", "~MC_3"
        elif pick == "cont":
            if reg.field("MCx").get(v) == 2:
                v = reg.field("MCx").put(v, 1)
            new = reg.field("MCx").put(v, 2)
            text, op, expr = "switch to continuous mode", "=", "(TACTL & ~MC_3) | MC_2"
        elif pick == "ie":
            v = reg.field("TAIE").put(v, 0)
            new = reg.field("TAIE").put(v, 1)
            text, op, expr = "enable the timer interrupt", "|=", "TAIE"
        elif pick == "flag":
            v = reg.field("TAIFG").put(v, 1)
            new = reg.field("TAIFG").put(v, 0)
            text, op, expr = "clear the TAIFG flag", "&=", "~TAIFG"
        else:
            old = reg.field("TASSELx").get(v)
            k = rng.choice([x for x in (0, 1, 2) if x != old])
            new = reg.field("TASSELx").put(v, k)
            text = "clock the timer from %s instead" % self.SRC[k]
            op, expr = "=", "(TACTL & ~TASSEL_3) | TASSEL_%d" % k
        return modify_question(self, reg, v, new, text, op, expr)


# ---------------------------------------------------------------------------
class MotorCircuit(Circuit):
    key = "Motor"
    title = "Motor control"
    image = "motor"
    header_name = "motor.h : H-bridge teaching register (simplified, not a real part)"
    FREQ = {0: 1, 1: 5, 2: 20, 3: 25}
    DUTIES = [(12.5, 32), (25, 64), (37.5, 96), (50, 128), (62.5, 160), (75, 192), (87.5, 224)]

    def __init__(self):
        Circuit.__init__(self)
        self.reg = Register("MOTCTL", 0x01C0, [
            Field("DUTYx", 15, 8, "blue", {}, "DUTY(%d)", (0.8, 3.5),
                  desc="PWM duty cycle, DUTYx/256"),
            Field("MEN", 7, 7, "red", _onoff("driver disabled", "driver enabled"), "MEN",
                  (1.22, 1.8), desc="motor driver enable"),
            Field("DIR", 6, 6, "orange", _onoff("reverse (Q3 + Q2)", "forward (Q1 + Q4)"), "DIR",
                  (1.25, 2.15), desc="direction: 1 = forward (Q1, Q4), 0 = reverse (Q3, Q2)"),
            Field("BRAKE", 5, 5, "purple", _onoff("no brake", "brake (Q2 + Q4 on)"), "BRAKE",
                  (1.1, 1.45), desc="brake: Q2 and Q4 on, motor shorted"),
            Field("FREQx", 4, 3, "teal",
                  dict((k, "%d kHz PWM" % v) for k, v in self.FREQ.items()), "FREQ_%d",
                  (1.25, 3.5), desc="PWM frequency"),
            Field("FIE", 2, 2, "brown", _onoff("fault interrupt off", "fault interrupt on"),
                  "FIE", (1.85, 0.2), desc="fault interrupt enable"),
            Field("FAULT", 1, 1, "gold", _onoff("no fault", "over-current fault"), "FAULT",
                  (2.45, 0.862), status=True, desc="over-current flag (set by hardware)"),
            Field("-", 0, 0, None),
        ])

    def funcs(self):
        return {"DUTY": lambda n: (n & 0xFF) << 8}

    def header_notes(self):
        return ["/* Example: 75% forward, 20 kHz:  MOTCTL = DUTY(192) | MEN | DIR | FREQ_2; */"]

    def pct_text(self, p):
        return ("%g" % p) + "%"

    def random_config(self, rng, status=False):
        p, duty = rng.choice(self.DUTIES)
        codes = {"DUTYx": duty, "MEN": 1, "DIR": rng.randrange(2), "BRAKE": 0,
                 "FREQx": rng.randrange(4), "FIE": rng.randrange(2)}
        if status:
            codes["FAULT"] = int(rng.random() < 0.25)
        return self.reg.compose(codes)

    def duty_pct(self, code):
        for p, d in self.DUTIES:
            if d == code:
                return p
        return code * 100.0 / 256

    def gen_write(self, rng):
        v = self.random_config(rng)
        c = self.reg.decompose(v)
        req = ["run the motor at %s duty cycle" % self.pct_text(self.duty_pct(c["DUTYx"])),
               "enable the gate driver",
               "turn the motor FORWARD" if c["DIR"] else "turn the motor in REVERSE",
               "do not brake",
               "use a %d kHz PWM frequency" % self.FREQ[c["FREQx"]],
               "enable the over-current interrupt" if c["FIE"] else "disable the fault interrupt"]
        text = ("Starting from reset (MOTCTL = 0x0000), write the C statement that:\n%s\n"
                "Write 0 to the FAULT flag." % self.bullet(req))
        expl = ("DUTYx = %s x 256 = %d = 0x%02X\n" %
                (self.pct_text(self.duty_pct(c["DUTYx"])), c["DUTYx"], c["DUTYx"]) +
                "Field values from the requirements:\n" + self.reg.field_table(v))
        return self.value_question(text, 0, v, expl)

    def gen_read(self, rng):
        v = self.random_config(rng, status=True)
        pick = rng.choice(["duty", "dir", "freq", "q", "brake"])
        if pick == "brake":
            v = self.reg.field("BRAKE").put(v, 1)
        c = self.reg.decompose(v)
        lead = "MOTCTL contains 0x%04X.  " % v
        if pick == "duty":
            p = self.duty_pct(c["DUTYx"])
            q = Question(lead + "What is the PWM duty cycle in percent?", "choice",
                         check=lambda a, p=p: first_number(a) is not None and
                         abs(first_number(a) - p) < 0.01,
                         canonical=self.pct_text(p), focus=["DUTYx"])
        elif pick == "dir":
            t = "forward" if c["DIR"] else "reverse"
            q = Question(lead + "Which direction does the motor turn? (forward/reverse)",
                         "choice", check=lambda a, t=t: norm(a) == t,
                         canonical=t, focus=["DIR"])
        elif pick == "freq":
            k = self.FREQ[c["FREQx"]]
            q = Question(lead + "What is the PWM frequency in kHz?", "choice",
                         check=lambda a, k=k: first_number(a) in (k, k * 1000),
                         canonical="%d kHz" % k, focus=["FREQx"])
        else:
            if c["BRAKE"]:
                qs, why = {2, 4}, ["BRAKE"]
            else:
                qs, why = ({1, 4} if c["DIR"] else {2, 3}), ["DIR"]
            q = Question(lead + "Which H-bridge transistors are switched on? (e.g. Q1 Q2)",
                         "choice",
                         check=lambda a, qs=qs: set(int(x) for x in re.findall(r"[qQ]\s*(\d)", a)) == qs,
                         canonical=" and ".join("Q%d" % n for n in sorted(qs)), focus=why)
        q.display = v
        q.explanation = ("0x%04X = %s\nBy field: %s\n\n%s" %
                         (v, self.reg.nibbles(v), self.reg.grouped_binary(v),
                          self.reg.field_table(v, only=q.focus)))
        if q.focus == ["DUTYx"]:
            q.explanation += "\n\nDuty = %d / 256 = %s" % (c["DUTYx"], self.pct_text(self.duty_pct(c["DUTYx"])))
        return q

    def gen_modify(self, rng):
        reg = self.reg
        v = self.random_config(rng, status=True)
        pick = rng.choice(["rev", "duty", "brake", "fie", "fault", "off"])
        if pick == "rev":
            new = v ^ reg.field("DIR").mask
            text, op, expr = "reverse the motor direction", "^=", "DIR"
        elif pick == "duty":
            old = reg.field("DUTYx").get(v)
            p, d = rng.choice([x for x in self.DUTIES if x[1] != old])
            new = reg.field("DUTYx").put(v, d)
            text = "change the speed to %s duty cycle" % self.pct_text(p)
            op, expr = "=", "(MOTCTL & ~DUTY(255)) | DUTY(%d)" % d
        elif pick == "brake":
            new = reg.field("BRAKE").put(v, 1)
            text, op, expr = "apply the brake", "|=", "BRAKE"
        elif pick == "fie":
            v = reg.field("FIE").put(v, 0)
            new = reg.field("FIE").put(v, 1)
            text, op, expr = "enable the over-current interrupt", "|=", "FIE"
        elif pick == "fault":
            v = reg.field("FAULT").put(v, 1)
            new = reg.field("FAULT").put(v, 0)
            text, op, expr = "clear the FAULT flag", "&=", "~FAULT"
        else:
            new = reg.field("MEN").put(v, 0)
            text, op, expr = "disable the motor driver", "&=", "~MEN"
        return modify_question(self, reg, v, new, text, op, expr)


def modify_question(circuit, reg, old, new, what, op, expr):
    text = ("%s currently contains 0x%04X.  Write ONE C statement that will %s "
            "without changing any other bits.\n(Use %s, &=, |= or ^= with the macros "
            "from the C Header, or write the new value.)" % (reg.name, old, what, reg.name))
    changed = reg.diff_fields(old, new)
    expl = ("Before: %s = 0x%04X = %s\nAfter:  %s = 0x%04X = %s\nChanged field(s): %s\n\n"
            "Answer:  %s %s %s;\n   (equivalent to %s = 0x%04X;)"
            % (reg.name, old, reg.grouped_binary(old), reg.name, new,
               reg.grouped_binary(new), ", ".join(changed), reg.name, op, expr,
               reg.name, new))
    q = Question(text, "value", reg=reg.name, initial=old, expected=new,
                 canonical="%s %s %s;" % (reg.name, op, expr), explanation=expl,
                 display=new, focus=changed)
    return q


# ===========================================================================
# Answer checking for value questions
# ===========================================================================
_STMT_RE = re.compile(r"^\s*([A-Za-z_]\w*)\s*(\|=|&=|\^=|=)\s*(.+?)\s*$")


def evaluate_value_answer(text, q, circuit, fmt="auto"):
    """Returns the register value produced by the student's answer.
    Raises CError with a helpful message when the answer cannot be understood."""
    regs = dict((r.name, r) for r in [circuit.reg] + circuit.extra_regs)
    reg = regs[q.reg]
    text = text.strip()
    if not text:
        raise CError("please type an answer")
    stmts = [s for s in text.split(";") if s.strip()]
    value = q.initial
    names = circuit.macros()
    funcs = circuit.funcs()
    wrote = False
    for s in stmts:
        m = _STMT_RE.match(s)
        if m and m.group(1) in regs:
            if m.group(1) != q.reg:
                raise CError("this question asks you to write %s, not %s" % (q.reg, m.group(1)))
            env = dict(names)
            env[q.reg] = value
            rhs = c_eval(m.group(3), env, funcs)
            op = m.group(2)
            if op == "=":
                value = rhs
            elif op == "|=":
                value |= rhs
            elif op == "&=":
                value &= rhs
            else:
                value ^= rhs
            value &= reg.mask
            wrote = True
        elif m:
            raise CError("unknown register '%s' (use %s)" % (m.group(1), q.reg))
        else:
            if len(stmts) > 1:
                raise CError("write each statement as  %s = ...;" % q.reg)
            value = parse_bare_value(s, fmt, names, funcs) & reg.mask
            wrote = True
    if not wrote:
        raise CError("please type an answer")
    return value


def parse_bare_value(s, fmt, names, funcs):
    raw = s.strip()
    compact = raw.replace(" ", "").replace("_", "")
    if fmt == "binary":
        if compact.lower().startswith("0b"):
            compact = compact[2:]
        if not re.fullmatch(r"[01]+", compact):
            raise CError("binary answers may only contain 0 and 1")
        return int(compact, 2)
    if fmt == "hexadecimal":
        if compact.lower().startswith("0x"):
            compact = compact[2:]
        if not re.fullmatch(r"[0-9A-Fa-f]+", compact):
            raise CError("'%s' is not a hexadecimal number" % raw)
        return int(compact, 16)
    if fmt == "decimal" and re.fullmatch(r"\d+", compact):
        return int(compact)
    # auto: allow 0x / 0b / decimal / any C expression of macros
    if re.fullmatch(r"0[bB][01]+", compact):
        return int(compact, 2)
    return c_eval(raw, names, funcs)


# ===========================================================================
# Self test (no display needed):  regpractice.py selftest
# ===========================================================================
def selftest(seed=1, n=300):
    rng = random.Random(seed)
    circuits = [ADCCircuit(), TimerCircuit(), MotorCircuit()]
    errors = 0
    count = 0
    for c in circuits:
        for mode in ("Write", "Read", "Modify"):
            for _ in range(n):
                q = c.gen(mode, rng)
                count += 1
                if q.kind == "value":
                    for ans in (q.canonical, "0x%04X" % q.expected,
                                "%s = 0x%04X;" % (q.reg, q.expected)):
                        got = evaluate_value_answer(ans, q, c)
                        if got != q.expected:
                            errors += 1
                            print("FAIL", c.key, mode, repr(ans), hex(got), hex(q.expected))
                    if q.reg == c.reg.name:
                        macro = "%s = %s;" % (q.reg, c.reg.macro_expr(q.expected))
                        if evaluate_value_answer(macro, q, c) != q.expected:
                            errors += 1
                            print("FAIL macro", macro)
                        b = format(q.expected, "016b")
                        if evaluate_value_answer(b, q, c, "binary") != q.expected:
                            errors += 1
                            print("FAIL binary", b)
                    wrong = "0x%04X" % (q.expected ^ 0x0100)
                    if evaluate_value_answer(wrong, q, c) == q.expected:
                        errors += 1
                        print("FAIL wrong accepted")
                else:
                    if not q.check(q.canonical):
                        errors += 1
                        print("FAIL choice", c.key, q.text, "|", q.canonical)
                    if q.check("banana"):
                        errors += 1
                        print("FAIL banana accepted", q.text)
    # spot checks with the lecture-slide examples
    adc, tim, mot = circuits
    spot = [
        (adc, "ADCCTL", 0x26F0, "ADCCTL = INCH_2 | SHT_1 | DIV_2 | REFON | ADCON | ENC | SC;"),
        (tim, "TACTL", 0x02D6, "TACTL = TASSEL_2 | ID_3 | MC_1 | TACLR | TAIE;"),
        (mot, "MOTCTL", 0xC0CC, "MOTCTL = DUTY(192) | MEN | DIR | FREQ_1 | FIE;"),
        (mot, "MOTCTL", 0xC0CC, "MOTCTL = (0xC0 << 8) | 0x80 | 0x40 | (1 << 3) | 0x04;"),
        (tim, "TACTL", 0x02D6, "TACTL = 0x0200; TACTL |= ID_3 | MC_1; TACTL |= TACLR | TAIE;"),
    ]
    for c, reg, want, ans in spot:
        q = Question("", "value", reg=reg, initial=0, expected=want)
        got = evaluate_value_answer(ans, q, c)
        count += 1
        if got != want:
            errors += 1
            print("FAIL spot", ans, hex(got))
    q = Question("", "value", reg="MOTCTL", initial=0xC0CC, expected=0xC08C)
    for ans in ("MOTCTL &= ~DIR;", "MOTCTL ^= 0x40", "MOTCTL = MOTCTL & ~DIR", "0xC08C"):
        count += 1
        if evaluate_value_answer(ans, q, mot) != 0xC08C:
            errors += 1
            print("FAIL modify", ans)
    for bad in ("MOTCTL = FOO;", "TACTL = 1;", "MOTCTL = (1 << ;"):
        count += 1
        try:
            evaluate_value_answer(bad, q, mot)
            errors += 1
            print("FAIL accepted", bad)
        except CError:
            pass
    print("selftest: %d checks, %d errors" % (count, errors))
    return errors == 0


# ===========================================================================
# GUI
# ===========================================================================
def run_gui(libpath, low_res, seed, test_hook=None):
    import tkinter as tk
    from tkinter import ttk
    import tkinter.font as tkfont
    import turtle

    class App:
        def __init__(self, root):
            self.root = root
            self.libpath = libpath
            self.low_res = low_res
            self.rng = random.Random(seed)
            self.circuits = [ADCCircuit(), TimerCircuit(), MotorCircuit()]
            self.circuit = self.circuits[0]
            self.question = None
            self.correct = 0
            self.asked = 0
            self.busy = False
            self.scratch = None
            self.header_win = None
            self.images = {}

            self.img_w = 500 if low_res else 660
            self.img_h = 319 if low_res else 421
            self.cv_w = self.img_w + 20
            self.reg_h = 150 if low_res else 165
            self.cv_h = self.img_h + 10 + self.reg_h
            self.cw = (self.cv_w - 40) // 16

            base = 9 if low_res else 10
            self.f_ui = tkfont.nametofont("TkDefaultFont")
            self.f_ui.configure(size=base)
            self.f_text = tkfont.Font(family="Helvetica", size=base + 1)
            self.f_mono = tkfont.Font(family="Courier", size=base)
            self.fonts = [self.f_ui, self.f_text, self.f_mono]

            root.title("Register Programming Practice Tool")
            root.configure(background="lightgray")
            root.protocol("WM_DELETE_WINDOW", root.destroy)
            self.build()
            self.select_circuit()

        # ------------------------------------------------------------------
        def build(self):
            root = self.root
            top = tk.Frame(root, bd=1, relief="raised")
            top.pack(side="top", fill="x")
            tk.Label(top, text="UTD Register Programming Practice Tool",
                     font=self.f_text).pack(side="left", padx=6, pady=2)
            self.score_var = tk.StringVar(value="Score: 0 / 0")
            tk.Label(top, textvariable=self.score_var).pack(side="right", padx=8)

            body = tk.Frame(root, bd=1, relief="raised")
            body.pack(side="top", fill="both", expand=True)

            # left: schematic + register canvas (shared with the turtle)
            self.cv = tk.Canvas(body, width=self.cv_w, height=self.cv_h, bg="white",
                                highlightthickness=0, bd=0)
            self.cv.grid(row=0, column=0, sticky="nw", padx=4, pady=4)
            self.screen = turtle.TurtleScreen(self.cv)   # must exist before our items
            self.screen.bgcolor("white")
            self.turtle = turtle.RawTurtle(self.screen)
            self.turtle.hideturtle()
            self.turtle.penup()
            self.cv.bind("<Button-1>", self.canvas_click)

            # right: controls
            right = tk.Frame(body)
            right.grid(row=0, column=1, sticky="nsew", padx=6, pady=4)
            body.columnconfigure(1, weight=1)
            body.rowconfigure(0, weight=1)
            wrap = 380 if self.low_res else 450

            sel = tk.Frame(right)
            sel.pack(side="top", fill="x")
            tk.Label(sel, text="Circuit:").grid(row=0, column=0, sticky="w")
            self.circuit_var = tk.StringVar(value=self.circuits[0].title)
            cb = ttk.Combobox(sel, textvariable=self.circuit_var, state="readonly", width=14,
                              values=[c.title for c in self.circuits])
            cb.grid(row=0, column=1, sticky="w", padx=4)
            cb.bind("<<ComboboxSelected>>", lambda e: self.select_circuit())
            tk.Label(sel, text="Speed:").grid(row=0, column=2, sticky="e", padx=(10, 0))
            self.speed_var = tk.StringVar(value="normal")
            ttk.Combobox(sel, textvariable=self.speed_var, state="readonly", width=8,
                         values=["slow", "normal", "fast", "instant"]).grid(row=0, column=3, padx=4)
            mode = tk.Frame(right)
            mode.pack(side="top", fill="x", pady=(4, 0))
            tk.Label(mode, text="Mode:").pack(side="left")
            self.mode_var = tk.StringVar(value="Write")
            for m, tip in (("Write", "Write"), ("Read", "Read"), ("Modify", "Modify"),
                           ("Mixed", "Mixed")):
                tk.Radiobutton(mode, text=tip, value=m, variable=self.mode_var).pack(side="left")

            self.q_var = tk.StringVar(
                value="Question: Click the New Question button to start.")
            tk.Label(right, textvariable=self.q_var, justify="left", anchor="nw",
                     wraplength=wrap, font=self.f_text).pack(side="top", fill="x", pady=6)

            ans = tk.Frame(right, bd=1, relief="raised")
            ans.pack(side="top", fill="x", pady=2)
            tk.Label(ans, text="Your Answer:").grid(row=0, column=0, sticky="w")
            self.answer_var = tk.StringVar()
            e = tk.Entry(ans, textvariable=self.answer_var, font=self.f_mono)
            e.grid(row=1, column=0, columnspan=3, sticky="ew", padx=2, pady=2)
            e.bind("<Return>", lambda ev: self.check_answer())
            ans.columnconfigure(0, weight=1)
            tk.Label(ans, text="Format:").grid(row=0, column=1, sticky="e")
            self.fmt_var = tk.StringVar(value="auto")
            ttk.Combobox(ans, textvariable=self.fmt_var, state="readonly", width=11,
                         values=["auto", "hexadecimal", "binary", "decimal"]).grid(
                row=0, column=2, sticky="e", padx=2)
            self.bits_var = tk.StringVar(value="Tip: click the register bits to build a value.")
            tk.Label(right, textvariable=self.bits_var, anchor="w", font=self.f_mono,
                     fg="#404040").pack(side="top", fill="x")

            btns = tk.Frame(right)
            btns.pack(side="top", fill="x", pady=4)
            self.buttons = []
            for i, (label, cmd) in enumerate((
                    ("New Question", self.new_question), ("Check Answer", self.check_answer),
                    ("Show Answer", self.show_answer), ("Clear Bits", self.clear_bits),
                    ("C Header", self.show_header), ("Font +", lambda: self.font_step(1)),
                    ("Font −", lambda: self.font_step(-1)), ("Quit", self.root.destroy))):
                b = tk.Button(btns, text=label, command=cmd)
                b.grid(row=i // 4, column=i % 4, sticky="ew", padx=1, pady=1)
                btns.columnconfigure(i % 4, weight=1)
                self.buttons.append(b)

            tk.Label(right, text="Explanation:", anchor="w").pack(side="top", fill="x")
            ef = tk.Frame(right)
            ef.pack(side="top", fill="both", expand=True)
            self.expl = tk.Text(ef, height=10, width=10, wrap="word", font=self.f_mono,
                                bg="gray96", relief="sunken", bd=1)
            sb = tk.Scrollbar(ef, command=self.expl.yview)
            self.expl.configure(yscrollcommand=sb.set, state="disabled")
            self.expl.pack(side="left", fill="both", expand=True)
            sb.pack(side="right", fill="y")

        # ------------------------------------------------------------------
        # coordinates: pixel (from top-left of canvas) -> canvas / turtle
        def cx(self, px):
            return px - self.cv_w / 2.0

        def cy(self, py):
            return py - self.cv_h / 2.0

        def tpos(self, px, py):
            return (self.cx(px), -self.cy(py))

        def anchor_px(self, inches):
            x, y = inches
            return (10 + x / SCH_W_IN * self.img_w, 5 + (SCH_H_IN - y) / SCH_H_IN * self.img_h)

        def reg_y(self, row):
            """Vertical layout of the register drawing ('cellh' is a height)."""
            if self.low_res:
                rows = {"title": 12, "bitnum": 32, "cell": 42, "label": 84,
                        "nibble": 108, "cellh": 30}
            else:
                rows = {"title": 14, "bitnum": 36, "cell": 48, "label": 96,
                        "nibble": 124, "cellh": 34}
            if row == "cellh":
                return rows[row]
            return self.img_h + 10 + rows[row]

        def cell_x(self, bit):
            return 20 + (15 - bit) * self.cw

        # ------------------------------------------------------------------
        def select_circuit(self):
            for c in self.circuits:
                if c.title == self.circuit_var.get():
                    self.circuit = c
            self.question = None
            self.q_var.set("Question: Click the New Question button to start.")
            self.answer_var.set("")
            self.set_expl("")
            self.scratch = None
            self.draw_static()
            if self.header_win is not None and self.header_win.winfo_exists():
                self.fill_header()

        def load_image(self, name):
            key = (name, self.low_res)
            if key not in self.images:
                fn = os.path.join(self.libpath, name + ("_small" if self.low_res else "") + ".gif")
                try:
                    self.images[key] = tk.PhotoImage(file=fn)
                except tk.TclError:
                    self.images[key] = None
            return self.images[key]

        def draw_static(self):
            """Schematic and empty register (canvas items tagged 'static')."""
            self.turtle.clear()
            self.cv.delete("static")
            self.cv.delete("bits")
            img = self.load_image(self.circuit.image)
            if img is not None:
                self.cv.create_image(self.cx(10), self.cy(5), image=img, anchor="nw",
                                     tags="static")
            else:
                self.cv.create_text(self.cx(self.cv_w / 2), self.cy(self.img_h / 2),
                                    text="(schematic image %s.gif not found in %s)" %
                                    (self.circuit.image, self.libpath), tags="static")
            reg = self.circuit.reg
            fsz = 9 if self.low_res else 10
            self.cv.create_text(self.cx(14), self.cy(self.reg_y("title")), anchor="w",
                                text="0x%04X : %s" % (reg.address, reg.name),
                                font=("Helvetica", fsz + 4), tags="static")
            y0, h = self.reg_y("cell"), self.reg_y("cellh")
            for bit in range(16):
                x = self.cell_x(bit)
                f = self.field_of(bit)
                self.cv.create_text(self.cx(x + self.cw / 2), self.cy(self.reg_y("bitnum")),
                                    text=str(bit), font=("Helvetica", fsz + 1), tags="static")
                self.cv.create_rectangle(self.cx(x), self.cy(y0), self.cx(x + self.cw),
                                         self.cy(y0 + h), fill=PAL[f.color][1],
                                         outline="black", tags=("static", "cell%d" % bit))
            # thick borders: outline, nibbles and field boundaries
            for k in range(17):
                x = 20 + k * self.cw
                bit_right = 16 - k
                edge = k in (0, 16)
                fb = (not edge) and self.field_of(bit_right).lo == bit_right
                if edge or k % 4 == 0 or fb:
                    self.cv.create_line(self.cx(x), self.cy(y0), self.cx(x), self.cy(y0 + h),
                                        width=3 if (edge or k % 4 == 0) else 2, tags="static")
            for yy in (y0, y0 + h):
                self.cv.create_line(self.cx(20), self.cy(yy), self.cx(20 + 16 * self.cw),
                                    self.cy(yy), width=3, tags="static")
            for f in reg.fields:
                x1, x2 = self.cell_x(f.hi), self.cell_x(f.lo) + self.cw
                name = f.name if not f.reserved else "—"
                size = fsz
                if f.width == 1 and len(name) > 4:
                    size = fsz - 3 if self.low_res else fsz - 2
                elif f.width == 1 and len(name) == 4:
                    size = fsz - 2 if self.low_res else fsz - 1
                elif f.width == 1 and self.low_res:
                    size = fsz - 1
                self.cv.create_text(self.cx((x1 + x2) / 2), self.cy(self.reg_y("label")),
                                    text=name, fill=PAL[f.color][0],
                                    font=("Helvetica", size, "bold"), tags="static")
            self.draw_bits(None)

        def field_of(self, bit):
            for f in self.circuit.reg.fields:
                if f.lo <= bit <= f.hi:
                    return f
            raise KeyError(bit)

        def draw_bits(self, value, color="black"):
            """Fill the cells with value's bits, or '?' if value is None."""
            self.cv.delete("bits")
            y = self.reg_y("cell") + self.reg_y("cellh") / 2
            fsz = 14 if self.low_res else 17
            for bit in range(16):
                x = self.cell_x(bit) + self.cw / 2
                txt = "?" if value is None else str((value >> bit) & 1)
                self.cv.create_text(self.cx(x), self.cy(y), text=txt, fill=color,
                                    font=("Courier", fsz, "bold"), tags="bits")
            for n in range(4):
                x = 20 + (n * 4 + 2) * self.cw
                txt = "?" if value is None else "%X" % ((value >> (12 - 4 * n)) & 0xF)
                self.cv.create_text(self.cx(x), self.cy(self.reg_y("nibble")), text=txt,
                                    fill="#404040", font=("Helvetica", fsz - 2, "bold"),
                                    tags="bits")
            self.cv.create_text(self.cx(20 + 16 * self.cw + 2), self.cy(self.reg_y("nibble")),
                                text="hex", anchor="w", fill="#808080",
                                font=("Helvetica", 8), tags="bits")

        # ------------------------------------------------------------------
        def canvas_click(self, event):
            if self.busy:
                return
            px = self.cv.canvasx(event.x) + self.cv_w / 2.0
            py = self.cv.canvasy(event.y) + self.cv_h / 2.0
            y0 = self.reg_y("cell")
            if not (y0 <= py <= y0 + self.reg_y("cellh")):
                return
            k = int((px - 20) // self.cw)
            if not 0 <= k < 16:
                return
            bit = 15 - k
            if self.scratch is None:
                self.scratch = 0
            self.scratch ^= (1 << bit)
            self.turtle.clear()
            self.draw_bits(self.scratch, color="#1F3F8F")
            v = self.scratch
            self.bits_var.set("Your bits: %s = 0x%04X" % (self.circuit.reg.nibbles(v), v))
            q = self.question
            if q is not None and q.kind == "value" and q.reg == self.circuit.reg.name:
                self.answer_var.set("%s = 0x%04X;" % (q.reg, v))

        def clear_bits(self):
            if self.busy:
                return
            self.scratch = None
            self.turtle.clear()
            self.draw_bits(None)
            self.bits_var.set("Tip: click the register bits to build a value.")

        # ------------------------------------------------------------------
        def new_question(self):
            if self.busy:
                return
            self.question = self.circuit.gen(self.mode_var.get(), self.rng)
            self.q_var.set("Question: " + self.question.text)
            self.answer_var.set("")
            self.set_expl("")
            self.clear_bits()

        def set_expl(self, text):
            self.expl.configure(state="normal")
            self.expl.delete("1.0", "end")
            self.expl.insert("1.0", text)
            self.expl.configure(state="disabled")

        def check_answer(self):
            q = self.question
            if q is None or self.busy:
                return
            ans = self.answer_var.get()
            if q.kind == "value":
                try:
                    got = evaluate_value_answer(ans, q, self.circuit, self.fmt_var.get())
                except CError as err:
                    self.set_expl("I could not read your answer: %s.\n\nExamples:\n"
                                  "  %s = 0x1234;\n  %s |= SOME_MACRO;\n  0x1234" %
                                  (err, q.reg, q.reg))
                    return
                ok = (got == q.expected)
                if not ok:
                    if q.reg == self.circuit.reg.name:
                        wrong = self.circuit.reg.diff_fields(got, q.expected)
                        self.set_expl("Your answer gives %s = 0x%04X.\nCheck these field(s): %s"
                                      % (q.reg, got, ", ".join(wrong) or "unused bits"))
                    else:
                        self.set_expl("Your answer gives %s = %d (0x%04X)." % (q.reg, got, got))
                else:
                    self.set_expl("Correct: %s = 0x%04X" % (q.reg, got))
            else:
                ok = bool(ans.strip()) and q.check(ans)
                self.set_expl("Correct." if ok else "Not quite - look at the %s field." %
                              ", ".join(q.focus or []))
            if not q.scored:
                q.scored = True
                self.asked += 1
                self.correct += int(ok)
                self.score_var.set("Score: %d / %d" % (self.correct, self.asked))
            self.splash(ok)

        def splash(self, ok):
            top = tk.Toplevel(self.root, bd=3, relief="raised")
            top.title("Congratulations!  Good work!" if ok else "Sorry, try again!")
            fn = os.path.join(self.libpath, "good.gif" if ok else "incorrect.gif")
            try:
                img = tk.PhotoImage(file=fn)
                lab = tk.Label(top, image=img, bd=1, relief="sunken")
                lab.image = img
            except tk.TclError:
                lab = tk.Label(top, text="Correct!" if ok else "Sorry, try again!",
                               font=("Helvetica", 28, "bold"), fg="green" if ok else "red",
                               padx=40, pady=30)
            lab.pack(fill="both", expand=True)
            top.update_idletasks()
            x = self.root.winfo_rootx() + (self.root.winfo_width() - top.winfo_reqwidth()) // 2
            y = self.root.winfo_rooty() + (self.root.winfo_height() - top.winfo_reqheight()) // 2
            top.geometry("+%d+%d" % (max(x, 0), max(y, 0)))
            top.transient(self.root)
            self.root.after(2000, top.destroy)

        # ------------------------------------------------------------------
        def show_answer(self):
            q = self.question
            if q is None or self.busy:
                return
            self.busy = True
            for b in self.buttons:
                b.configure(state="disabled")
            try:
                self.answer_var.set(q.canonical)
                self.set_expl(q.explanation)
                self.animate(q)
            except (tk.TclError, turtle.Terminator):
                return
            finally:
                self.busy = False
                try:
                    for b in self.buttons:
                        b.configure(state="normal")
                except tk.TclError:
                    pass

        def animate(self, q):
            t = self.turtle
            speed = self.speed_var.get()
            t.clear()
            self.cv.delete("bits")
            self.scratch = None
            if speed == "instant":
                self.screen.tracer(0, 0)
            else:
                self.screen.tracer(1, {"slow": 12, "normal": 6, "fast": 2}[speed])
                t.speed({"slow": 2, "normal": 5, "fast": 9}[speed])
            t.shape("turtle")
            t.color("#2E7D32")
            t.penup()
            t.goto(self.tpos(self.cv_w / 2, self.img_h + 5))
            if speed != "instant":
                t.showturtle()
            value = q.display
            reg = self.circuit.reg
            focus = q.focus
            order = [f for f in reg.fields if not f.reserved]
            if focus:
                order = [f for f in order if f.name in focus] + \
                        [f for f in order if f.name not in focus]
            # unused bits first (gray zeros), quickly
            for f in reg.fields:
                if f.reserved:
                    self.write_field_bits(f, value, PAL[None][0])
            for f in order:
                highlight = (not focus) or (f.name in focus)
                if highlight and f.anchor:
                    self.circle_label(f)
                self.travel_to_field(f, speed)
                self.write_field_bits(f, value, PAL[f.color][0] if highlight else "black")
                if highlight:
                    self.box_field(f)
            self.write_nibbles(value)
            if q.extra_note:
                t.penup()
                t.goto(self.tpos(self.cv_w - 44, self.reg_y("title") + 9))
                t.color("#B42318")
                t.write(q.extra_note, align="right", font=("Helvetica", 13 if not self.low_res else 11, "bold"))
            t.penup()
            t.goto(self.tpos(self.cv_w - 18, self.reg_y("title")))
            t.setheading(180)
            self.screen.tracer(1, 0)
            self.screen.update()

        def circle_label(self, f):
            """Draw an ellipse around the field's control signal in the schematic."""
            t = self.turtle
            px, py = self.anchor_px(f.anchor)
            scale = self.img_w / 660.0
            rx = (len(f.name) * 4.6 + 9) * scale
            ry = 10 * scale
            t.penup()
            t.color(PAL[f.color][0])
            t.pensize(2)
            import math
            pts = [(px + rx * math.cos(a * math.pi / 18), py + ry * math.sin(a * math.pi / 18))
                   for a in range(37)]
            t.goto(self.tpos(*pts[0]))
            t.pendown()
            for p in pts[1:]:
                t.goto(self.tpos(*p))
            t.penup()

        def travel_to_field(self, f, speed):
            t = self.turtle
            x = (self.cell_x(f.hi) + self.cell_x(f.lo) + self.cw) / 2.0
            y = self.reg_y("cell") - 4
            t.penup()
            t.color("#2E7D32")
            t.goto(self.tpos(x, y))

        def write_field_bits(self, f, value, color):
            t = self.turtle
            fsz = 14 if self.low_res else 17
            y = self.reg_y("cell") + self.reg_y("cellh") / 2 + fsz * 0.55
            t.color(color)
            for bit in range(f.hi, f.lo - 1, -1):
                t.penup()
                t.goto(self.tpos(self.cell_x(bit) + self.cw / 2, y))
                t.write(str((value >> bit) & 1), align="center",
                        font=("Courier", fsz, "bold"))

        def box_field(self, f):
            t = self.turtle
            x1, x2 = self.cell_x(f.hi) + 3, self.cell_x(f.lo) + self.cw - 3
            y1, y2 = self.reg_y("cell") + 3, self.reg_y("cell") + self.reg_y("cellh") - 3
            t.penup()
            t.color(PAL[f.color][0])
            t.pensize(2)
            t.goto(self.tpos(x1, y1))
            t.pendown()
            for p in ((x2, y1), (x2, y2), (x1, y2), (x1, y1)):
                t.goto(self.tpos(*p))
            t.penup()

        def write_nibbles(self, value):
            t = self.turtle
            fsz = 12 if self.low_res else 15
            t.color("#404040")
            for n in range(4):
                t.penup()
                t.goto(self.tpos(20 + (n * 4 + 2) * self.cw, self.reg_y("nibble") + fsz * 0.6))
                t.write("%X" % ((value >> (12 - 4 * n)) & 0xF), align="center",
                        font=("Helvetica", fsz, "bold"))
            t.goto(self.tpos(20 + 16 * self.cw + 2, self.reg_y("nibble") + 5))
            t.write("hex", align="left", font=("Helvetica", 8, "normal"))

        # ------------------------------------------------------------------
        def show_header(self):
            if self.header_win is not None and self.header_win.winfo_exists():
                self.header_win.deiconify()
                self.header_win.lift()
                self.fill_header()
                return
            w = tk.Toplevel(self.root)
            w.title("C Header")
            txt = tk.Text(w, width=78, height=34, font=self.f_mono, wrap="none")
            sb = tk.Scrollbar(w, command=txt.yview)
            txt.configure(yscrollcommand=sb.set)
            sb.pack(side="right", fill="y")
            txt.pack(side="left", fill="both", expand=True)
            self.header_win = w
            self.header_text = txt
            self.fill_header()

        def fill_header(self):
            self.header_win.title("C Header - " + self.circuit.title)
            self.header_text.configure(state="normal")
            self.header_text.delete("1.0", "end")
            self.header_text.insert("1.0", self.circuit.header())
            self.header_text.configure(state="disabled")

        def font_step(self, d):
            for f in self.fonts:
                f.configure(size=max(6, f.cget("size") + d))

    root = tk.Tk()
    app = App(root)
    if test_hook is not None:
        root.after(300, lambda: test_hook(app))
    root.mainloop()


# ===========================================================================
def main(argv):
    libpath = os.path.dirname(os.path.abspath(__file__))
    low_res = False
    seed = None
    i = 0
    while i < len(argv):
        a = argv[i].lstrip("-")
        if a in ("low_res", "lowres"):
            low_res = True
        elif a == "libpath" and i + 1 < len(argv):
            i += 1
            libpath = argv[i]
        elif a == "seed" and i + 1 < len(argv):
            i += 1
            seed = int(argv[i])
        elif a == "selftest":
            return 0 if selftest() else 1
        elif a == "debug":
            pass
        elif a in ("help", "h"):
            print("Usage:\n  regpractice [low_res] [libpath <path>] [seed <n>] [selftest]")
            return 0
        else:
            print("regpractice: unknown argument '%s' (try help)" % argv[i])
            return 1
        i += 1
    print("\nRegister Programming Practice Program Version %s\n" % VERSION)
    run_gui(libpath, low_res, seed)
    return 0


if __name__ == "__main__":
    if sys.version_info < (3, 8):
        sys.stderr.write("regpractice requires Python 3.8 or later\n")
        sys.exit(1)
    sys.exit(main(sys.argv[1:]))
