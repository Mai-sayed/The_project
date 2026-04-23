"""
compiler/tac.py
───────────────
Phase 4 — Optimised Intermediate Code Generation

Generates Three-Address Code (TAC) from the AST, then applies two
classical optimisation passes:

  1. Constant Folding   — evaluate constant expressions at compile time
  2. Dead Code Elimination — remove assignments to temporaries that are
                             never subsequently read

TAC instruction format
──────────────────────
  Each instruction is a dict:
  { "kind": str, "text": str, "raw": str, "folded": bool, "dead": bool }

  kind values:
    label   function / jump label
    begin   BeginFunc marker
    end     EndFunc marker
    param   parameter declaration or call argument
    assign  t = x op y  /  x = y
    call    t = call f, n
    branch  ifFalse t goto L
    jump    goto L
    io      print / read
    return  return t
    blank   empty separator line

Raw vs optimised text are both stored so the dashboard can show both.
"""

from __future__ import annotations
from typing import Any, Dict, List, Optional, Tuple


# ─── Instruction data class ───────────────────────────────────────────────────

def instr(kind: str, text: str, **extra) -> Dict[str, Any]:
    return {"kind": kind, "text": text, "raw": text, "folded": False, "dead": False, **extra}


# ─── TAC Generator ────────────────────────────────────────────────────────────

