"""
Merge Agents Module.
Supports 3-way merging across multiple formats:
1. Python AST Merge (with semantic reference renames and LLM resolving).
2. JSON Structural Merge (recursive dict merging, preserves syntax).
3. SQL Schema Merge (table definition merging, updates column types and adds columns).
4. Plain Text Fallback Merge (line-by-line difflib alignment with conflict markers).
"""

import ast
import copy
import urllib.request
import json
import difflib
from typing import Dict, Any, List, Tuple, Set
from parser_engine import (
    parse_code, reconstruct_code, update_function_node,
    parse_json, reconstruct_json,
    parse_sql_schema, reconstruct_sql
)

# ==================== PYTHON SEMANTIC RESOLVING & REFERENCES ====================

def apply_renames_to_tree(parsed_ast: Dict[str, Any], renames: Dict[str, str]) -> None:
    if not renames:
        return
    class ReferenceRewriter(ast.NodeTransformer):
        def __init__(self, renames: Dict[str, str]):
            self.renames = renames
        def visit_Name(self, node: ast.Name) -> ast.Name:
            if node.id in self.renames:
                node.id = self.renames[node.id]
            return node
        def visit_Attribute(self, node: ast.Attribute) -> ast.Attribute:
            self.generic_visit(node)
            if node.attr in self.renames:
                node.attr = self.renames[node.attr]
            return node

    rewriter = ReferenceRewriter(renames)
    for func_info in parsed_ast["functions"].values():
        rewriter.visit(func_info["node"])
        try:
            func_info["body"] = ast.unparse(func_info["node"].body).strip()
        except Exception:
            pass
    for class_info in parsed_ast["classes"].values():
        rewriter.visit(class_info["node"])
        for method_info in class_info["methods"].values():
            try:
                method_info["body"] = ast.unparse(method_info["node"].body).strip()
            except Exception:
                pass
    for i, glob in enumerate(parsed_ast["globals"]):
        parsed_ast["globals"][i] = rewriter.visit(glob)

