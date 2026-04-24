"""
compiler/cfg.py
───────────────
Context-Free Grammar for the C++ subset supported by this compiler.

This module is *documentation + data* — it is not used at runtime by the
parser (which is hand-written recursive descent), but it:

  • defines the formal grammar in a structured, machine-readable way
  • provides a pretty-printer for the CFG
  • provides a FIRST-set calculator (useful for LL(1) analysis reference)
  • provides an LR(1) table generator (for reference / study)

Grammar (matches the project specification exactly)
────────────────────────────────────────────────────
  Program        → Preproc* UsingDirective* Decl* FunctionDef*
  Preproc        → #include < id > | #include " id "
  UsingDirective → using namespace id ;
  FunctionDef    → Type id ( Params ) Block
  Params         → ε | Param (, Param)*
  Param          → Type id
  Block          → { Stmt* }
  Stmt           → VarDecl | ExprStmt | ReturnStmt | CoutStmt | CinStmt
  VarDecl        → Type id (= Expr)? ;
  CoutStmt       → cout (<< Expr)+ ;
  CinStmt        → cin (>> id)+ ;
  ReturnStmt     → return Expr? ;
  ExprStmt       → Expr ;
  Expr           → Assign
  Assign         → Compar | Compar (= | += | -= | *= | /=) Assign
  Compar         → AddSub | AddSub (== | != | < | > | <= | >= | && | ||) Compar
  AddSub         → MulDiv | MulDiv (+ | -) AddSub
  MulDiv         → Unary  | Unary  (* | / | %) MulDiv
  Unary          → Primary | (! | - | ++ | --) Unary
  Primary        → num | str | true | false | id (Expr*)? | ( Expr )
  Type           → int | float | double | char | bool | void | string

Non-terminals  : PascalCase strings
Terminals      : lowercase / quoted symbols, e.g. "int", "id", "num"
ε              : empty string (epsilon)
"""

from __future__ import annotations
from typing import Dict, FrozenSet, List, Optional, Set, Tuple


# ─── Terminal set ─────────────────────────────────────────────────────────────

TERMINALS: FrozenSet[str] = frozenset({
    # literals
    "id", "num", "str",
    # types
    "int", "float", "double", "char", "bool", "void", "string",
    # keywords
    "return", "true", "false",
    "using", "namespace",
    # stream
    "cout", "cin",
    # punctuation
    "(", ")", "{", "}", ";", ",", "<", ">", '"',
    # assignment operators
    "=", "+=", "-=", "*=", "/=",
    # comparison / logical operators
    "==", "!=", "<=", ">=", "&&", "||",
    # arithmetic / unary operators
    "!", "++", "--", "+", "-", "*", "/", "%",
    # stream operators
    "<<", ">>",
    # preprocessor
    "#include",
    # epsilon
    "ε",
    # end-of-input marker used by LR tables
    "$",
})


# ─── Productions ─────────────────────────────────────────────────────────────
#
# Format: (NonTerminal, [ [symbols…], [symbols…], … ])
# Each inner list is one alternative (right-hand side).
# "Program'" is the augmented start rule needed for LR(1) construction only.