class TACGenerator:

    def __init__(self) -> None:
        self._temp  = 0
        self._label = 0
        self._code: List[Dict[str, Any]] = []

    # ── Helpers ──────────────────────────────────────────────────────────────

    def _t(self) -> str:
        self._temp += 1
        return f"t{self._temp}"

    def _L(self) -> str:
        self._label += 1
        return f"L{self._label}"

    def _emit(self, ins: Dict[str, Any]) -> None:
        self._code.append(ins)

    # ── Public entry ─────────────────────────────────────────────────────────

    def generate(self, ast: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Walk the AST and emit TAC instructions. Returns the raw instruction list."""
        for fn in ast.get("functions", []):
            self._gen_function(fn)
        return self._code

    # ── Function ─────────────────────────────────────────────────────────────

    def _gen_function(self, fn: Dict) -> None:
        name = fn.get("name", "?")
        self._emit(instr("label",  f"{name}:"))
        self._emit(instr("begin",  f"BeginFunc {name}"))
        for p in fn.get("params", []):
            self._emit(instr("param", f"  param {p.get('name','?')} : {p.get('dataType','?')}"))
        self._gen_block(fn.get("body"))
        self._emit(instr("end",    f"EndFunc {name}"))
        self._emit(instr("blank",  ""))

    # ── Block ─────────────────────────────────────────────────────────────────

    def _gen_block(self, block: Optional[Dict]) -> None:
        if not block:
            return
        for stmt in block.get("statements", []):
            self._gen_stmt(stmt)

    # ── Statement ────────────────────────────────────────────────────────────

    def _gen_stmt(self, stmt: Optional[Dict]) -> None:
        if not stmt:
            return
        kind = stmt.get("type")

        if kind == "VarDecl":
            if stmt.get("init"):
                t = self._gen_expr(stmt["init"])
                self._emit(instr("assign", f"  {stmt['name']} = {t}"))
            else:
                self._emit(instr("assign", f"  {stmt['name']}: {stmt.get('dataType','?')}"))

        elif kind == "ExprStmt":
            self._gen_expr(stmt.get("expr"))

        elif kind == "ReturnStmt":
            if stmt.get("value"):
                t = self._gen_expr(stmt["value"])
                self._emit(instr("return", f"  return {t}"))
            else:
                self._emit(instr("return", f"  return"))

        elif kind == "CoutStmt":
            for arg in stmt.get("args", []):
                t = self._gen_expr(arg)
                self._emit(instr("io", f"  print {t}"))

        elif kind == "CinStmt":
            for var in stmt.get("variables", []):
                self._emit(instr("io", f"  read {var}"))

        elif kind == "IfStmt":
            cond   = self._gen_expr(stmt.get("condition"))
            l_else = self._L()
            l_end  = self._L()
            self._emit(instr("branch", f"  ifFalse {cond} goto {l_else}"))
            self._gen_block(stmt.get("then"))
            if stmt.get("else"):
                self._emit(instr("jump",   f"  goto {l_end}"))
            self._emit(instr("label",  f"{l_else}:"))
            if stmt.get("else"):
                self._gen_block(stmt["else"])
                self._emit(instr("label", f"{l_end}:"))

        elif kind == "WhileStmt":
            l_top = self._L()
            l_end = self._L()
            self._emit(instr("label",  f"{l_top}:"))
            cond = self._gen_expr(stmt.get("condition"))
            self._emit(instr("branch", f"  ifFalse {cond} goto {l_end}"))
            self._gen_block(stmt.get("body"))
            self._emit(instr("jump",   f"  goto {l_top}"))
            self._emit(instr("label",  f"{l_end}:"))

        elif kind == "ForStmt":
            l_top = self._L()
            l_end = self._L()
            if stmt.get("init"):
                self._gen_stmt(stmt["init"])
            self._emit(instr("label",  f"{l_top}:"))
            if stmt.get("condition"):
                cond = self._gen_expr(stmt["condition"])
                self._emit(instr("branch", f"  ifFalse {cond} goto {l_end}"))
            self._gen_block(stmt.get("body"))
            if stmt.get("update"):
                self._gen_expr(stmt["update"])
            self._emit(instr("jump",   f"  goto {l_top}"))
            self._emit(instr("label",  f"{l_end}:"))

    # ── Expression ───────────────────────────────────────────────────────────

    def _gen_expr(self, expr: Optional[Dict]) -> str:
        """Recursively emit TAC for an expression and return the result operand."""
        if not expr:
            return "?"
        kind = expr.get("type")

        if kind == "Literal":
            return str(expr.get("value", "?"))

        if kind == "Identifier":
            return expr.get("name", "?")

        if kind == "FuncCall":
            for arg in expr.get("args", []):
                a = self._gen_expr(arg)
                self._emit(instr("param", f"  param {a}"))
            r = self._t()
            self._emit(instr("call", f"  {r} = call {expr.get('name','?')}, {len(expr.get('args',[]))}"))
            return r

        if kind == "UnaryOp":
            operand = self._gen_expr(expr.get("operand"))
            r       = self._t()
            self._emit(instr("assign", f"  {r} = {expr.get('op','')} {operand}"))
            return r

        if kind == "BinaryOp":
            op  = expr.get("op", "?")
            # assignment operators
            if op in ("=", "+=", "-=", "*=", "/="):
                rhs = self._gen_expr(expr.get("right"))
                lhs = self._expr_name(expr.get("left"))
                if op == "=":
                    self._emit(instr("assign", f"  {lhs} = {rhs}"))
                else:
                    real_op = op[0]   # + from +=, etc.
                    tmp     = self._t()
                    self._emit(instr("assign", f"  {tmp} = {lhs} {real_op} {rhs}"))
                    self._emit(instr("assign", f"  {lhs} = {tmp}"))
                return lhs
            # regular binary
            lt = self._gen_expr(expr.get("left"))
            rt = self._gen_expr(expr.get("right"))
            r  = self._t()
            self._emit(instr("assign", f"  {r} = {lt} {op} {rt}"))
            return r

        return "?"

    @staticmethod
    def _expr_name(expr: Optional[Dict]) -> str:
        if not expr:
            return "?"
        if expr.get("type") == "Identifier":
            return expr.get("name", "?")
        return "?"


# ─── Optimisation passes ──────────────────────────────────────────────────────

def _parse_assign_instr(text: str):
    """
    Parse a TAC assign instruction text into (dest, lhs, op, rhs).
    Returns None if it doesn't match a binary/unary/copy pattern.
    """
    import re
    # Binary: dest = a op b
    m = re.match(r"^\s*(\w+)\s*=\s*(\S+)\s*([\+\-\*\/\%])\s*(\S+)\s*$", text)
    if m:
        return m.group(1), m.group(2), m.group(3), m.group(4)
    return None


def _constant_fold(code: List[Dict]) -> List[Dict]:
    """
    Pass 1 — Constant Folding + Constant Propagation
    ─────────────────────────────────────────────────
    • Evaluate  t = <num> op <num>  at compile time.
    • Propagate known constant values into later uses.
    """
    import re

    bin_re   = re.compile(r"^\s*(\w+)\s*=\s*(-?[\d.]+)\s*([\+\-\*\/\%])\s*(-?[\d.]+)\s*$")
    copy_re  = re.compile(r"^\s*(\w+)\s*=\s*(-?[\d.]+)\s*$")
    var_re   = re.compile(r"^\s*(\w+)\s*=\s*(\w+)\s*$")

    consts: Dict[str, float] = {}
    out: List[Dict] = []

    def _sub_consts(text: str) -> Tuple[str, bool]:
        """Replace known constant temps on the RHS of an assignment."""
        if "=" not in text:
            return text, False
        lhs_part, rhs_part = text.split("=", 1)
        new_rhs = rhs_part
        for k, v in consts.items():
            val_str = str(int(v)) if v == int(v) else str(v)
            new_rhs = re.sub(rf"\b{re.escape(k)}\b", val_str, new_rhs)
        changed = new_rhs != rhs_part
        return lhs_part + "=" + new_rhs, changed

    for ins in code:
        if ins["kind"] != "assign":
            out.append(dict(ins))
            continue

        text = ins["text"]

        # 1. Binary fold: t = num op num
        m = bin_re.match(text)
        if m:
            dest, a, op, b = m.groups()
            try:
                fa, fb = float(a), float(b)
                if   op == "+": val = fa + fb
                elif op == "-": val = fa - fb
                elif op == "*": val = fa * fb
                elif op == "/": val = fa / fb if fb != 0 else None
                elif op == "%": val = fa % fb if fb != 0 else None
                else:           val = None
                if val is not None:
                    val_str = str(int(val)) if val == int(val) else f"{val:.6g}"
                    consts[dest] = float(val_str)
                    ni = dict(ins)
                    ni["text"]   = f"  {dest} = {val_str}   // folded: {a} {op} {b}"
                    ni["folded"] = True
                    out.append(ni)
                    continue
            except (ValueError, ZeroDivisionError):
                pass

        # 2. Copy constant: t = num
        m2 = copy_re.match(text)
        if m2:
            dest, val_str = m2.groups()
            consts[dest] = float(val_str)
            out.append(dict(ins))
            continue

        # 3. Copy propagation: t = known_temp
        m3 = var_re.match(text)
        if m3:
            dest, src = m3.groups()
            if src in consts:
                val_str = str(int(consts[src])) if consts[src] == int(consts[src]) else str(consts[src])
                consts[dest] = consts[src]
                ni = dict(ins)
                ni["text"]   = f"  {dest} = {val_str}   // propagated from {src}"
                ni["folded"] = True
                out.append(ni)
                continue

        # 4. Constant propagation into RHS
        new_text, changed = _sub_consts(text)
        ni = dict(ins)
        if changed:
            ni["text"]   = new_text.rstrip() + "   // propagated"
            ni["folded"] = True
            # Re-try folding the substituted instruction
            m4 = bin_re.match(new_text)
            if m4:
                dest2, a2, op2, b2 = m4.groups()
                try:
                    fa2, fb2 = float(a2), float(b2)
                    if   op2 == "+": val2 = fa2 + fb2
                    elif op2 == "-": val2 = fa2 - fb2
                    elif op2 == "*": val2 = fa2 * fb2
                    elif op2 == "/": val2 = fa2 / fb2 if fb2 != 0 else None
                    elif op2 == "%": val2 = fa2 % fb2 if fb2 != 0 else None
                    else:            val2 = None
                    if val2 is not None:
                        vs2 = str(int(val2)) if val2 == int(val2) else f"{val2:.6g}"
                        consts[dest2] = float(vs2)
                        ni["text"]   = f"  {dest2} = {vs2}   // folded: {a2} {op2} {b2}"
                        ni["folded"] = True
                except (ValueError, ZeroDivisionError):
                    pass
        out.append(ni)

    return out


def _common_subexpr_eliminate(code: List[Dict]) -> List[Dict]:
    """
    Pass 2 — Common Subexpression Elimination (CSE)
    ─────────────────────────────────────────────────
    If the same  a op b  computation appears more than once and neither
    a nor b has been reassigned in between, replace the second (and later)
    occurrences with a copy from the first result temp.
    """
    import re

    bin_re = re.compile(r"^\s*(\w+)\s*=\s*(\S+)\s*([\+\-\*\/\%<>=!&|]+)\s*(\S+)\s*")
    # expr_str → first temp that computed it
    expr_map: Dict[str, str] = {}
    # variables that have been written (invalidates CSE entries that use them)
    written: set = set()

    out: List[Dict] = []

    def _invalidate(var: str) -> None:
        """Remove CSE entries that depend on var."""
        to_del = [k for k, v in expr_map.items()
                  if re.search(rf"\b{re.escape(var)}\b", k)]
        for k in to_del:
            del expr_map[k]

    for ins in code:
        if ins["kind"] == "assign":
            m = bin_re.match(ins["text"])
            if m:
                dest, a, op, b = m.group(1), m.group(2), m.group(3), m.group(4)
                # Canonical key (commutative ops: sort operands)
                if op in ("+", "*", "==", "!="):
                    key = f"{min(a,b)} {op} {max(a,b)}"
                else:
                    key = f"{a} {op} {b}"

                if key in expr_map and expr_map[key] != dest:
                    # Replace with copy from earlier result
                    prev = expr_map[key]
                    ni = dict(ins)
                    ni["text"]   = f"  {dest} = {prev}   // CSE: reuse {key}"
                    ni["folded"] = True
                    out.append(ni)
                    written.add(dest)
                    continue
                else:
                    expr_map[key] = dest
                    written.add(dest)
            else:
                # Simple assignment: dest = src — invalidate dest in CSE map
                lhs_m = re.match(r"^\s*(\w+)\s*=", ins["text"])
                if lhs_m:
                    _invalidate(lhs_m.group(1))
                    written.add(lhs_m.group(1))
        elif ins["kind"] in ("call", "label", "begin", "end"):
            # Function boundaries — clear CSE map
            expr_map.clear()
            written.clear()

        out.append(dict(ins))

    return out


def _strength_reduce(code: List[Dict]) -> List[Dict]:
    """
    Pass 3 — Strength Reduction
    ────────────────────────────
    Replace expensive operations with cheaper equivalents:
      • x * 2   →  x + x
      • x * 1   →  x          (identity)
      • x * 0   →  0          (zero)
      • x / 1   →  x          (identity)
      • x ** 2  →  x * x      (if ever generated)
      • x * power-of-2  →  x << n  (noted in comment; kept as multiply for portability)
    """
    import re, math

    bin_re = re.compile(r"^\s*(\w+)\s*=\s*(\S+)\s*([\*\/])\s*(-?[\d.]+)\s*$")
    out: List[Dict] = []

    for ins in code:
        if ins["kind"] == "assign":
            m = bin_re.match(ins["text"])
            if m:
                dest, var, op, num_s = m.groups()
                try:
                    num = float(num_s)
                    ni  = dict(ins)
                    if op == "*":
                        if num == 0:
                            ni["text"]   = f"  {dest} = 0   // strength: {var} * 0"
                            ni["folded"] = True
                            out.append(ni)
                            continue
                        elif num == 1:
                            ni["text"]   = f"  {dest} = {var}   // strength: {var} * 1"
                            ni["folded"] = True
                            out.append(ni)
                            continue
                        elif num == 2:
                            ni["text"]   = f"  {dest} = {var} + {var}   // strength: x*2 → x+x"
                            ni["folded"] = True
                            out.append(ni)
                            continue
                        elif num > 0 and num == int(num) and (int(num) & (int(num)-1)) == 0:
                            shift = int(math.log2(int(num)))
                            ni["text"]   = f"  {dest} = {var} << {shift}   // strength: x*{int(num)} → x<<{shift}"
                            ni["folded"] = True
                            out.append(ni)
                            continue
                    elif op == "/":
                        if num == 1:
                            ni["text"]   = f"  {dest} = {var}   // strength: {var} / 1"
                            ni["folded"] = True
                            out.append(ni)
                            continue
                except ValueError:
                    pass
        out.append(dict(ins))

    return out


def _dead_code_eliminate(code: List[Dict]) -> List[Dict]:
    """
    Pass 4 — Dead Code Elimination
    ────────────────────────────────
    Marks any assignment (temp OR named variable) whose LHS value is never
    read in any subsequent instruction as dead.

    "Read" means the name appears:
      • on the RHS of any assignment
      • inside a return / io / param / branch / call instruction
    """
    import re

    TYPE_KW = frozenset({
        "int", "float", "double", "char", "bool", "void", "string",
        "param", "return", "print", "read", "call", "BeginFunc", "EndFunc",
    })

    # Collect every name that is READ anywhere in the code
    all_read: Set[str] = set()
    assign_lhs_re = re.compile(r"^\s*([a-zA-Z_]\w*)\s*=")

    for ins in code:
        text = ins.get("text", "")
        if ins["kind"] == "assign":
            eq = text.find("=")
            if eq != -1:
                rhs = text[eq + 1:]
                all_read.update(re.findall(r"\b[a-zA-Z_]\w*\b", rhs))
        elif ins["kind"] in ("return", "io", "param", "branch", "call"):
            all_read.update(re.findall(r"\b[a-zA-Z_]\w*\b", text))

    # Mark assignments whose LHS is never read
    out: List[Dict] = []
    for ins in code:
        if ins["kind"] not in ("assign", "decl"):
            out.append(ins)
            continue
        text = ins.get("text", "")
        lm = assign_lhs_re.match(text)
        if lm:
            dest = lm.group(1)
            if dest not in TYPE_KW and dest not in all_read:
                ni = dict(ins)
                ni["dead"] = True
                out.append(ni)
                continue
        out.append(ins)
    return out


def optimise(code: List[Dict]) -> List[Dict]:
    """
    Apply all four optimisation passes in order:
      1. Constant Folding + Propagation
      2. Common Subexpression Elimination
      3. Strength Reduction
      4. Dead Code Elimination
    """
    code = _constant_fold(code)
    code = _common_subexpr_eliminate(code)
    code = _strength_reduce(code)
    code = _dead_code_eliminate(code)
    return code


# ─── Convenience ─────────────────────────────────────────────────────────────

def generate_tac(ast: Dict[str, Any]) -> Dict[str, Any]:
    """
    Generate and optimise TAC from *ast*.
    Returns ``{"raw": […], "optimised": […]}``.
    """
    gen = TACGenerator()
    raw = gen.generate(ast)
    opt = optimise([dict(i) for i in raw])  # optimise a copy
    return {"raw": raw, "optimised": opt}


# ─── CLI smoke-test ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    from lexer     import Lexer
    from parser    import parse_tokens

    src = """
#include <iostream>
using namespace std;

int add(int a, int b) {
    int result = a + b;
    return result;
}

int main() {
    int x = 2 + 3;
    int y = x * 2;
    int z = 2 + 3;
    int w = x * 1;
    cout << y << endl;
    return 0;
}
"""
    tokens = Lexer().tokenize(src)
    parsed = parse_tokens(tokens)
    result = generate_tac(parsed["ast"])

    print("=== Raw TAC ===")
    for ins in result["raw"]:
        if ins["kind"] != "blank":
            print(ins["text"])

    print("\n=== Optimised TAC ===")
    for ins in result["optimised"]:
        if ins["kind"] == "blank":
            continue
        if ins["kind"] == "label":
            print(ins["text"])
            continue
        tag = "[DEAD] " if ins.get("dead") else ("[OPT]  " if ins.get("folded") else "       ")
        print(tag + ins["text"])
