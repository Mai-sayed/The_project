"""
compiler/parser.py
──────────────────
Phase 2 — Syntax Analyser
Enhanced Recursive-Descent Parser with:
  • Debug output showing token, state, and actions
  • Detailed error messages with line/column info
  • Better token-to-terminal mapping aligned with CFG
  • Error recovery and graceful failure modes

Grammar coverage
────────────────
  • C++ function definitions (return-type, name, param list, body)
  • Variable declarations with optional initialiser
  • Expressions: assignment, comparison, additive, multiplicative, unary, primary
  • Statements: return, cout, cin, expression
  • Preprocessor directives are preserved in the AST (not parsed further)

Output
──────
  • ast  : a nested dict (JSON-serialisable) — the Abstract Syntax Tree
  • steps: list of derivation steps
  • errors: list of parse errors
"""

from __future__ import annotations
import json
from typing import Any, Dict, List, Optional

from lexer import TK, Token


# ─── AST node factories ───────────────────────────────────────────────────────

def node(node_type: str, **kwargs) -> Dict[str, Any]:
    return {"type": node_type, **kwargs}


# ─── Parser ───────────────────────────────────────────────────────────────────

class Parser:
    """
    Enhanced recursive-descent parser with:
    • Detailed debug output
    • Better error messages
    • Token-to-CFG-terminal mapping
    • Error recovery
    """

    def __init__(self, tokens: List[Token], debug: bool = False) -> None:
        self._all = tokens
        self._toks = [t for t in tokens if t.kind not in (TK.COMMENT, TK.PREPROC, TK.EOF)]
        self._preprocTokens = [t for t in tokens if t.kind is TK.PREPROC]
        self._pos  = 0
        self.debug = debug
        self.steps: List[Dict[str, str]] = []
        self.errors: List[Dict[str, Any]] = []
        self._validate_preprocessor_directives()

    # ── Public ──────────────────────────────────────────────────────────────

    def parse(self) -> Dict[str, Any]:
        """Entry point. Returns the AST for the whole translation unit."""
        return self._parse_program()

    # ── Derivation recording ─────────────────────────────────────────────────

    def _reduce(self, rule: str, form: str = "") -> None:
        """Record a REDUCE step (handle → non-terminal)."""
        self.steps.append({"rule": rule, "sentential_form": form})

    # ── Token stream helpers ─────────────────────────────────────────────────

    def _peek(self, offset: int = 0) -> Token:
        """Peek at token without consuming."""
        idx = self._pos + offset
        if idx < len(self._toks):
            return self._toks[idx]
        return Token(TK.EOF, "", 0, 0)

    def _consume(self, kind: Optional[TK] = None, value: Optional[str] = None) -> Optional[Token]:
        """Consume and return token if it matches kind/value, else error."""
        t = self._peek()
        
        if t.kind is TK.EOF:
            self._error(f"Unexpected EOF (expected {kind} '{value}')", t)
            return None
        
        if kind and t.kind is not kind:
            self._error(f"Expected {kind.name}, got {t.kind.name} '{t.value}'", t)
            return None
        
        if value and t.value != value:
            self._error(f"Expected '{value}', got '{t.value}'", t)
            return None
        
        if self.debug:
            term = self._token_to_terminal(t)
            print(f"  ✓ Consume {term:<15} = '{t.value}'")
        
        self._pos += 1
        return t

    def _match(self, kind: Optional[TK] = None, value: Optional[str] = None) -> bool:
        """Check if next token matches (without consuming)."""
        t = self._peek()
        ok = True
        if kind:  ok = ok and (t.kind is kind)
        if value: ok = ok and (t.value == value)
        return ok

    def _skip_until(self, *values: str) -> None:
        """Error recovery: skip tokens until one of *values* found."""
        while not self._match(TK.EOF) and self._peek().value not in values:
            if self.debug:
                print(f"  ⊘ Skip token '{self._peek().value}'")
            self._pos += 1

    def _token_to_terminal(self, tok: Token) -> str:
        """Map lexer token to CFG terminal symbol."""
        if tok.kind == TK.EOF:
            return "$"
        elif tok.kind == TK.NUMBER:
            return "num"
        elif tok.kind == TK.STRING:
            return "str"
        elif tok.kind == TK.CHAR_LIT:
            return "char_lit"
        elif tok.kind == TK.TYPE:
            return tok.value  # int, float, double, etc.
        elif tok.kind == TK.KEYWORD:
            if tok.value in ("true", "false", "return", "break", "continue"):
                return tok.value
            return "id"
        elif tok.kind == TK.IDENT:
            # Special stream identifiers
            if tok.value in ("cout", "cin", "endl"):
                return tok.value
            return "id"
        elif tok.kind == TK.OP:
            return tok.value
        elif tok.kind == TK.PUNCT:
            return tok.value
        else:
            return "id"

    def _error(self, msg: str, tok: Optional[Token]) -> None:
        """Record a parse error."""
        if tok is None:
            tok = self._peek()
        
        line = tok.line if tok else "?"
        col = tok.col if tok else "?"
        self.errors.append({"msg": msg, "line": line, "col": col})
        
        if self.debug:
            print(f"  ✗ ERROR at L{line}:C{col}: {msg}")

    def _validate_preprocessor_directives(self) -> None:
        """Validate preprocessor directives at parse time."""
        import re
        for tok in self._preprocTokens:
            if tok.value.startswith("#include"):
                if not re.match(r'^\s*#\s*include\s*[<"]([^>"]*)[>"]', tok.value):
                    if "<" in tok.value and ">" not in tok.value:
                        self.errors.append({"msg": "Syntax error: #include missing closing '>'", "line": tok.line, "col": tok.col})
                    elif '"' in tok.value and tok.value.count('"') == 1:
                        self.errors.append({"msg": "Syntax error: #include missing closing '\"'", "line": tok.line, "col": tok.col})
                    else:
                        self.errors.append({"msg": "Syntax error: malformed #include directive", "line": tok.line, "col": tok.col})

    # ── Grammar productions ──────────────────────────────────────────────────

    def _parse_program(self) -> Dict[str, Any]:
        """Program → Preproc* UsingDirective* Decl* FunctionDef*"""
        if self.debug:
            print("\n─── Parsing Program ───")
        
        self._reduce("Program → Preproc* UsingDirective* Decl* FunctionDef*")
        declarations: List[Dict] = []
        functions:    List[Dict] = []
        includes = [{"directive": t.value, "lib": t.lib} for t in self._preprocTokens]

        while not self._match(TK.EOF):
            t = self._peek()
            # Function: type ident (
            if t.kind in (TK.TYPE, TK.KEYWORD) and self._peek(1).kind is TK.IDENT and self._peek(2).value == "(":
                functions.append(self._parse_function_def())
            elif t.kind is TK.TYPE:
                declarations.append(self._parse_var_decl())
            elif t.kind is TK.KEYWORD and t.value == "using":
                using = self._parse_using_directive()
                if using:
                    declarations.append(using)
            elif t.kind is TK.KEYWORD and t.value == "namespace":
                self._error("Unsupported top-level namespace directive", t)
                self._pos += 1
                while not self._match(TK.PUNCT, ";"):
                    if self._match(TK.EOF): break
                    self._pos += 1
            else:
                self._error(f"Unexpected token at top-level: '{t.value}'", t)
                self._pos += 1

        return node("Program", includes=includes, declarations=declarations, functions=functions)

    def _parse_function_def(self) -> Dict[str, Any]:
        """FunctionDef → Type id ( Params ) Block"""
        if self.debug:
            print(f"\n  ─ Function: {self._peek(1).value if self._peek(1).kind is TK.IDENT else '?'}")
        
        self._reduce("FunctionDef → Type id ( Params ) Block")
        ret_tok  = self._consume()
        name_tok = self._consume(TK.IDENT)
        self._consume(TK.PUNCT, "(")
        params = self._parse_params()
        self._consume(TK.PUNCT, ")")
        body   = self._parse_block()
        return node("FunctionDef",
                    returnType=ret_tok.value if ret_tok else None,
                    name=name_tok.value if name_tok else None,
                    params=params,
                    body=body)

    def _parse_params(self) -> List[Dict]:
        """Params → ε | Param (, Param)*"""
        self._reduce("Params → ε | Param (, Param)*")
        params: List[Dict] = []
        while not self._match(TK.PUNCT, ")") and not self._match(TK.EOF):
            ty   = self._consume()
            name = self._consume(TK.IDENT)
            params.append(node("Param",
                               dataType=ty.value if ty else None,
                               name=name.value if name else None))
            if self._match(TK.PUNCT, ","):
                self._consume(TK.PUNCT, ",")
        return params

    def _parse_block(self) -> Dict[str, Any]:
        """Block → { Stmt* }"""
        self._reduce("Block → { Stmt* }")
        self._consume(TK.PUNCT, "{")
        stmts: List[Dict] = []
        while not self._match(TK.PUNCT, "}") and not self._match(TK.EOF):
            stmts.append(self._parse_stmt())
        self._consume(TK.PUNCT, "}")
        return node("Block", statements=stmts)

    def _parse_stmt(self) -> Dict[str, Any]:
        """Stmt → VarDecl | ExprStmt | ReturnStmt | CoutStmt | CinStmt"""
        t = self._peek()
        if t.kind is TK.IDENT and t.value == "cout":
            return self._parse_cout()
        if t.kind is TK.IDENT and t.value == "cin":
            return self._parse_cin()
        if t.kind is TK.KEYWORD:
            if t.value == "return": return self._parse_return()
            if t.value in ("if", "while", "for", "do"):
                self._error(f"Unsupported construct '{t.value}'", t)
                self._pos += 1
                self._skip_until(";", "}")
                return node("ErrorStmt", value=t.value)
        if t.kind is TK.TYPE:
            return self._parse_var_decl()
        if t.kind is TK.IDENT:
            return self._parse_expr_stmt()
        
        self._error(f"Unexpected statement start: '{t.value}'", t)
        self._pos += 1
        return node("Unknown", value=t.value)

    def _parse_cout(self) -> Dict[str, Any]:
        """CoutStmt → cout (<< Expr)+ ;"""
        self._reduce("CoutStmt → cout (<< Expr)+ ;")
        self._consume(TK.IDENT)  # "cout"
        args: List[Dict] = []
        while self._match(TK.OP, "<<"):
            self._consume(TK.OP, "<<")
            args.append(self._parse_expr())
        self._consume(TK.PUNCT, ";")
        return node("CoutStmt", args=args)

    def _parse_cin(self) -> Dict[str, Any]:
        """CinStmt → cin (>> id)+ ;"""
        self._reduce("CinStmt → cin (>> id)+ ;")
        self._consume(TK.IDENT)  # "cin"
        variables: List[str] = []
        while self._match(TK.OP, ">>"):
            self._consume(TK.OP, ">>")
            id_tok = self._consume(TK.IDENT)
            if id_tok:
                variables.append(id_tok.value)
        self._consume(TK.PUNCT, ";")
        return node("CinStmt", variables=variables)

    def _parse_using_directive(self) -> Optional[Dict[str, Any]]:
        """UsingDirective → using namespace id ;"""
        self._reduce("UsingDirective → using namespace id ;")
        self._consume(TK.KEYWORD, "using")
        self._consume(TK.KEYWORD, "namespace")
        name_tok = self._consume(TK.IDENT)
        self._consume(TK.PUNCT, ";")
        return node("UsingDirective", namespace=name_tok.value if name_tok else None)

    def _parse_return(self) -> Dict[str, Any]:
        """ReturnStmt → return Expr? ;"""
        self._reduce("ReturnStmt → return Expr? ;")
        self._consume(TK.KEYWORD, "return")
        value = None
        if not self._match(TK.PUNCT, ";"):
            value = self._parse_expr()
        self._consume(TK.PUNCT, ";")
        return node("ReturnStmt", value=value)

    def _parse_var_decl(self, no_semi: bool = False) -> Dict[str, Any]:
        """VarDecl → Type id (= Expr)? ;"""
        self._reduce("VarDecl → Type id (= Expr)? ;")
        ty   = self._consume()
        name = self._consume(TK.IDENT)
        init = None
        if self._match(TK.OP, "="):
            self._consume(TK.OP, "=")
            init = self._parse_expr()
        if not no_semi:
            self._consume(TK.PUNCT, ";")
        return node("VarDecl",
                    dataType=ty.value if ty else None,
                    name=name.value if name else None,
                    init=init)

    def _parse_expr_stmt(self) -> Dict[str, Any]:
        """ExprStmt → Expr ;"""
        self._reduce("ExprStmt → Expr ;")
        expr = self._parse_expr()
        self._consume(TK.PUNCT, ";")
        return node("ExprStmt", expr=expr)

    # ── Expression hierarchy (precedence climbing) ───────────────────────────

    def _parse_expr(self) -> Dict[str, Any]:
        """Expr → Assign"""
        self._reduce("Expr → Assign")
        return self._parse_assign()

    def _parse_assign(self) -> Dict[str, Any]:
        """Assign → Compar | Compar (= | += | -= | *= | /=) Assign"""
        left = self._parse_compar()
        if self._peek().kind is TK.OP and self._peek().value in ("=", "+=", "-=", "*=", "/="):
            op = self._consume()
            if self._peek().kind is TK.OP and self._peek().value in ("=", "+=", "-=", "*=", "/="):
                self._error(f"Unexpected consecutive assignment operators", self._peek())
                return left
            right = self._parse_assign()
            self._reduce(f"Assign → Compar {op.value} Assign")
            return node("BinaryOp", op=op.value, left=left, right=right)
        return left

    def _parse_compar(self) -> Dict[str, Any]:
        """Compar → AddSub | AddSub (== | != | < | > | <= | >= | && | ||) Compar"""
        left = self._parse_addsub()
        _OPS = {"==", "!=", "<", ">", "<=", ">=", "&&", "||"}
        while self._peek().kind is TK.OP and self._peek().value in _OPS:
            op    = self._consume()
            right = self._parse_addsub()
            self._reduce(f"Compar → AddSub {op.value} Compar")
            left  = node("BinaryOp", op=op.value, left=left, right=right)
        return left

    def _parse_addsub(self) -> Dict[str, Any]:
        """AddSub → MulDiv | MulDiv (+ | -) AddSub"""
        left = self._parse_muldiv()
        while self._peek().kind is TK.OP and self._peek().value in ("+", "-"):
            op    = self._consume()
            right = self._parse_muldiv()
            self._reduce(f"AddSub → MulDiv {op.value} AddSub")
            left  = node("BinaryOp", op=op.value, left=left, right=right)
        return left

    def _parse_muldiv(self) -> Dict[str, Any]:
        """MulDiv → Unary | Unary (* | / | %) MulDiv"""
        left = self._parse_unary()
        while self._peek().kind is TK.OP and self._peek().value in ("*", "/", "%"):
            op    = self._consume()
            right = self._parse_unary()
            self._reduce(f"MulDiv → Unary {op.value} MulDiv")
            left  = node("BinaryOp", op=op.value, left=left, right=right)
        return left

    def _parse_unary(self) -> Dict[str, Any]:
        """Unary → Primary | (! | - | ++ | --) Unary"""
        if self._peek().kind is TK.OP and self._peek().value in ("!", "-", "++", "--"):
            op      = self._consume()
            operand = self._parse_unary()
            self._reduce(f"Unary → {op.value} Unary")
            return node("UnaryOp", op=op.value, operand=operand)
        return self._parse_primary()

    def _parse_primary(self) -> Dict[str, Any]:
        """Primary → num | str | true | false | id (Expr*)? | ( Expr )"""
        t = self._peek()
        
        if t.kind is TK.NUMBER:
            self._consume()
            return node("Literal", kind="number", value=t.value)
        
        if t.kind is TK.STRING:
            self._consume()
            return node("Literal", kind="string", value=t.value)
        
        if t.kind is TK.CHAR_LIT:
            self._consume()
            return node("Literal", kind="char", value=t.value)
        
        if t.kind is TK.KEYWORD and t.value in ("true", "false"):
            self._consume()
            return node("Literal", kind="bool", value=t.value)
        
        if t.kind is TK.IDENT:
            name_tok = self._consume()
            name = name_tok.value if name_tok else "?"
            
            # Function call
            if self._match(TK.PUNCT, "("):
                self._consume(TK.PUNCT, "(")
                args: List[Dict] = []
                while not self._match(TK.PUNCT, ")") and not self._match(TK.EOF):
                    args.append(self._parse_expr())
                    if self._match(TK.PUNCT, ","):
                        self._consume(TK.PUNCT, ",")
                self._consume(TK.PUNCT, ")")
                self._reduce(f"Primary → id ( ArgList )")
                return node("FuncCall", name=name, args=args)
            
            # Post-increment / decrement
            if self._match(TK.OP, "++"):
                self._consume()
                return node("UnaryOp", op="++(post)", operand=node("Identifier", name=name))
            
            if self._match(TK.OP, "--"):
                self._consume()
                return node("UnaryOp", op="--(post)", operand=node("Identifier", name=name))
            
            return node("Identifier", name=name)
        
        # Parenthesized expression
        if self._match(TK.PUNCT, "("):
            self._consume(TK.PUNCT, "(")
            e = self._parse_expr()
            self._consume(TK.PUNCT, ")")
            return e
        
        # Error case
        self._error(f"Expected primary expression, got '{t.value}'", t)
        self._pos += 1
        return node("Error", value=t.value)


# ─── Convenience function ─────────────────────────────────────────────────────

def parse_tokens(tokens: List[Token], debug: bool = False) -> Dict[str, Any]:
    """Parse *tokens* and return ``{"ast": …, "steps": […], "errors": […]}``."""
    p   = Parser(tokens, debug=debug)
    ast = p.parse()
    return {"ast": ast, "steps": p.steps, "errors": p.errors}


# ─── CLI smoke-test ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    from lexer import Lexer

    src = """
#include <iostream>
using namespace std;

int add(int a, int b) {
    int result = a + b;
    return result;
}

int main() {
    int x = 5;
    int y = add(x, 3);
    cout << y;
    return 0;
}
"""
    tokens = Lexer().tokenize(src)
    result = parse_tokens(tokens, debug=False)
    print(json.dumps(result["ast"], indent=2))
    print(f"\n{len(result['steps'])} derivation steps, {len(result['errors'])} errors.")