PRODUCTIONS: List[Tuple[str, List[List[str]]]] = [

    # ── Augmented start (LR internal) ────────────────────────────────────────
    ("Program'", [
        ["Program"],
    ]),

    # ── Top-level structure ───────────────────────────────────────────────────
    # Program → Preproc* UsingDirective* Decl* FunctionDef*
    # Modelled with recursive list non-terminals so the grammar stays context-free.
    ("Program", [
        ["PreprocList", "UsingList", "DeclList", "FuncList"],
    ]),

    ("PreprocList", [
        ["ε"],
        ["Preproc", "PreprocList"],
    ]),

    # Preproc → #include < id >  |  #include " id "
    ("Preproc", [
        ["#include", "<", "id", ">"],
        ["#include", '"', "id", '"'],
    ]),

    ("UsingList", [
        ["ε"],
        ["UsingDirective", "UsingList"],
    ]),

    # UsingDirective → using namespace id ;
    ("UsingDirective", [
        ["using", "namespace", "id", ";"],
    ]),

    ("DeclList", [
        ["ε"],
        ["VarDecl", "DeclList"],
    ]),

    ("FuncList", [
        ["ε"],
        ["FunctionDef", "FuncList"],
    ]),

    # ── Function definition ───────────────────────────────────────────────────
    # FunctionDef → Type id ( Params ) Block
    ("FunctionDef", [
        ["Type", "id", "(", "Params", ")", "Block"],
    ]),

    # Params → ε | Param (, Param)*
    ("Params", [
        ["ε"],
        ["Param", "ParamTail"],
    ]),
    ("ParamTail", [
        ["ε"],
        [",", "Param", "ParamTail"],
    ]),

    # Param → Type id
    ("Param", [
        ["Type", "id"],
    ]),

    # ── Block & statements ────────────────────────────────────────────────────
    # Block → { Stmt* }
    ("Block", [
        ["{", "StmtList", "}"],
    ]),
    ("StmtList", [
        ["ε"],
        ["Stmt", "StmtList"],
    ]),

    # Stmt → VarDecl | ExprStmt | ReturnStmt | CoutStmt | CinStmt
    ("Stmt", [
        ["VarDecl"],
        ["ExprStmt"],
        ["ReturnStmt"],
        ["CoutStmt"],
        ["CinStmt"],
    ]),

    # VarDecl → Type id (= Expr)? ;
    ("VarDecl", [
        ["Type", "id", ";"],
        ["Type", "id", "=", "Expr", ";"],
    ]),

    # CoutStmt → cout (<< Expr)+ ;
    ("CoutStmt", [
        ["cout", "CoutArgs", ";"],
    ]),
    ("CoutArgs", [
        ["<<", "Expr"],
        ["<<", "Expr", "CoutArgs"],
    ]),

    # CinStmt → cin (>> id)+ ;
    ("CinStmt", [
        ["cin", "CinArgs", ";"],
    ]),
    ("CinArgs", [
        [">>", "id"],
        [">>", "id", "CinArgs"],
    ]),

    # ReturnStmt → return Expr? ;
    ("ReturnStmt", [
        ["return", ";"],
        ["return", "Expr", ";"],
    ]),

    # ExprStmt → Expr ;
    ("ExprStmt", [
        ["Expr", ";"],
    ]),

    # ── Expression grammar (precedence stratified) ────────────────────────────
    # Expr → Assign
    ("Expr", [
        ["Assign"],
    ]),

    # Assign → Compar | Compar (= | += | -= | *= | /=) Assign
    ("Assign", [
        ["Compar"],
        ["Compar", "=",  "Assign"],
        ["Compar", "+=", "Assign"],
        ["Compar", "-=", "Assign"],
        ["Compar", "*=", "Assign"],
        ["Compar", "/=", "Assign"],
    ]),

    # Compar → AddSub | AddSub (== | != | < | > | <= | >= | && | ||) Compar
    ("Compar", [
        ["AddSub"],
        ["AddSub", "==", "Compar"],
        ["AddSub", "!=", "Compar"],
        ["AddSub", "<",  "Compar"],
        ["AddSub", ">",  "Compar"],
        ["AddSub", "<=", "Compar"],
        ["AddSub", ">=", "Compar"],
        ["AddSub", "&&", "Compar"],
        ["AddSub", "||", "Compar"],
    ]),

    # AddSub → MulDiv | MulDiv (+ | -) AddSub
    ("AddSub", [
        ["MulDiv"],
        ["MulDiv", "+", "AddSub"],
        ["MulDiv", "-", "AddSub"],
    ]),

    # MulDiv → Unary | Unary (* | / | %) MulDiv
    ("MulDiv", [
        ["Unary"],
        ["Unary", "*", "MulDiv"],
        ["Unary", "/", "MulDiv"],
        ["Unary", "%", "MulDiv"],
    ]),

    # Unary → Primary | (! | - | ++ | --) Unary
    ("Unary", [
        ["Primary"],
        ["!",  "Unary"],
        ["-",  "Unary"],
        ["++", "Unary"],
        ["--", "Unary"],
    ]),

    # Primary → num | str | true | false | id (Expr*)? | ( Expr )
    ("Primary", [
        ["num"],
        ["str"],
        ["true"],
        ["false"],
        ["id"],
        ["id", "(", "ArgList", ")"],
        ["(", "Expr", ")"],
    ]),

    # ArgList for function calls
    ("ArgList", [
        ["ε"],
        ["Expr", "ArgTail"],
    ]),
    ("ArgTail", [
        ["ε"],
        [",", "Expr", "ArgTail"],
    ]),

    # ── Type ─────────────────────────────────────────────────────────────────
    # Type → int | float | double | char | bool | void | string
    ("Type", [
        ["int"], ["float"], ["double"], ["char"],
        ["bool"], ["void"], ["string"],
    ]),
]


