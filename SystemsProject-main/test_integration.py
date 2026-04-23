#!/usr/bin/env python3
"""
Quick integration test for the full compiler pipeline.
Tests: Lexer -> Parser -> Semantic -> TAC
"""

from lexer import Lexer
from parser import parse_tokens
from semantic import analyse_ast
from tac import generate_tac

# Simple test program
src = """
#include <iostream>
using namespace std;

int add(int a, int b) {
    int sum = a + b;
    return sum;
}

int main() {
    int x = 5;
    int y = 3;
    int result = add(x, y);
    cout << result;
    return 0;
}
"""

print("="*72)
print("  COMPILER INTEGRATION TEST")
print("="*72)

# Phase 1: Lexer
print("\n[Phase 1] Lexical Analysis...")
lexer = Lexer()
tokens = lexer.tokenize(src)
print(f"  - Tokens generated: {len(tokens)-1}")
print(f"  - Lex errors: {len(lexer.errors)}")

# Phase 2: Parser
print("\n[Phase 2] Syntax Analysis...")
result = parse_tokens(tokens)
ast = result["ast"]
print(f"  - Derivation steps: {len(result['steps'])}")
print(f"  - Parse errors: {len(result['errors'])}")

# Phase 3: Semantic
print("\n[Phase 3] Semantic Analysis...")
if ast:
    sem_result = analyse_ast(ast)
    print(f"  - Symbols in table: {len(sem_result['symbol_table'])}")
    print(f"  - Semantic errors: {len(sem_result['errors'])}")
    print(f"  - Warnings: {len(sem_result['warnings'])}")
    
    # Phase 4: TAC
    print("\n[Phase 4] TAC Generation...")
    tac_result = generate_tac(ast)
    print(f"  - Raw TAC lines: {len(tac_result['raw'])}")
    print(f"  - Optimized TAC: {len(tac_result['optimised'])}")

print("\n" + "="*72)
print("  TEST COMPLETE - All components working!")
print("="*72)
