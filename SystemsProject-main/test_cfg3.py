import sys, time
sys.path.insert(0, '.')
from cfg import PRODUCTIONS, PROD_MAP, NT_SET, TERMINALS, compute_first_sets, LRItem

first_sets = compute_first_sets()

from cfg import LRParser

class DebugParser(LRParser):
    def __init__(self):
        self.first_sets = compute_first_sets()
        self.items_list = []
        self.action_table = {}
        self.goto_table = {}
        self._closure_cache = {}
        
        initial_prod_idx = self._get_prod_idx("Program'", 0)
        initial_item = LRItem(initial_prod_idx, 0, "$")
        initial_state = self._closure({initial_item})
        
        states = {}
        states[frozenset(initial_state)] = 0
        self.items_list = [initial_state]
        
        i = 0
        t0 = time.time()
        MAX_STATES = 50
        while i < len(self.items_list) and len(self.items_list) < MAX_STATES:
            state_items = self.items_list[i]
            symbols = set()
            for item in state_items:
                if not item.is_complete():
                    sym = item.next_symbol()
                    if sym and sym != "ε":
                        symbols.add(sym)
            
            print(f"State {i}: {len(state_items)} items, {len(symbols)} outgoing symbols, total states so far: {len(self.items_list)}")
            
            for symbol in symbols:
                t1 = time.time()
                goto_items = self._goto(state_items, symbol)
                t2 = time.time()
                if t2 - t1 > 0.5:
                    print(f"  SLOW goto({symbol}): {t2-t1:.2f}s -> {len(goto_items)} items")
                if not goto_items:
                    continue
                goto_key = frozenset(goto_items)
                if goto_key not in states:
                    state_num = len(self.items_list)
                    states[goto_key] = state_num
                    self.items_list.append(goto_items)
                target_state = states[goto_key]
                if symbol in TERMINALS and symbol != "ε":
                    self.action_table[(i, symbol)] = f"shift {target_state}"
                elif symbol in NT_SET:
                    self.goto_table[(i, symbol)] = target_state
            
            for item in state_items:
                if not item.is_complete():
                    continue
                nt, rhs = item.get_production()
                if nt == "Program'" and item.lookahead == "$":
                    self.action_table[(i, "$")] = "accept"
                else:
                    prod_num = item._get_prod_num()
                    rule_idx = item._get_rule_idx()
                    cumulative = sum(len(alts) for _, alts in PRODUCTIONS[:prod_num])
                    prod_id = cumulative + rule_idx
                    key = (i, item.lookahead)
                    existing = self.action_table.get(key)
                    if not existing or not existing.startswith("shift"):
                        self.action_table[key] = f"reduce {prod_id}"
            i += 1
        
        print(f"\nDone: {len(self.items_list)} states, {len(self.action_table)} actions, {len(self.goto_table)} gotos in {time.time()-t0:.2f}s")

p = DebugParser()
