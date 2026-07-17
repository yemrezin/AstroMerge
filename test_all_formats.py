"""
Verification script for Full-Project Semantic Merge Engine.
Validates Python, JSON, SQL, and Düz Metin merge agents.
"""

import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from merge_agents import merge_ast_trees

def test_python_merge():
    print("--- Test: Python AST Smart Merge ---")
    base = "def calc(x): return x"
    a = "def get_value(x): return x"
    b = "def calc(x): return x + 10"
    res = merge_ast_trees(base, a, b, file_type="Python")
    print("Success:", res["success"])
    print("Code:\n", res["merged_code"])
    assert "get_value" in res["merged_code"]
    assert "x + 10" in res["merged_code"]
    print("Python test passed!\n")

def test_json_merge():
    print("--- Test: JSON Structural Merge ---")
    base = '{"settings": {"port": 8080}}'
    a = '{"settings": {"port": 9000}}'
    b = '{"settings": {"port": 8080, "debug": true}}'
    res = merge_ast_trees(base, a, b, file_type="JSON")
    print("Success:", res["success"])
    print("Code:\n", res["merged_code"])
    assert '"port": 9000' in res["merged_code"]
    assert '"debug": true' in res["merged_code"]
    print("JSON test passed!\n")

def test_sql_merge():
    print("--- Test: SQL Schema Merge ---")
    base = "CREATE TABLE users (id INT PRIMARY KEY, email VARCHAR(100));"
    a = "CREATE TABLE users (id INT PRIMARY KEY, email VARCHAR(100), age INT);"
    b = "CREATE TABLE users (id INT PRIMARY KEY, email VARCHAR(255) NOT NULL);"
    res = merge_ast_trees(base, a, b, file_type="SQL")
    print("Success:", res["success"])
    print("Code:\n", res["merged_code"])
    assert "age INT" in res["merged_code"]
    assert "email VARCHAR(255) NOT NULL" in res["merged_code"]
    print("SQL test passed!\n")

def test_text_merge():
    print("--- Test: Plain Text Fallback Merge ---")
    base = "LINE_1\nLINE_2\nLINE_3"
    a = "LINE_1\nLINE_2\nLINE_3\nLINE_A"
    b = "LINE_1\nLINE_B\nLINE_3"
    res = merge_ast_trees(base, a, b, file_type="Düz Metin")
    print("Success:", res["success"])
    print("Code:\n", res["merged_code"])
    assert "LINE_A" in res["merged_code"]
    assert "LINE_B" in res["merged_code"]
    print("Plain Text test passed!\n")

if __name__ == "__main__":
    test_python_merge()
    test_json_merge()
    test_sql_merge()
    test_text_merge()
    print("All file format merge tests completed successfully!")