# ─── Precomputed flat production list ────────────────────────────────────────
# FLAT_RULES[i] = (lhs: str, rhs: List[str])
# Avoids repeated linear scans through PRODUCTIONS in the LR builder.

FLAT_RULES: List[Tuple[str, List[str]]] = [
    (nt, alt)
    for nt, alts in PRODUCTIONS
    for alt in alts
]

# First flat index for each NT — used to enumerate all rules of a NT quickly.
_NT_FIRST_FLAT: Dict[str, int] = {}
_fi = 0
for _nt, _alts in PRODUCTIONS:
    _NT_FIRST_FLAT[_nt] = _fi
    _fi += len(_alts)

# ─── Index for fast lookup ───────────────────────────────────────────────────

NT_SET:   FrozenSet[str]            = frozenset(nt for nt, _ in PRODUCTIONS)
PROD_MAP: Dict[str, List[List[str]]] = {nt: alts for nt, alts in PRODUCTIONS}


# ─── Pretty-printer ───────────────────────────────────────────────────────────

def print_cfg(numbered: bool = True) -> None:
    """Print the CFG to stdout (skips the internal augmented start rule)."""
    print("Context-Free Grammar  —  C++ subset")
    print("═" * 64)
    rule_num = 1
    for nt, alts in PRODUCTIONS:
        if nt == "Program'":
            continue
        for i, alt in enumerate(alts):
            prefix = f"{rule_num:>3}. " if numbered else "     "
            lhs    = nt if i == 0 else " " * len(nt)
            arrow  = "→" if i == 0 else "|"
            rhs    = "  ".join(alt)
            print(f"{prefix}{lhs:<20} {arrow}  {rhs}")
            rule_num += 1
    print()


# ─── FIRST sets ──────────────────────────────────────────────────────────────

def _first(symbol: str, memo: Dict) -> Set[str]:
    if symbol in memo:
        return memo[symbol]
    memo[symbol] = set()
    if symbol not in NT_SET:       # terminal or ε — base case
        memo[symbol] = {symbol}
        return memo[symbol]
    for alt in PROD_MAP.get(symbol, []):
        i = 0
        while i < len(alt):
            f = _first(alt[i], memo)
            memo[symbol] |= (f - {"ε"})
            if "ε" not in f:
                break
            i += 1
        else:
            memo[symbol].add("ε")
    return memo[symbol]


def compute_first_sets() -> Dict[str, Set[str]]:
    memo: Dict = {}
    for nt in NT_SET:
        _first(nt, memo)
    return {nt: memo[nt] for nt in NT_SET}


def print_first_sets() -> None:
    first = compute_first_sets()
    print("FIRST sets")
    print("─" * 56)
    for nt, _ in PRODUCTIONS:
        if nt == "Program'":
            continue
        symbols = ", ".join(sorted(first.get(nt, set())))
        print(f"  FIRST({nt:<22}) = {{ {symbols} }}")
    print()


# ─── LR(1) Item ──────────────────────────────────────────────────────────────