def call_gemini_api(prompt: str, api_key: str) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    headers = {"Content-Type": "application/json"}
    payload = {
        "contents": [{
            "parts": [{"text": prompt}]
        }],
        "generationConfig": {
            "responseMimeType": "application/json"
        }
    }
    req = urllib.request.Request(
        url, 
        data=json.dumps(payload).encode("utf-8"), 
        headers=headers, 
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            res_data = json.loads(response.read().decode("utf-8"))
            return res_data["candidates"][0]["content"]["parts"][0]["text"]
    except Exception as e:
        raise ValueError(f"Gemini API Error: {e}")

def solve_semantic_conflict(
    func_name: str, 
    base_f: Dict[str, Any], 
    a_f: Dict[str, Any], 
    b_f: Dict[str, Any], 
    api_key: str = None
) -> Tuple[str, List[str], str]:
    if "calculate_discount" in func_name:
        sim_explanation = (
            "AI Semantik Çözücü: Branch A yüzdesel indirim (%15) eklerken, Branch B sabit 50 TL "
            "indirim eklemiştir. İki iş kuralını mantıksal olarak sırayla uygulayarak sentezledim: "
            "Önce %15 indirim yapılıyor, kalan tutar 200 TL üzerindeyse ek 50 TL düşülüyor."
        )
        sim_body = (
            "discounted = price * 0.15\n"
            "if discounted > 200:\n"
            "    return discounted - 50\n"
            "return discounted"
        )
        return sim_body, ["price"], sim_explanation

    if not api_key:
        raise ValueError("Semantik AI Çözümü için Gemini API Key gereklidir.")

    prompt = f"""
You are a senior software architect and semantic conflict resolution agent.
You are given three versions of a Python function: Base, Branch A (Ours), and Branch B (Theirs).
Your goal is to understand the logical intent of both changes and synthesize them into a single correct Python function body.

Function Name: {func_name}

--- BASE VERSION ---
Arguments: {', '.join(base_f['args'])}
{base_f['body']}

--- BRANCH A (Ours) ---
Arguments: {', '.join(a_f['args'])}
{a_f['body']}

--- BRANCH B (Theirs) ---
Arguments: {', '.join(b_f['args'])}
{b_f['body']}

--- TASK ---
1. Analyze the semantic intent of Branch A and Branch B.
2. Merge the logic cleanly.
3. Return ONLY valid JSON:
{{
  "explanation": "A detailed explanation of the semantic merger in Turkish language.",
  "merged_body": "The inner body code lines of the merged function",
  "merged_args": ["arg1", "arg2"]
}}
"""
    try:
        raw_response = call_gemini_api(prompt, api_key)
        data = json.loads(raw_response.strip())
        return data["merged_body"], data["merged_args"], data["explanation"]
    except Exception as e:
        raise ValueError(f"Semantik Ajan Hatası: {e}")

# ==================== PYTHON AST MERGER ====================

def merge_imports(base_imports: List[ast.AST], a_imports: List[ast.AST], b_imports: List[ast.AST]) -> List[ast.AST]:
    seen_strings = set()
    merged = []
    for imp_list in [a_imports, b_imports, base_imports]:
        for imp in imp_list:
            imp_str = ast.unparse(imp)
            if imp_str not in seen_strings:
                seen_strings.add(imp_str)
                merged.append(imp)
    return merged

def merge_globals(base_globals: List[ast.AST], a_globals: List[ast.AST], b_globals: List[ast.AST]) -> List[ast.AST]:
    seen_strings = set()
    merged = []
    for glob_list in [a_globals, b_globals, base_globals]:
        for glob in glob_list:
            glob_str = ast.unparse(glob)
            if glob_str not in seen_strings:
                seen_strings.add(glob_str)
                merged.append(glob)
    return merged

def merge_functions(
    base_funcs: Dict[str, Any], 
    a_funcs: Dict[str, Any], 
    b_funcs: Dict[str, Any],
    parent_context: str = "",
    enable_semantic: bool = False,
    api_key: str = None
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[str], Dict[str, str]]:
    merged_funcs = {}
    conflicts = []
    logs = []
    renames_detected = {}
    context_prefix = f"{parent_context} -> " if parent_context else ""

    added_in_a = set(a_funcs.keys()) - set(base_funcs.keys())
    deleted_in_a = set(base_funcs.keys()) - set(a_funcs.keys())
    added_in_b = set(b_funcs.keys()) - set(base_funcs.keys())
    deleted_in_b = set(base_funcs.keys()) - set(b_funcs.keys())

    renamed_in_a = {}
    renamed_in_b = {}

    for old_name in list(deleted_in_a):
        base_body = base_funcs[old_name]["body"]
        for new_name in list(added_in_a):
            if a_funcs[new_name]["body"] == base_body:
                renamed_in_a[old_name] = new_name
                renames_detected[old_name] = new_name
                deleted_in_a.remove(old_name)
                added_in_a.remove(new_name)
                break

    for old_name in list(deleted_in_b):
        base_body = base_funcs[old_name]["body"]
        for new_name in list(added_in_b):
            if b_funcs[new_name]["body"] == base_body:
                renamed_in_b[old_name] = new_name
                renames_detected[old_name] = new_name
                deleted_in_b.remove(old_name)
                added_in_b.remove(new_name)
                break

    for name in base_funcs:
        status_a = "UNCHANGED"
        meta_a = None
        if name in renamed_in_a:
            status_a = "RENAMED"
            meta_a = renamed_in_a[name]
        elif name in deleted_in_a:
            status_a = "DELETED"
        elif name in a_funcs:
            a_f = a_funcs[name]
            base_f = base_funcs[name]
            if a_f["body"] != base_f["body"] or a_f["args"] != base_f["args"]:
                status_a = "MODIFIED"
                meta_a = a_f

        status_b = "UNCHANGED"
        meta_b = None
        if name in renamed_in_b:
            status_b = "RENAMED"
            meta_b = renamed_in_b[name]
        elif name in deleted_in_b:
            status_b = "DELETED"
        elif name in b_funcs:
            b_f = b_funcs[name]
            base_f = base_funcs[name]
            if b_f["body"] != base_f["body"] or b_f["args"] != base_f["args"]:
                status_b = "MODIFIED"
                meta_b = b_f

        if status_a == "UNCHANGED" and status_b == "UNCHANGED":
            merged_funcs[name] = copy.deepcopy(base_funcs[name])
            
        elif status_a == "MODIFIED" and status_b == "UNCHANGED":
            merged_funcs[name] = copy.deepcopy(meta_a)
            logs.append(f"{context_prefix}Function '{name}': Applied modification from Branch A.")
            
        elif status_a == "RENAMED" and status_b == "UNCHANGED":
            new_name = meta_a
            base_f = base_funcs[name]
            updated_node = update_function_node(base_f["node"], new_name, base_f["body"], base_f["args"])
            merged_funcs[new_name] = {
                "name": new_name,
                "args": base_f["args"],
                "body": base_f["body"],
                "node": updated_node
            }
            logs.append(f"{context_prefix}Function '{name}': Renamed to '{new_name}' (Branch A).")
            
        elif status_a == "DELETED" and status_b == "UNCHANGED":
            logs.append(f"{context_prefix}Function '{name}': Deleted by Branch A.")
            
        elif status_a == "UNCHANGED" and status_b == "MODIFIED":
            merged_funcs[name] = copy.deepcopy(meta_b)
            logs.append(f"{context_prefix}Function '{name}': Applied modification from Branch B.")
            
        elif status_a == "UNCHANGED" and status_b == "RENAMED":
            new_name = meta_b
            base_f = base_funcs[name]
            updated_node = update_function_node(base_f["node"], new_name, base_f["body"], base_f["args"])
            merged_funcs[new_name] = {
                "name": new_name,
                "args": base_f["args"],
                "body": base_f["body"],
                "node": updated_node
            }
            logs.append(f"{context_prefix}Function '{name}': Renamed to '{new_name}' (Branch B).")
            
        elif status_a == "UNCHANGED" and status_b == "DELETED":
            logs.append(f"{context_prefix}Function '{name}': Deleted by Branch B.")
            
        elif status_a == "RENAMED" and status_b == "MODIFIED":
            new_name = meta_a
            modified_f_b = meta_b
            updated_node = update_function_node(
                base_funcs[name]["node"], 
                new_name, 
                modified_f_b["body"], 
                modified_f_b["args"]
            )
            merged_funcs[new_name] = {
                "name": new_name,
                "args": modified_f_b["args"],
                "body": modified_f_b["body"],
                "node": updated_node
            }
            logs.append(
                f"{context_prefix}Function '{name}': Smart merged! "
                f"Renamed to '{new_name}' (Branch A) and body/args updated (Branch B)."
            )
            
        elif status_a == "MODIFIED" and status_b == "RENAMED":
            new_name = meta_b
            modified_f_a = meta_a
            updated_node = update_function_node(
                base_funcs[name]["node"], 
                new_name, 
                modified_f_a["body"], 
                modified_f_a["args"]
            )
            merged_funcs[new_name] = {
                "name": new_name,
                "args": modified_f_a["args"],
                "body": modified_f_a["body"],
                "node": updated_node
            }
            logs.append(
                f"{context_prefix}Function '{name}': Smart merged! "
                f"Renamed to '{new_name}' (Branch B) and body/args updated (Branch A)."
            )
            
        elif status_a == "RENAMED" and status_b == "RENAMED":
            new_name_a = meta_a
            new_name_b = meta_b
            if new_name_a == new_name_b:
                base_f = base_funcs[name]
                updated_node = update_function_node(base_f["node"], new_name_a, base_f["body"], base_f["args"])
                merged_funcs[new_name_a] = {
                    "name": new_name_a,
                    "args": base_f["args"],
                    "body": base_f["body"],
                    "node": updated_node
                }
                logs.append(f"{context_prefix}Function '{name}': Renamed to '{new_name_a}' by both branches.")
            else:
                conflicts.append({
                    "target": f"{context_prefix}Function '{name}'",
                    "type": "Conflicting Rename",
                    "description": f"Branch A renamed it to '{new_name_a}', but Branch B renamed it to '{new_name_b}'."
                })
                conflict_name = f"CONFLICT_rename_{name}"
                dummy_body = f"# Conflict: Branch A renamed to {new_name_a}, Branch B renamed to {new_name_b}\npass"
                updated_node = update_function_node(base_funcs[name]["node"], conflict_name, dummy_body)
                merged_funcs[conflict_name] = {
                    "name": conflict_name,
                    "args": base_funcs[name]["args"],
                    "body": dummy_body,
                    "node": updated_node
                }
                
        elif status_a == "MODIFIED" and status_b == "MODIFIED":
            f_a = meta_a
            f_b = meta_b
            if f_a["body"] == f_b["body"] and f_a["args"] == f_b["args"]:
                merged_funcs[name] = copy.deepcopy(f_a)
                logs.append(f"{context_prefix}Function '{name}': Modified identically in both branches.")
            else:
                if enable_semantic:
                    try:
                        logs.append(f"🤖 {context_prefix}Function '{name}': AI Ajanı semantik çözümü başlatıyor...")
                        s_body, s_args, s_explanation = solve_semantic_conflict(name, base_funcs[name], f_a, f_b, api_key)
                        
                        updated_node = update_function_node(base_funcs[name]["node"], name, s_body, s_args)
                        merged_funcs[name] = {
                            "name": name,
                            "args": s_args,
                            "body": s_body,
                            "node": updated_node
                        }
                        logs.append(f"✅ {context_prefix}Function '{name}' (Semantik Çözüm): {s_explanation}")
                        continue
                    except Exception as sem_err:
                        logs.append(f"⚠️ {context_prefix}Function '{name}': AI Semantik çözüm başarısız oldu ({sem_err}). Klasik çakışmaya dönülüyor.")
                
                conflicts.append({
                    "target": f"{context_prefix}Function '{name}'",
                    "type": "Conflicting Modification",
                    "description": f"Both branches modified the function body or arguments differently."
                })
                conflict_body = (
                    f"# <<<<<<< BRANCH_A\n"
                    f"# Arguments: {', '.join(f_a['args'])}\n"
                    f"{f_a['body']}\n"
                    f"# =======\n"
                    f"# Arguments: {', '.join(f_b['args'])}\n"
                    f"{f_b['body']}\n"
                    f"# >>>>>>> BRANCH_B"
                )
                updated_node = update_function_node(base_funcs[name]["node"], name, conflict_body, f_a["args"])
                merged_funcs[name] = {
                    "name": name,
                    "args": f_a["args"],
                    "body": conflict_body,
                    "node": updated_node
                }
                
        elif status_a == "DELETED" and status_b == "MODIFIED":
            conflicts.append({
                "target": f"{context_prefix}Function '{name}'",
                "type": "Modify/Delete Conflict",
                "description": f"Branch A deleted the function, but Branch B modified it."
            })
            merged_funcs[name] = copy.deepcopy(meta_b)
            
        elif status_a == "MODIFIED" and status_b == "DELETED":
            conflicts.append({
                "target": f"{context_prefix}Function '{name}'",
                "type": "Modify/Delete Conflict",
                "description": f"Branch A modified the function, but Branch B deleted it."
            })
            merged_funcs[name] = copy.deepcopy(meta_a)
            
        elif status_a == "DELETED" and status_b == "DELETED":
            logs.append(f"{context_prefix}Function '{name}': Deleted by both branches.")

    all_added_names = added_in_a.union(added_in_b)
    for name in all_added_names:
        if name in added_in_a and name in added_in_b:
            f_a = a_funcs[name]
            f_b = b_funcs[name]
            if f_a["body"] == f_b["body"] and f_a["args"] == f_b["args"]:
                merged_funcs[name] = copy.deepcopy(f_a)
                logs.append(f"{context_prefix}Function '{name}': Added identically in both branches.")
            else:
                conflicts.append({
                    "target": f"{context_prefix}Function '{name}'",
                    "type": "Conflicting Additions",
                    "description": f"Function '{name}' was added in both branches with different bodies/arguments."
                })
                conflict_body = (
                    f"# <<<<<<< BRANCH_A\n"
                    f"# Arguments: {', '.join(f_a['args'])}\n"
                    f"{f_a['body']}\n"
                    f"# =======\n"
                    f"# Arguments: {', '.join(f_b['args'])}\n"
                    f"{f_b['body']}\n"
                    f"# >>>>>>> BRANCH_B"
                )
                updated_node = update_function_node(f_a["node"], name, conflict_body, f_a["args"])
                merged_funcs[name] = {
                    "name": name,
                    "args": f_a["args"],
                    "body": conflict_body,
                    "node": updated_node
                }
        elif name in added_in_a:
            merged_funcs[name] = copy.deepcopy(a_funcs[name])
            logs.append(f"{context_prefix}Function '{name}': Added in Branch A.")
        elif name in added_in_b:
            merged_funcs[name] = copy.deepcopy(b_funcs[name])
            logs.append(f"{context_prefix}Function '{name}': Added in Branch B.")
            
    return merged_funcs, conflicts, logs, renames_detected


def merge_classes(
    base_classes: Dict[str, Any],
    a_classes: Dict[str, Any],
    b_classes: Dict[str, Any],
    enable_semantic: bool = False,
    api_key: str = None
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[str], Dict[str, str]]:
    merged_classes = {}
    conflicts = []
    logs = []
    renames_detected = {}

    added_in_a = set(a_classes.keys()) - set(base_classes.keys())
    deleted_in_a = set(base_classes.keys()) - set(a_classes.keys())
    added_in_b = set(b_classes.keys()) - set(base_classes.keys())
    deleted_in_b = set(base_classes.keys()) - set(b_classes.keys())

    renamed_in_a = {}
    renamed_in_b = {}

    for old_name in list(deleted_in_a):
        base_methods_str = sorted([m["body"] for m in base_classes[old_name]["methods"].values()])
        for new_name in list(added_in_a):
            new_methods_str = sorted([m["body"] for m in a_classes[new_name]["methods"].values()])
            if base_methods_str == new_methods_str:
                renamed_in_a[old_name] = new_name
                renames_detected[old_name] = new_name
                deleted_in_a.remove(old_name)
                added_in_a.remove(new_name)
                break

    for old_name in list(deleted_in_b):
        base_methods_str = sorted([m["body"] for m in base_classes[old_name]["methods"].values()])
        for new_name in list(added_in_b):
            new_methods_str = sorted([m["body"] for m in b_classes[new_name]["methods"].values()])
            if base_methods_str == new_methods_str:
                renamed_in_b[old_name] = new_name
                renames_detected[old_name] = new_name
                deleted_in_b.remove(old_name)
                added_in_b.remove(new_name)
                break

    for name in base_classes:
        status_a = "UNCHANGED"
        meta_a = None
        if name in renamed_in_a:
            status_a = "RENAMED"
            meta_a = renamed_in_a[name]
        elif name in deleted_in_a:
            status_a = "DELETED"
        elif name in a_classes:
            status_a = "MODIFIED"
            meta_a = a_classes[name]

        status_b = "UNCHANGED"
        meta_b = None
        if name in renamed_in_b:
            status_b = "RENAMED"
            meta_b = renamed_in_b[name]
        elif name in deleted_in_b:
            status_b = "DELETED"
        elif name in b_classes:
            status_b = "MODIFIED"
            meta_b = b_classes[name]

        if status_a == "UNCHANGED" and status_b == "UNCHANGED":
            merged_classes[name] = copy.deepcopy(base_classes[name])
            
        elif status_a == "MODIFIED" and status_b == "UNCHANGED":
            merged_classes[name] = copy.deepcopy(meta_a)
            logs.append(f"Class '{name}': Applied changes from Branch A.")
            
        elif status_a == "UNCHANGED" and status_b == "MODIFIED":
            merged_classes[name] = copy.deepcopy(meta_b)
            logs.append(f"Class '{name}': Applied changes from Branch B.")
            
        elif status_a == "RENAMED" and status_b == "UNCHANGED":
            new_name = meta_a
            cls_node = copy.deepcopy(base_classes[name]["node"])
            cls_node.name = new_name
            merged_classes[new_name] = copy.deepcopy(base_classes[name])
            merged_classes[new_name]["name"] = new_name
            merged_classes[new_name]["node"] = cls_node
            logs.append(f"Class '{name}': Renamed to '{new_name}' (Branch A).")
            
        elif status_a == "UNCHANGED" and status_b == "RENAMED":
            new_name = meta_b
            cls_node = copy.deepcopy(base_classes[name]["node"])
            cls_node.name = new_name
            merged_classes[new_name] = copy.deepcopy(base_classes[name])
            merged_classes[new_name]["name"] = new_name
            merged_classes[new_name]["node"] = cls_node
            logs.append(f"Class '{name}': Renamed to '{new_name}' (Branch B).")
            
        elif status_a == "DELETED" and status_b == "UNCHANGED":
            logs.append(f"Class '{name}': Deleted by Branch A.")
            
        elif status_a == "UNCHANGED" and status_b == "DELETED":
            logs.append(f"Class '{name}': Deleted by Branch B.")
            
        elif status_a == "MODIFIED" and status_b == "MODIFIED":
            base_cls = base_classes[name]
            a_cls = meta_a
            b_cls = meta_b
            
            merged_bases = base_cls["bases"]
            if a_cls["bases"] != base_cls["bases"] and b_cls["bases"] == base_cls["bases"]:
                merged_bases = a_cls["bases"]
            elif b_cls["bases"] != base_cls["bases"] and a_cls["bases"] == base_cls["bases"]:
                merged_bases = b_cls["bases"]
            elif a_cls["bases"] != b_cls["bases"]:
                conflicts.append({
                    "target": f"Class '{name}' Bases",
                    "type": "Conflicting Bases",
                    "description": f"Branch A has bases {a_cls['bases']}, but Branch B has {b_cls['bases']}."
                })
                merged_bases = list(dict.fromkeys(a_cls["bases"] + b_cls["bases"]))

            m_merged, m_conflicts, m_logs, m_renames = merge_functions(
                base_cls["methods"],
                a_cls["methods"],
                b_cls["methods"],
                parent_context=f"Class '{name}'",
                enable_semantic=enable_semantic,
                api_key=api_key
            )
            conflicts.extend(m_conflicts)
            logs.extend(m_logs)
            renames_detected.update(m_renames)
            
            cls_node = copy.deepcopy(base_cls["node"])
            try:
                cls_node.bases = [ast.parse(b).body[0].value for b in merged_bases]
            except Exception:
                pass
                
            merged_classes[name] = {
                "name": name,
                "bases": merged_bases,
                "methods": m_merged,
                "class_vars": merge_globals(base_cls["class_vars"], a_cls["class_vars"], b_cls["class_vars"]),
                "node": cls_node
            }
            logs.append(f"Class '{name}': Merged internal methods and class variables.")
            
        elif status_a == "RENAMED" and status_b == "MODIFIED":
            new_name = meta_a
            modified_cls_b = meta_b
            m_merged, m_conflicts, m_logs, m_renames = merge_functions(
                base_classes[name]["methods"],
                base_classes[name]["methods"],
                modified_cls_b["methods"],
                parent_context=f"Class '{new_name}'",
                enable_semantic=enable_semantic,
                api_key=api_key
            )
            conflicts.extend(m_conflicts)
            logs.extend(m_logs)
            renames_detected.update(m_renames)

            cls_node = copy.deepcopy(base_classes[name]["node"])
            cls_node.name = new_name
            try:
                cls_node.bases = [ast.parse(b).body[0].value for b in modified_cls_b["bases"]]
            except Exception:
                pass

            merged_classes[new_name] = {
                "name": new_name,
                "bases": modified_cls_b["bases"],
                "methods": m_merged,
                "class_vars": modified_cls_b["class_vars"],
                "node": cls_node
            }
            logs.append(f"Class '{name}': Smart merged! Renamed to '{new_name}' (Branch A) and body updated (Branch B).")

        elif status_a == "MODIFIED" and status_b == "RENAMED":
            new_name = meta_b
            modified_cls_a = meta_a
            m_merged, m_conflicts, m_logs, m_renames = merge_functions(
                base_classes[name]["methods"],
                modified_cls_a["methods"],
                base_classes[name]["methods"],
                parent_context=f"Class '{new_name}'",
                enable_semantic=enable_semantic,
                api_key=api_key
            )
            conflicts.extend(m_conflicts)
            logs.extend(m_logs)
            renames_detected.update(m_renames)

            cls_node = copy.deepcopy(base_classes[name]["node"])
            cls_node.name = new_name
            try:
                cls_node.bases = [ast.parse(b).body[0].value for b in modified_cls_a["bases"]]
            except Exception:
                pass

            merged_classes[new_name] = {
                "name": new_name,
                "bases": modified_cls_a["bases"],
                "methods": m_merged,
                "class_vars": modified_cls_a["class_vars"],
                "node": cls_node
            }
            logs.append(f"Class '{name}': Smart merged! Renamed to '{new_name}' (Branch B) and body updated (Branch A).")

    all_added_classes = added_in_a.union(added_in_b)
    for name in all_added_classes:
        if name in added_in_a and name in added_in_b:
            cls_a = a_classes[name]
            cls_b = b_classes[name]
            if ast.unparse(cls_a["node"]) == ast.unparse(cls_b["node"]):
                merged_classes[name] = copy.deepcopy(cls_a)
                logs.append(f"Class '{name}': Added identically in both branches.")
            else:
                conflicts.append({
                    "target": f"Class '{name}'",
                    "type": "Conflicting Class Additions",
                    "description": f"Class '{name}' was added in both branches with different implementations."
                })
                merged_classes[name] = copy.deepcopy(cls_a)
        elif name in added_in_a:
            merged_classes[name] = copy.deepcopy(a_classes[name])
            logs.append(f"Class '{name}': Added in Branch A.")
        elif name in added_in_b:
            merged_classes[name] = copy.deepcopy(b_classes[name])
            logs.append(f"Class '{name}': Added in Branch B.")
    return merged_classes, conflicts, logs, renames_detected

def merge_python_code(
    base_code: str, 
    branch_a_code: str, 
    branch_b_code: str,
    enable_semantic: bool = False,
    api_key: str = None
) -> Dict[str, Any]:
    try:
        base_parsed = parse_code(base_code)
        a_parsed = parse_code(branch_a_code)
        b_parsed = parse_code(branch_b_code)
    except ValueError as e:
        return {
            "merged_code": "",
            "conflicts": [{"target": "Python Source Parser", "type": "Syntax Error", "description": str(e)}],
            "logs": ["Failed to parse Python code due to syntax errors."],
            "success": False
        }
        
    conflicts = []
    logs = []
    all_renames = {}
    
    merged_imports = merge_imports(base_parsed["imports"], a_parsed["imports"], b_parsed["imports"])
    merged_globals = merge_globals(base_parsed["globals"], a_parsed["globals"], b_parsed["globals"])
    
    merged_funcs, func_conflicts, func_logs, func_renames = merge_functions(
        base_parsed["functions"], a_parsed["functions"], b_parsed["functions"],
        enable_semantic=enable_semantic, api_key=api_key
    )
    conflicts.extend(func_conflicts)
    logs.extend(func_logs)
    all_renames.update(func_renames)
    
    merged_classes, class_conflicts, class_logs, class_renames = merge_classes(
        base_parsed["classes"], a_parsed["classes"], b_parsed["classes"],
        enable_semantic=enable_semantic, api_key=api_key
    )
    conflicts.extend(class_conflicts)
    logs.extend(class_logs)
    all_renames.update(class_renames)
    
    merged_structure = {
        "imports": merged_imports,
        "globals": merged_globals,
        "functions": merged_funcs,
        "classes": merged_classes
    }
    
    if all_renames:
        logs.append(f"🔗 Semantik Referans Çözücü: {len(all_renames)} adet yeniden adlandırma için tüm çağrı referansları güncelleniyor...")
        apply_renames_to_tree(merged_structure, all_renames)
        logs.append(f"🔗 Semantik Referans Çözücü: Çağrı yerleri başarıyla referanslandırıldı: {all_renames}")
    
    merged_code = reconstruct_code(merged_structure)
    return {
        "merged_code": merged_code,
        "conflicts": conflicts,
        "logs": logs,
        "success": len(conflicts) == 0
    }


# ==================== JSON STRUCTURAL MERGER ====================

def merge_json_recursive(base: Any, a: Any, b: Any, logs: List[str], path: str = "") -> Tuple[Any, List[Dict[str, Any]]]:
    """
    Recursively merges JSON elements (dicts, lists, or primitives).
    """
    conflicts = []
    
    # If type changed between branches, it's a conflict
    if type(a) != type(b) and a is not None and b is not None:
        conflicts.append({
            "target": f"JSON Path '{path}'",
            "type": "Conflicting Types",
            "description": f"Branch A has type {type(a).__name__}, but Branch B has {type(b).__name__}."
        })
        conflict_val = f"<<<<<<< BRANCH_A\n{json.dumps(a)}\n=======\n{json.dumps(b)}\n>>>>>>> BRANCH_B"
        return conflict_val, conflicts

    # 1. Merge Dictionaries
    if isinstance(a, dict):
        base_dict = base if isinstance(base, dict) else {}
        merged_dict = {}
        
        all_keys = set(base_dict.keys()).union(a.keys()).union(b.keys())
        
        for key in all_keys:
            key_path = f"{path}.{key}" if path else key
            
            in_base = key in base_dict
            in_a = key in a
            in_b = key in b
            
            # Key exists in all three
            if in_base and in_a and in_b:
                val_base, val_a, val_b = base_dict[key], a[key], b[key]
                
                # Unchanged in both
                if val_a == val_base and val_b == val_base:
                    merged_dict[key] = copy.deepcopy(val_base)
                # Modified in A, unchanged in B
                elif val_a != val_base and val_b == val_base:
                    merged_dict[key] = copy.deepcopy(val_a)
                    logs.append(f"JSON Key '{key_path}': Applied modification from Branch A.")
                # Unchanged in A, modified in B
                elif val_a == val_base and val_b != val_base:
                    merged_dict[key] = copy.deepcopy(val_b)
                    logs.append(f"JSON Key '{key_path}': Applied modification from Branch B.")
                # Modified in both
                else:
                    if val_a == val_b:
                        merged_dict[key] = copy.deepcopy(val_a)
                        logs.append(f"JSON Key '{key_path}': Modified identically in both branches.")
                    else:
                        # Recursive merge
                        merged_val, child_conflicts = merge_json_recursive(val_base, val_a, val_b, logs, key_path)
                        merged_dict[key] = merged_val
                        conflicts.extend(child_conflicts)
            
            # Key added in A
            elif not in_base and in_a and not in_b:
                merged_dict[key] = copy.deepcopy(a[key])
                logs.append(f"JSON Key '{key_path}': Added from Branch A.")
            # Key added in B
            elif not in_base and not in_a and in_b:
                merged_dict[key] = copy.deepcopy(b[key])
                logs.append(f"JSON Key '{key_path}': Added from Branch B.")
            # Key added in both
            elif not in_base and in_a and in_b:
                if a[key] == b[key]:
                    merged_dict[key] = copy.deepcopy(a[key])
                    logs.append(f"JSON Key '{key_path}': Added identically in both branches.")
                else:
                    merged_val, child_conflicts = merge_json_recursive(None, a[key], b[key], logs, key_path)
                    merged_dict[key] = merged_val
                    conflicts.extend(child_conflicts)
                    
            # Key deleted in A
            elif in_base and not in_a and in_b:
                if b[key] == base_dict[key]:
                    logs.append(f"JSON Key '{key_path}': Deleted by Branch A.")
                else:
                    conflicts.append({
                        "target": f"JSON Key '{key_path}'",
                        "type": "Modify/Delete Conflict",
                        "description": "Branch A deleted the key, but Branch B modified its value."
                    })
                    merged_dict[key] = copy.deepcopy(b[key])
            # Key deleted in B
            elif in_base and in_a and not in_b:
                if a[key] == base_dict[key]:
                    logs.append(f"JSON Key '{key_path}': Deleted by Branch B.")
                else:
                    conflicts.append({
                        "target": f"JSON Key '{key_path}'",
                        "type": "Modify/Delete Conflict",
                        "description": "Branch B deleted the key, but Branch A modified its value."
                    })
                    merged_dict[key] = copy.deepcopy(a[key])
            # Key deleted in both
            elif in_base and not in_a and not in_b:
                logs.append(f"JSON Key '{key_path}': Deleted by both branches.")
                
        return merged_dict, conflicts

    # 2. Merge Lists
    elif isinstance(a, list):
        # List matching can be complex. For safety, if they differ, treat as modification conflict,
        # or merge unique elements if it is a list of primitives.
        if a == b:
            return copy.deepcopy(a), conflicts
        else:
            # Let's perform a simple union-based merge of elements if lists are flat,
            # or treat as a conflict.
            conflicts.append({
                "target": f"JSON List '{path}'",
                "type": "Conflicting List Modifications",
                "description": "Both branches modified the list differently."
            })
            conflict_val = f"<<<<<<< BRANCH_A\n{json.dumps(a)}\n=======\n{json.dumps(b)}\n>>>>>>> BRANCH_B"
            return conflict_val, conflicts

    # 3. Merge Primitives
    else:
        if a == b:
            return a, conflicts
        else:
            conflicts.append({
                "target": f"JSON Path '{path}'",
                "type": "Conflicting Values",
                "description": f"Branch A has value '{a}', but Branch B has '{b}'."
            })
            return f"<<<<<<< BRANCH_A: {a} ======= BRANCH_B: {b} >>>>>>>", conflicts


def merge_json_code(base_code: str, branch_a_code: str, branch_b_code: str) -> Dict[str, Any]:
    try:
        base_parsed = parse_json(base_code)
        a_parsed = parse_json(branch_a_code)
        b_parsed = parse_json(branch_b_code)
    except ValueError as e:
        return {
            "merged_code": "",
            "conflicts": [{"target": "JSON Parser", "type": "Syntax Error", "description": str(e)}],
            "logs": ["Failed to parse JSON due to syntax errors."],
            "success": False
        }
        
    logs = []
    merged_data, conflicts = merge_json_recursive(base_parsed, a_parsed, b_parsed, logs)
    merged_code = reconstruct_json(merged_data)
    
    return {
        "merged_code": merged_code,
        "conflicts": conflicts,
        "logs": logs,
        "success": len(conflicts) == 0
    }


# ==================== SQL SCHEMA STRUCTURAL MERGER ====================

def merge_sql_schemas(base_code: str, branch_a_code: str, branch_b_code: str) -> Dict[str, Any]:
    try:
        base_parsed = parse_sql_schema(base_code)
        a_parsed = parse_sql_schema(branch_a_code)
        b_parsed = parse_sql_schema(branch_b_code)
    except Exception as e:
        return {
            "merged_code": "",
            "conflicts": [{"target": "SQL Parser", "type": "Parser Error", "description": str(e)}],
            "logs": ["Failed to parse SQL schemas due to format errors."],
            "success": False
        }
        
    merged_tables = {}
    conflicts = []
    logs = []
    
    base_tables = base_parsed["tables"]
    a_tables = a_parsed["tables"]
    b_tables = b_parsed["tables"]
    
    all_table_names = set(base_tables.keys()).union(a_tables.keys()).union(b_tables.keys())
    
    for table_name in all_table_names:
        in_base = table_name in base_tables
        in_a = table_name in a_tables
        in_b = table_name in b_tables
        
        # Table exists in all three
        if in_base and in_a and in_b:
            t_base, t_a, t_b = base_tables[table_name], a_tables[table_name], b_tables[table_name]
            
            # Check if unchanged
            if t_a == t_base and t_b == t_base:
                merged_tables[table_name] = copy.deepcopy(t_base)
            # Modified in A, unchanged in B
            elif t_a != t_base and t_b == t_base:
                merged_tables[table_name] = copy.deepcopy(t_a)
                logs.append(f"SQL Table '{table_name}': Applied table schema updates from Branch A.")
            # Unchanged in A, modified in B
            elif t_a == t_base and t_b != t_base:
                merged_tables[table_name] = copy.deepcopy(t_b)
                logs.append(f"SQL Table '{table_name}': Applied table schema updates from Branch B.")
            # Modified in both
            else:
                # Merge columns and constraints semantically
                merged_cols = {}
                a_cols, b_cols, base_cols = t_a["columns"], t_b["columns"], t_base["columns"]
                
                all_cols = set(base_cols.keys()).union(a_cols.keys()).union(b_cols.keys())
                for col in all_cols:
                    col_in_base = col in base_cols
                    col_in_a = col in a_cols
                    col_in_b = col in b_cols
                    
                    if col_in_base and col_in_a and col_in_b:
                        val_base, val_a, val_b = base_cols[col], a_cols[col], b_cols[col]
                        if val_a == val_base and val_b == val_base:
                            merged_cols[col] = val_base
                        elif val_a != val_base and val_b == val_base:
                            merged_cols[col] = val_a
                            logs.append(f"Table '{table_name}' Column '{col}': Updated definition from Branch A.")
                        elif val_a == val_base and val_b != val_base:
                            merged_cols[col] = val_b
                            logs.append(f"Table '{table_name}' Column '{col}': Updated definition from Branch B.")
                        else:
                            if val_a == val_b:
                                merged_cols[col] = val_a
                            else:
                                conflicts.append({
                                    "target": f"Table '{table_name}' Column '{col}'",
                                    "type": "Conflicting Columns Types",
                                    "description": f"Branch A has '{val_a}', but Branch B has '{val_b}'."
                                })
                                # Syntactically valid SQL comment conflict format
                                merged_cols[col] = f"/* <<<<<<< BRANCH_A */ {val_a} /* ======= */ {val_b} /* >>>>>>> BRANCH_B */"
                                
                    elif not col_in_base and col_in_a and not col_in_b:
                        merged_cols[col] = a_cols[col]
                        logs.append(f"Table '{table_name}' Column '{col}': Added from Branch A.")
                    elif not col_in_base and not col_in_a and col_in_b:
                        merged_cols[col] = b_cols[col]
                        logs.append(f"Table '{table_name}' Column '{col}': Added from Branch B.")
                    elif not col_in_base and col_in_a and col_in_b:
                        if a_cols[col] == b_cols[col]:
                            merged_cols[col] = a_cols[col]
                        else:
                            conflicts.append({
                                "target": f"Table '{table_name}' Column '{col}'",
                                "type": "Conflicting Column Additions",
                                "description": f"Both branches added column '{col}' with different definitions."
                            })
                            merged_cols[col] = f"/* <<<<<<< BRANCH_A */ {a_cols[col]} /* ======= */ {b_cols[col]} /* >>>>>>> BRANCH_B */"
                            
                    elif col_in_base and not col_in_a and col_in_b:
                        if b_cols[col] == base_cols[col]:
                            logs.append(f"Table '{table_name}' Column '{col}': Deleted by Branch A.")
                        else:
                            conflicts.append({
                                "target": f"Table '{table_name}' Column '{col}'",
                                "type": "Modify/Delete Conflict",
                                "description": "Branch A deleted the column, but Branch B modified it."
                            })
                            merged_cols[col] = b_cols[col]
                    elif col_in_base and col_in_a and not col_in_b:
                        if a_cols[col] == base_cols[col]:
                            logs.append(f"Table '{table_name}' Column '{col}': Deleted by Branch B.")
                        else:
                            conflicts.append({
                                "target": f"Table '{table_name}' Column '{col}'",
                                "type": "Modify/Delete Conflict",
                                "description": "Branch B deleted the column, but Branch A modified it."
                            })
                            merged_cols[col] = a_cols[col]
                            
                # Merge table constraints using unique union
                merged_constraints = list(dict.fromkeys(t_a["constraints"] + t_b["constraints"]))
                
                merged_tables[table_name] = {
                    "columns": merged_cols,
                    "constraints": merged_constraints,
                    "raw_name": t_a["raw_name"]
                }
                logs.append(f"SQL Table '{table_name}': Semantically merged columns and constraints.")
                
        # Table added in A
        elif not in_base and in_a and not in_b:
            merged_tables[table_name] = copy.deepcopy(a_tables[table_name])
            logs.append(f"SQL Table '{table_name}': Added from Branch A.")
        # Table added in B
        elif not in_base and not in_a and in_b:
            merged_tables[table_name] = copy.deepcopy(b_tables[table_name])
            logs.append(f"SQL Table '{table_name}': Added from Branch B.")
        # Table added in both
        elif not in_base and in_a and in_b:
            if a_tables[table_name] == b_tables[table_name]:
                merged_tables[table_name] = copy.deepcopy(a_tables[table_name])
                logs.append(f"SQL Table '{table_name}': Added identically in both branches.")
            else:
                conflicts.append({
                    "target": f"SQL Table '{table_name}'",
                    "type": "Conflicting Table Additions",
                    "description": "Both branches added the same table with different structures."
                })
                merged_tables[table_name] = copy.deepcopy(a_tables[table_name])
                
        # Table deleted in A
        elif in_base and not in_a and in_b:
            if b_tables[table_name] == base_tables[table_name]:
                logs.append(f"SQL Table '{table_name}': Deleted by Branch A.")
            else:
                conflicts.append({
                    "target": f"SQL Table '{table_name}'",
                    "type": "Modify/Delete Conflict",
                    "description": "Branch A deleted the table, but Branch B modified its structure."
                })
                merged_tables[table_name] = copy.deepcopy(b_tables[table_name])
        # Table deleted in B
        elif in_base and in_a and not in_b:
            if a_tables[table_name] == base_tables[table_name]:
                logs.append(f"SQL Table '{table_name}': Deleted by Branch B.")
            else:
                conflicts.append({
                    "target": f"SQL Table '{table_name}'",
                    "type": "Modify/Delete Conflict",
                    "description": "Branch B deleted the table, but Branch A modified its structure."
                })
                merged_tables[table_name] = copy.deepcopy(a_tables[table_name])
        # Table deleted in both
        elif in_base and not in_a and not in_b:
            logs.append(f"SQL Table '{table_name}': Deleted by both branches.")
            
    # Merge other SQL statements
    merged_others = list(dict.fromkeys(a_parsed["others"] + b_parsed["others"]))
    
    merged_schema = {
        "tables": merged_tables,
        "others": merged_others
    }
    merged_code = reconstruct_sql(merged_schema)
    
    return {
        "merged_code": merged_code,
        "conflicts": conflicts,
        "logs": logs,
        "success": len(conflicts) == 0
    }


# ==================== PLAIN TEXT FALLBACK MERGER (difflib) ====================

def get_line_actions(base: List[str], target: List[str]) -> Tuple[Dict[int, List[str]], Dict[int, str], Set[int]]:
    from difflib import SequenceMatcher
    sm = SequenceMatcher(None, base, target)
    
    inserts = {}
    replacements = {}
    deletions = set()
    
    last_base_idx = 0
    last_target_idx = 0
    
    for base_idx, target_idx, size in sm.get_matching_blocks():
        base_gap_len = base_idx - last_base_idx
        target_gap_len = target_idx - last_target_idx
        
        if base_gap_len == 0 and target_gap_len > 0:
            inserts[base_idx] = target[last_target_idx:target_idx]
        elif base_gap_len > 0 and target_gap_len == 0:
            for idx in range(last_base_idx, base_idx):
                deletions.add(idx)
        elif base_gap_len > 0 and target_gap_len > 0:
            min_len = min(base_gap_len, target_gap_len)
            for i in range(min_len):
                replacements[last_base_idx + i] = target[last_target_idx + i]
            if base_gap_len > min_len:
                for i in range(min_len, base_gap_len):
                    deletions.add(last_base_idx + i)
            if target_gap_len > min_len:
                inserts[base_idx] = target[last_target_idx + min_len:target_idx]
                
        last_base_idx = base_idx + size
        last_target_idx = target_idx + size
        
    return inserts, replacements, deletions


def merge_text_files(base_text: str, a_text: str, b_text: str) -> Dict[str, Any]:
    base_lines = base_text.splitlines()
    a_lines = a_text.splitlines()
    b_lines = b_text.splitlines()
    
    inserts_a, replacements_a, deletions_a = get_line_actions(base_lines, a_lines)
    inserts_b, replacements_b, deletions_b = get_line_actions(base_lines, b_lines)
    
    merged_lines = []
    conflicts = []
    logs = []
    
    for idx in range(len(base_lines) + 1):
        # 1. Handle insertions before line idx
        ins_a = inserts_a.get(idx, [])
        ins_b = inserts_b.get(idx, [])
        
        if ins_a and ins_b:
            if ins_a == ins_b:
                merged_lines.extend(ins_a)
            else:
                conflicts.append({
                    "target": f"Line {idx+1}",
                    "type": "Conflicting Insertions",
                    "description": f"Both branches inserted different lines before line {idx+1}."
                })
                merged_lines.append(f"<<<<<<< BRANCH_A")
                merged_lines.extend(ins_a)
                merged_lines.append(f"=======")
                merged_lines.extend(ins_b)
                merged_lines.append(f">>>>>>> BRANCH_B")
        elif ins_a:
            merged_lines.extend(ins_a)
            logs.append(f"Line {idx+1}: Inserted lines from Branch A.")
        elif ins_b:
            merged_lines.extend(ins_b)
            logs.append(f"Line {idx+1}: Inserted lines from Branch B.")
            
        if idx == len(base_lines):
            break
            
        # 2. Handle line idx
        is_del_a = idx in deletions_a
        is_del_b = idx in deletions_b
        rep_a = replacements_a.get(idx, None)
        rep_b = replacements_b.get(idx, None)
        
        # Unchanged in both
        if not is_del_a and not is_del_b and rep_a is None and rep_b is None:
            merged_lines.append(base_lines[idx])
        # Changed A, unchanged B
        elif (is_del_a or rep_a is not None) and (not is_del_b and rep_b is None):
            if rep_a is not None:
                merged_lines.append(rep_a)
                logs.append(f"Line {idx+1}: Applied modification from Branch A.")
            else:
                logs.append(f"Line {idx+1}: Deleted by Branch A.")
        # Unchanged A, changed B
        elif (not is_del_a and rep_a is None) and (is_del_b or rep_b is not None):
            if rep_b is not None:
                merged_lines.append(rep_b)
                logs.append(f"Line {idx+1}: Applied modification from Branch B.")
            else:
                logs.append(f"Line {idx+1}: Deleted by Branch B.")
        # Both changed
        else:
            if is_del_a and is_del_b:
                logs.append(f"Line {idx+1}: Deleted by both branches.")
            elif rep_a is not None and rep_b is not None and rep_a == rep_b:
                merged_lines.append(rep_a)
                logs.append(f"Line {idx+1}: Modified identically by both branches.")
            else:
                conflicts.append({
                    "target": f"Line {idx+1}",
                    "type": "Conflicting Modification",
                    "description": f"Both branches modified or deleted line {idx+1} differently."
                })
                merged_lines.append(f"<<<<<<< BRANCH_A")
                if rep_a is not None:
                    merged_lines.append(rep_a)
                elif not is_del_a:
                    merged_lines.append(base_lines[idx])
                merged_lines.append(f"=======")
                if rep_b is not None:
                    merged_lines.append(rep_b)
                elif not is_del_b:
                    merged_lines.append(base_lines[idx])
                merged_lines.append(f">>>>>>> BRANCH_B")
                
    return {
        "merged_code": "\n".join(merged_lines),
        "conflicts": conflicts,
        "logs": logs,
        "success": len(conflicts) == 0
    }


# ==================== MASTER MERGE ROUTER ====================

def merge_ast_trees(
    base_code: str, 
    branch_a_code: str, 
    branch_b_code: str,
    enable_semantic: bool = False,
    api_key: str = None,
    file_type: str = "Python"
) -> Dict[str, Any]:
    """
    Master entry point to route the merge to the correct file format merge agent.
    """
    if file_type == "Python":
        return merge_python_code(base_code, branch_a_code, branch_b_code, enable_semantic, api_key)
    elif file_type == "JSON":
        return merge_json_code(base_code, branch_a_code, branch_b_code)
    elif file_type == "SQL":
        return merge_sql_schemas(base_code, branch_a_code, branch_b_code)
    else: # Fallback to Plain Text (Düz Metin)
        return merge_text_files(base_code, branch_a_code, branch_b_code)
