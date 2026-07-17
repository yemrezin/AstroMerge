"""
Test suite to verify AST parsing and conflict resolution.
"""

from parser_engine import parse_code, reconstruct_code
from merge_agents import merge_ast_trees

def test_smart_merge_rename_and_modify():
    print("--- Test: Smart Merge (Rename in A + Modification in B) ---")
    
    base_code = """
def calculate_price(item_count, price_per_item):
    total = item_count * price_per_item
    return total
"""

    branch_a_code = """
def get_total_cost(item_count, price_per_item):
    total = item_count * price_per_item
    return total
"""

    branch_b_code = """
def calculate_price(item_count, price_per_item):
    total = item_count * price_per_item
    tax = total * 0.18
    return total + tax
"""

    result = merge_ast_trees(base_code, branch_a_code, branch_b_code)
    
    print("Success status:", result["success"])
    print("Conflicts:", result["conflicts"])
    print("Logs:")
    for log in result["logs"]:
        print(f"  - {log}")
    print("\nMerged Code:")
    print(result["merged_code"])
    print("----------------------------------------------------------\n")
    
    # Assertions
    assert result["success"] is True
    assert "get_total_cost" in result["merged_code"]
    assert "calculate_price" not in result["merged_code"]
    assert "tax = total * 0.18" in result["merged_code"]
    print("Test passed successfully!")

def test_class_method_merge():
    print("--- Test: Class Method Merge ---")
    base_code = """
class Calculator:
    def add(self, a, b):
        return a + b
        
    def subtract(self, a, b):
        return a - b
"""

    branch_a_code = """
class Calculator:
    def sum_values(self, a, b):
        return a + b
        
    def subtract(self, a, b):
        return a - b
"""

    branch_b_code = """
class Calculator:
    def add(self, a, b):
        print("Adding values")
        return a + b
        
    def subtract(self, a, b):
        return a - b
"""

    result = merge_ast_trees(base_code, branch_a_code, branch_b_code)
    print("Success status:", result["success"])
    print("Logs:")
    for log in result["logs"]:
        print(f"  - {log}")
    print("\nMerged Code:")
    print(result["merged_code"])
    print("----------------------------------------------------------\n")
    
    assert result["success"] is True
    assert "sum_values" in result["merged_code"]
    assert "Adding values" in result["merged_code"]
    print("Class method merge test passed!")

if __name__ == "__main__":
    test_smart_merge_rename_and_modify()
    test_class_method_merge()
