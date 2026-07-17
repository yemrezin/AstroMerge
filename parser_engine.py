"""
Parser Engine for Multi-Agent Git Conflict Resolver.
Supports parsing and reconstructing:
1. Python source code using Abstract Syntax Tree (AST).
2. JSON configuration files.
3. SQL database schemas (extracts CREATE TABLE definitions and tables constraints).
"""

import ast
import copy
import json
import re
from typing import Dict, Any, List, Tuple

# ==================== PYTHON PARSER & HELPER ====================

def parse_function(node: ast.FunctionDef | ast.AsyncFunctionDef) -> Dict[str, Any]:
    args = []
    if hasattr(node.args, "posonlyargs"):
        args.extend([a.arg for a in node.args.posonlyargs])
    args.extend([a.arg for a in node.args.args])
    if node.args.vararg:
        args.append(f"*{node.args.vararg.arg}")
    args.extend([a.arg for a in node.args.kwonlyargs])
    if node.args.kwarg:
        args.append(f"**{node.args.kwarg.arg}")
        
    try:
        body_code = ast.unparse(node.body)
    except Exception:
        body_code = "\n".join(ast.unparse(stmt) for stmt in node.body)
        
    return {
        "name": node.name,
        "args": args,
        "body": body_code.strip(),
        "node": node,
        "is_async": isinstance(node, ast.AsyncFunctionDef)
    }

def parse_class(node: ast.ClassDef) -> Dict[str, Any]:
    class_info = {
        "name": node.name,
        "bases": [ast.unparse(b) for b in node.bases],
        "methods": {},
        "class_vars": [],
        "node": node
    }
    for subnode in node.body:
        if isinstance(subnode, (ast.FunctionDef, ast.AsyncFunctionDef)):
            class_info["methods"][subnode.name] = parse_function(subnode)
        elif isinstance(subnode, (ast.Assign, ast.AnnAssign)):
            class_info["class_vars"].append(subnode)
    return class_info

def parse_code(code_str: str) -> Dict[str, Any]:
    try:
        tree = ast.parse(code_str)
    except SyntaxError as e:
        raise ValueError(f"Syntax error in Python code: {e}")
        
    result = {
        "imports": [],
        "globals": [],
        "functions": {},
        "classes": {}
    }
    
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            result["imports"].append(node)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            result["functions"][node.name] = parse_function(node)
        elif isinstance(node, ast.ClassDef):
            result["classes"][node.name] = parse_class(node)
        else:
            result["globals"].append(node)
    return result

def update_function_node(
    node: ast.FunctionDef | ast.AsyncFunctionDef, 
    new_name: str, 
    new_body_code: str, 
    new_args: List[str] = None
) -> ast.FunctionDef | ast.AsyncFunctionDef:
    new_node = copy.deepcopy(node)
    new_node.name = new_name
    
    try:
        if not new_body_code.strip():
            new_body_code = "pass"
        parsed_body = ast.parse(new_body_code)
        new_node.body = parsed_body.body
    except SyntaxError as e:
        raise ValueError(f"Syntax error while parsing new body for function '{new_name}': {e}")
        
    if new_args is not None:
        dummy_func = f"def dummy({', '.join(new_args)}): pass"
        try:
            dummy_ast = ast.parse(dummy_func)
            new_node.args = dummy_ast.body[0].args
        except SyntaxError as e:
            raise ValueError(f"Syntax error in function arguments {new_args}: {e}")
    return new_node

def reconstruct_code(parsed_ast: Dict[str, Any]) -> str:
    lines = []
    if parsed_ast["imports"]:
        for imp in parsed_ast["imports"]:
            lines.append(ast.unparse(imp))
        lines.append("")
        
    if parsed_ast["globals"]:
        for glob in parsed_ast["globals"]:
            lines.append(ast.unparse(glob))
        lines.append("")
        
    for func_info in parsed_ast["functions"].values():
        lines.append(ast.unparse(func_info["node"]))
        lines.append("")
        
    for class_info in parsed_ast["classes"].values():
        class_node = class_info["node"]
        new_body = []
        for item in class_node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if item.name in class_info["methods"]:
                    new_body.append(class_info["methods"][item.name]["node"])
            else:
                new_body.append(item)
                
        existing_method_names = {item.name for item in class_node.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))}
        for m_name, m_info in class_info["methods"].items():
            if m_name not in existing_method_names:
                new_body.append(m_info["node"])
                
        class_node.body = new_body
        lines.append(ast.unparse(class_node))
        lines.append("")
    return "\n".join(lines).strip()


