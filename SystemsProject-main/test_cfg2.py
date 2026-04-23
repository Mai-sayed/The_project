import sys, time
sys.path.insert(0, '.')
from cfg import PRODUCTIONS, PROD_MAP, NT_SET, compute_first_sets, LRItem

first_sets = compute_first_sets()
print("First sets computed OK")

# Test just the initial closure
from cfg import LRParser

class TimedParser(LRParser):
    def __init__(self):
        self.first_sets = compute_first_sets()
        self.items_list = []
        self.action_table = {}
        self.goto_table = {}
        self._closure_cache = {}
        
        # Just compute initial closure
        t0 = time.time()
        initial_prod_idx = self._get_prod_idx("Program'", 0)
        print(f"Initial prod idx: {initial_prod_idx}")
        initial_item = LRItem(initial_prod_idx, 0, "$")
        print(f"Initial item: {initial_item}")
        initial_state = self._closure({initial_item})
        t1 = time.time()
        print(f"Initial closure: {len(initial_state)} items in {t1-t0:.2f}s")
        for item in sorted(str(i) for i in initial_state):
            print(f"  {item}")

p = TimedParser()