class LRItem:
    """
    An LR(1) item: [A → α · β, lookahead]

    prod_idx  — index into FLAT_RULES
    dot_pos   — position of the dot within the RHS
    lookahead — single lookahead terminal (string)
    """

    __slots__ = ("prod_idx", "dot_pos", "lookahead", "_hash")

    def __init__(self, prod_idx: int, dot_pos: int, lookahead: str) -> None:
        self.prod_idx  = prod_idx
        self.dot_pos   = dot_pos
        self.lookahead = lookahead
        self._hash     = hash((prod_idx, dot_pos, lookahead))

    @property
    def lhs(self) -> str:
        return FLAT_RULES[self.prod_idx][0]

    @property
    def rhs(self) -> List[str]:
        return FLAT_RULES[self.prod_idx][1]

    def is_complete(self) -> bool:
        return self.dot_pos >= len(self.rhs)

    def next_symbol(self) -> Optional[str]:
        rhs = self.rhs
        return rhs[self.dot_pos] if self.dot_pos < len(rhs) else None

    def advance(self) -> "LRItem":
        return LRItem(self.prod_idx, self.dot_pos + 1, self.lookahead)

    def get_production(self) -> Tuple[str, List[str]]:
        return FLAT_RULES[self.prod_idx]

    def __eq__(self, other: object) -> bool:
        return (isinstance(other, LRItem)
                and self._hash     == other._hash
                and self.prod_idx  == other.prod_idx
                and self.dot_pos   == other.dot_pos
                and self.lookahead == other.lookahead)

    def __hash__(self) -> int:
        return self._hash

    def __repr__(self) -> str:
        lhs, rhs = self.get_production()
        before = " ".join(rhs[:self.dot_pos])
        after  = " ".join(rhs[self.dot_pos:])
        form   = f"{before} · {after}".strip()
        return f"[{lhs} → {form}, {self.lookahead}]"


# ─── LR(1) Parser-Table Generator ────────────────────────────────────────────