# ==================== JSON PARSER & HELPER ====================

def parse_json(json_str: str) -> Dict[str, Any]:
    try:
        return json.loads(json_str)
    except json.JSONDecodeError as e:
        raise ValueError(f"Syntax error in JSON: {e}")

def reconstruct_json(data: Dict[str, Any]) -> str:
    return json.dumps(data, indent=4, ensure_ascii=False)


# ==================== SQL PARSER & HELPER ====================

def split_sql_fields(fields_str: str) -> List[str]:
    """
    Splits table fields by comma at parenthesis depth 0 to avoid splitting
    inside complex fields (e.g., VARCHAR(255) or DECIMAL(10, 2)).
    """
    fields = []
    current = []
    depth = 0
    for char in fields_str:
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        
        if char == "," and depth == 0:
            fields.append("".join(current).strip())
            current = []
        else:
            current.append(char)
    if current:
        last_field = "".join(current).strip()
        if last_field:
            fields.append(last_field)
    return [f for f in fields if f]

def parse_sql_schema(sql_str: str) -> Dict[str, Any]:
    """
    Parses a SQL schema file into table schemas and other SQL statements.
    """
    statements = []
    current = []
    in_string = False
    string_char = None
    
    # Tokenize statements by semicolon, respecting strings
    for char in sql_str:
        if char in ["'", '"'] and (not in_string or string_char == char):
            in_string = not in_string
            string_char = char if in_string else None
            
        if char == ";" and not in_string:
            statements.append("".join(current).strip())
            current = []
        else:
            current.append(char)
    if current:
        last_stmt = "".join(current).strip()
        if last_stmt:
            statements.append(last_stmt)
            
    result = {
        "tables": {},
        "others": []
    }
    
    for stmt in statements:
        if not stmt:
            continue
            
        # Parse CREATE TABLE
        match = re.match(r"^\s*CREATE\s+TABLE\s+(\w+)\s*\((.*)\)\s*$", stmt, re.IGNORECASE | re.DOTALL)
        if match:
            table_name = match.group(1)
            body = match.group(2)
            
            columns = {}
            constraints = []
            
            fields = split_sql_fields(body)
            for field in fields:
                field_strip = field.strip()
                field_lower = field_strip.lower()
                
                # Check for table-level constraint keywords
                is_constraint = False
                for keyword in ["primary key", "foreign key", "constraint", "unique", "check", "key"]:
                    if field_lower.startswith(keyword):
                        is_constraint = True
                        break
                        
                if is_constraint:
                    constraints.append(field_strip)
                else:
                    # Column declaration
                    parts = field_strip.split(None, 1)
                    if len(parts) == 2:
                        col_name, col_def = parts
                        columns[col_name.strip("`\"'")] = col_def
                    else:
                        columns[field_strip.strip("`\"'")] = ""
                        
            result["tables"][table_name] = {
                "columns": columns,
                "constraints": constraints,
                "raw_name": table_name
            }
        else:
            result["others"].append(stmt)
            
    return result

def reconstruct_sql(parsed_schema: Dict[str, Any]) -> str:
    """
    Reconstructs the SQL schema file back to code.
    """
    lines = []
    
    # 1. Reconstruct CREATE TABLE statements
    for table_info in parsed_schema["tables"].values():
        table_name = table_info["raw_name"]
        body_parts = []
        
        # Format columns
        for col_name, col_def in table_info["columns"].items():
            if col_def:
                body_parts.append(f"    {col_name} {col_def}")
            else:
                body_parts.append(f"    {col_name}")
                
        # Format table constraints
        for const in table_info["constraints"]:
            body_parts.append(f"    {const}")
            
        body_str = ",\n".join(body_parts)
        lines.append(f"CREATE TABLE {table_name} (\n{body_str}\n);")
        
    # 2. Append other statements (index creations, inserts, etc.)
    for stmt in parsed_schema["others"]:
        lines.append(f"{stmt};")
        
    return "\n\n".join(lines).strip()
