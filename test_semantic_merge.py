import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from merge_agents import merge_ast_trees

def test_semantic_reference_renaming():
    print("--- Test: Semantic Reference Renaming ---")
    base_code = """
def calculate_price(item_count, price_per_item):
    total = item_count * price_per_item
    return total

def print_invoice():
    price = calculate_price(5, 100)
    print("Invoice:", price)
"""

    branch_a_code = """
def get_total_cost(item_count, price_per_item):
    total = item_count * price_per_item
    return total

def print_invoice():
    price = calculate_price(5, 100)
    print("Invoice:", price)
"""

    branch_b_code = """
def calculate_price(item_count, price_per_item):
    total = item_count * price_per_item
    tax = total * 0.18
    return total + tax

def print_invoice():
    price = calculate_price(5, 100)
    print("Invoice:", price)
"""

    result = merge_ast_trees(base_code, branch_a_code, branch_b_code)
    
    print("Success:", result["success"])
    print("Logs:")
    for log in result["logs"]:
        print(f"  - {log}")
    print("\nMerged Code:")
    print(result["merged_code"])
    print("----------------------------------------------------------\n")
    
    assert result["success"] is True
    assert "get_total_cost(5, 100)" in result["merged_code"]
    assert "calculate_price(5, 100)" not in result["merged_code"]
    print("Semantic reference renaming test passed!")

def test_semantic_ai_conflict_resolution_simulation():
    print("--- Test: Semantic AI Conflict Resolution (Simulation) ---")
    base_code = """
def calculate_discount(price):
    return price * 0.1
"""

    branch_a_code = """
def calculate_discount(price):
    return price * 0.15
"""

    branch_b_code = """
def calculate_discount(price):
    if price > 200:
        return price - 50
    return price
"""

    # Running with enable_semantic=True and no API key (should trigger simulated preset resolution)
    result = merge_ast_trees(base_code, branch_a_code, branch_b_code, enable_semantic=True)
    
    print("Success:", result["success"])
    print("Logs:")
    for log in result["logs"]:
        print(f"  - {log}")
    print("\nMerged Code:")
    print(result["merged_code"])
    print("----------------------------------------------------------\n")
    
    assert result["success"] is True
    assert "discounted = price * 0.15" in result["merged_code"]
    assert "return discounted - 50" in result["merged_code"]
    print("Semantic AI conflict resolution simulation test passed!")

if __name__ == "__main__":
    test_semantic_reference_renaming()
    test_semantic_ai_conflict_resolution_simulation()