class LRParser:
    """
    Builds LR(1) ACTION and GOTO tables from the grammar above.

    Usage
    ─────
        p = build_lr_parser()
        action = p.get_action(state, token)   # e.g. "shift 5" / "reduce 3" / "accept"
        goto   = p.get_goto(state, nt)        # int next-state

    Performance
    ───────────
    All closure computations are memoised by frozenset of items.
    FLAT_RULES and _NT_FIRST_FLAT avoid repeated linear scans.
    """

    def __init__(self) -> None:
        self.first_sets: Dict[str, Set[str]]              = compute_first_sets()
        self.items_list: List[FrozenSet[LRItem]]          = []
        self.action_table: Dict[Tuple[int, str], str]     = {}
        self.goto_table:   Dict[Tuple[int, str], int]     = {}
        self._closure_cache: Dict[FrozenSet[LRItem],
                                  FrozenSet[LRItem]]      = {}
        self._build_tables()

    # ── Closure ──────────────────────────────────────────────────────────────

    def _closure(self, items: FrozenSet[LRItem]) -> FrozenSet[LRItem]:
        """LR(1) closure — memoised."""
        if items in self._closure_cache:
            return self._closure_cache[items]

        closure: Set[LRItem]  = set(items)
        worklist: List[LRItem] = list(items)

        while worklist:
            item = worklist.pop()
            sym  = item.next_symbol()
            if sym is None or sym == "ε" or sym not in PROD_MAP:
                continue

            # FIRST(β a)  where β = symbols after sym, a = item.lookahead
            after       = item.rhs[item.dot_pos + 1:]
            lookaheads: Set[str] = set()
            all_nullable = True
            for s in after:
                fs = self.first_sets.get(s, {s})
                lookaheads |= (fs - {"ε"})
                if "ε" not in fs:
                    all_nullable = False
                    break
            if all_nullable:
                lookaheads.add(item.lookahead)

            base = _NT_FIRST_FLAT[sym]
            for rule_idx, _ in enumerate(PROD_MAP[sym]):
                flat_idx = base + rule_idx
                for la in lookaheads:
                    new_item = LRItem(flat_idx, 0, la)
                    if new_item not in closure:
                        closure.add(new_item)
                        worklist.append(new_item)

        result = frozenset(closure)
        self._closure_cache[items] = result
        return result

    # ── Goto ─────────────────────────────────────────────────────────────────

    def _goto(self, state: FrozenSet[LRItem], symbol: str) -> FrozenSet[LRItem]:
        moved: Set[LRItem] = {
            item.advance()
            for item in state
            if not item.is_complete() and item.next_symbol() == symbol
        }
        return self._closure(frozenset(moved)) if moved else frozenset()

    # ── Table construction ────────────────────────────────────────────────────

    def _build_tables(self) -> None:
        start_item = LRItem(_NT_FIRST_FLAT["Program'"], 0, "$")
        initial    = self._closure(frozenset({start_item}))

        state_map: Dict[FrozenSet[LRItem], int] = {initial: 0}
        self.items_list = [initial]

        i = 0
        while i < len(self.items_list):
            state = self.items_list[i]

            # Collect symbols after dots
            next_syms: Set[str] = {
                item.next_symbol()
                for item in state
                if not item.is_complete() and item.next_symbol() != "ε"
            }
            next_syms.discard(None)  # type: ignore[arg-type]

            for sym in next_syms:
                target = self._goto(state, sym)  # type: ignore[arg-type]
                if not target:
                    continue
                if target not in state_map:
                    state_map[target] = len(self.items_list)
                    self.items_list.append(target)
                j = state_map[target]

                if sym in NT_SET:
                    self.goto_table[(i, sym)] = j
                elif sym in TERMINALS:
                    key = (i, sym)
                    # Shift wins over reduce on conflict
                    if key not in self.action_table or self.action_table[key].startswith("reduce"):
                        self.action_table[key] = f"shift {j}"

            # Reductions & accept
            for item in state:
                if not item.is_complete():
                    continue
                if item.lhs == "Program'" and item.lookahead == "$":
                    self.action_table[(i, "$")] = "accept"
                else:
                    key = (i, item.lookahead)
                    if key not in self.action_table or self.action_table[key].startswith("reduce"):
                        self.action_table[key] = f"reduce {item.prod_idx}"

            i += 1

    # ── Public API ────────────────────────────────────────────────────────────

    def get_action(self, state: int, token: str) -> Optional[str]:
        """Return action string for (state, token), or None if no entry."""
        return self.action_table.get((state, token))

    def get_goto(self, state: int, nt: str) -> Optional[int]:
        """Return GOTO state for (state, nt), or None if no entry."""
        return self.goto_table.get((state, nt))


# ─── Convenience functions ────────────────────────────────────────────────────

def build_lr_parser() -> LRParser:
    """Build and return the LR(1) parser tables."""
    return LRParser()


def print_lr_tables(parser: LRParser) -> None:
    """Print LR(1) ACTION and GOTO tables to stdout."""
    print(f"\nLR(1) parser: {len(parser.items_list)} states  |  "
          f"{len(parser.action_table)} action entries  |  "
          f"{len(parser.goto_table)} goto entries")

    print("\nACTION Table")
    print("─" * 56)
    print(f"  {'State':<6}  {'Token':<18}  Action")
    print("─" * 56)
    for (state, token), action in sorted(parser.action_table.items()):
        print(f"  {state:<6}  {token:<18}  {action}")

    print("\nGOTO Table")
    print("─" * 56)
    print(f"  {'State':<6}  {'NonTerminal':<22}  → State")
    print("─" * 56)
    for (state, nt), target in sorted(parser.goto_table.items()):
        print(f"  {state:<6}  {nt:<22}  {target}")


# ─── CLI ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    print_cfg()
    print_first_sets()
    print("Building LR(1) tables … ", end="", flush=True)
    p = build_lr_parser()
    print(f"done.  {len(p.items_list)} states.")
    if "--tables" in sys.argv:
        print_lr_tables(p)
