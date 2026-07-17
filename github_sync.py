"""
GitHub Sync Module for Multi-Agent AST Git Conflict Resolver.
Handles authentication, branch file tree scanning, merge-base detection,
conflict resolution, and pushing the merged tree as a merge commit to a new branch.
"""

import base64
from typing import Dict, Any, List, Tuple
from github import Github, InputGitTreeElement
from merge_agents import merge_ast_trees

import re

class GitHubMergeClient:
    def __init__(self, token: str, repo_name: str, branch_a: str, branch_b: str):
        # Input validation for security
        if not re.match(r"^[a-zA-Z0-9._-]+/[a-zA-Z0-9._-]+$", repo_name):
            raise ValueError("Geçersiz depo adı formatı. Format 'Kullanıcı/Repo' şeklinde olmalıdır.")
        if not re.match(r"^[a-zA-Z0-9._/-]+$", branch_a) or not re.match(r"^[a-zA-Z0-9._/-]+$", branch_b):
            raise ValueError("Geçersiz şube adı formatı.")
            
        self.token = token
        self.repo_name = repo_name
        self.branch_a = branch_a
        self.branch_b = branch_b
        
        self.g = None
        self.repo = None
        self.resolved_files = {} # path -> {"type": "sha"/"content"/"deleted", "sha": str, "content": str}
        self.merge_logs = []
        self.conflicts = []
        self.is_merged = False

    def connect(self) -> None:
        """Authenticates with the GitHub API."""
        try:
            self.g = Github(self.token)
            self.repo = self.g.get_repo(self.repo_name)
        except Exception as e:
            raise ValueError(f"GitHub bağlantı hatası (Token veya Repo adını kontrol edin): {e}")

    def get_file_content(self, sha: str) -> str:
        """Downloads and decodes file content from a blob SHA."""
        try:
            blob = self.repo.get_git_blob(sha)
            content_bytes = base64.b64decode(blob.content)
            return content_bytes.decode("utf-8")
        except Exception as e:
            raise ValueError(f"Dosya içeriği indirilemedi (SHA: {sha}): {e}")

    def analyze_and_merge(self, enable_semantic: bool = True, api_key: str = None) -> List[Dict[str, Any]]:
        """
        Scans both branches, finds the merge-base (common ancestor),
        and merges overlapping changes.
        """
        self.connect()
        self.merge_logs = []
        self.conflicts = []
        self.resolved_files = {}
        
        self.merge_logs.append("⚡ GitHub bağlantısı başarılı. Şube analizleri başlıyor...")
        
        # 1. Detect merge base (common ancestor)
        try:
            comparison = self.repo.compare(self.branch_a, self.branch_b)
            base_sha = comparison.merge_base_commit.sha
            self.merge_logs.append(f"🔗 Ortak ata (merge-base) tespit edildi: {base_sha[:8]}")
        except Exception as e:
            raise ValueError(f"Ortak ata bulunamadı. Şube isimlerini kontrol edin: {e}")

        # 2. Get references
        try:
            ref_a = self.repo.get_git_ref(f"heads/{self.branch_a}")
            ref_b = self.repo.get_git_ref(f"heads/{self.branch_b}")
        except Exception as e:
            raise ValueError(f"Şube referansları alınamadı: {e}")

        # 3. Retrieve recursive Git trees
        tree_base = self.repo.get_git_tree(base_sha, recursive=True)
        tree_a = self.repo.get_git_tree(ref_a.object.sha, recursive=True)
        tree_b = self.repo.get_git_tree(ref_b.object.sha, recursive=True)

        # 4. Map paths to items
        files_base = {item.path: item for item in tree_base.tree if item.type == "blob"}
        files_a = {item.path: item for item in tree_a.tree if item.type == "blob"}
        files_b = {item.path: item for item in tree_b.tree if item.type == "blob"}

        all_paths = sorted(list(set(files_a.keys()).union(files_b.keys())))
        
        # We will return list of files and their statuses for display
        file_tree_list = []

        for path in all_paths:
            in_base = path in files_base
            in_a = path in files_a
            in_b = path in files_b
            
            sha_base = files_base[path].sha if in_base else None
            sha_a = files_a[path].sha if in_a else None
            sha_b = files_b[path].sha if in_b else None
            
            # Determine file type based on extension
            file_type = "Düz Metin"
            if path.endswith(".py"):
                file_type = "Python"
            elif path.endswith(".json"):
                file_type = "JSON"
            elif path.endswith(".sql"):
                file_type = "SQL"

            # Case 1: File is identical in A and B
            if in_a and in_b and sha_a == sha_b:
                self.resolved_files[path] = {"type": "sha", "sha": sha_a}
                file_tree_list.append({"path": path, "status": "Değişiklik Yok", "details": "Her iki şubede de aynı"})
                
            # Case 2: Modified in A, unmodified in B
            elif in_a and (not in_b or sha_b == sha_base):
                # B didn't touch it (either unmodified or deleted, let's check)
                if not in_b and not in_base: # added in A, not in B or base
                    self.resolved_files[path] = {"type": "sha", "sha": sha_a}
                    file_tree_list.append({"path": path, "status": "A Şubesinde Eklendi", "details": "B'de yok, doğrudan eklendi"})
                elif not in_b and in_base: # deleted in B, unmodified in A
                    # This means A kept it, B deleted it (Delete/Modify conflict or clean delete).
                    # Since A didn't modify it (sha_a == sha_base), it's a clean deletion from B.
                    # We delete it.
                    if sha_a == sha_base:
                        self.resolved_files[path] = {"type": "deleted"}
                        file_tree_list.append({"path": path, "status": "Silindi", "details": "B şubesi tarafından silindi"})
                    else:
                        # Modified in A, deleted in B -> Conflict
                        self.merge_logs.append(f"⚠️ Dosya '{path}': A'da değiştirildi, B'de silindi (Çakışma).")
                        self.conflicts.append({
                            "target": f"Dosya '{path}'",
                            "type": "Modify/Delete Conflict",
                            "description": "Branch A'da değiştirilen dosya Branch B'de silindi."
                        })
                        # Keep A's version as fallback
                        self.resolved_files[path] = {"type": "sha", "sha": sha_a}
                        file_tree_list.append({"path": path, "status": "Değişiklik/Silme Çakışması", "details": "A'da düzenlendi, B'de silindi"})
                else: # modified in A, unmodified in B
                    self.resolved_files[path] = {"type": "sha", "sha": sha_a}
                    file_tree_list.append({"path": path, "status": "A Şubesi Öncelikli", "details": "Sadece A'da değiştirildi"})

            # Case 3: Modified in B, unmodified in A
            elif in_b and (not in_a or sha_a == sha_base):
                if not in_a and not in_base: # added in B
                    self.resolved_files[path] = {"type": "sha", "sha": sha_b}
                    file_tree_list.append({"path": path, "status": "B Şubesinde Eklendi", "details": "A'da yok, doğrudan eklendi"})
                elif not in_a and in_base: # deleted in A, unmodified in B
                    if sha_b == sha_base:
                        self.resolved_files[path] = {"type": "deleted"}
                        file_tree_list.append({"path": path, "status": "Silindi", "details": "A şubesi tarafından silindi"})
                    else:
                        # Modified in B, deleted in A -> Conflict
                        self.merge_logs.append(f"⚠️ Dosya '{path}': B'de değiştirildi, A'da silindi (Çakışma).")
                        self.conflicts.append({
                            "target": f"Dosya '{path}'",
                            "type": "Modify/Delete Conflict",
                            "description": "Branch B'de değiştirilen dosya Branch A'da silindi."
                        })
                        self.resolved_files[path] = {"type": "sha", "sha": sha_b}
                        file_tree_list.append({"path": path, "status": "Silme/Değişiklik Çakışması", "details": "B'de düzenlendi, A'da silindi"})
                else: # modified in B, unmodified in A
                    self.resolved_files[path] = {"type": "sha", "sha": sha_b}
                    file_tree_list.append({"path": path, "status": "B Şubesi Öncelikli", "details": "Sadece B'de değiştirildi"})

            # Case 4: Modified in both branches (True Overlap/Conflict)
            else:
                self.merge_logs.append(f"🔍 Dosya '{path}': Her iki şubede de değiştirilmiş. Semantik motor çalıştırılıyor...")
                
                # Fetch contents
                content_base = self.get_file_content(sha_base) if in_base else ""
                content_a = self.get_file_content(sha_a)
                content_b = self.get_file_content(sha_b)
                
                # Merge using our multi-format engine
                merge_res = merge_ast_trees(
                    content_base, content_a, content_b,
                    enable_semantic=enable_semantic,
                    api_key=api_key,
                    file_type=file_type
                )
                
                self.resolved_files[path] = {"type": "content", "content": merge_res["merged_code"]}
                
                # Collect conflicts and logs
                if merge_res["conflicts"]:
                    self.conflicts.extend(merge_res["conflicts"])
                    file_tree_list.append({"path": path, "status": "Çakışmalı Birleşme", "details": f"{len(merge_res['conflicts'])} adet çakışma var"})
                else:
                    file_tree_list.append({"path": path, "status": "Otomatik Birleşti", "details": "Semantik motor birleştirdi"})
                    
                for l in merge_res["logs"]:
                    self.merge_logs.append(f"[{path}] {l}")

        self.is_merged = True
        return file_tree_list

    def push_resolved_tree(self) -> str:
        """
        Creates a Git Tree and a Merge Commit on GitHub,
        then updates/creates the 'resolved-semantic-merge' branch.
        
        Returns:
            str: URL of the pushed branch.
        """
        if not self.is_merged:
            raise ValueError("Önce analizi çalıştırmalısınız.")
            
        try:
            ref_a = self.repo.get_git_ref(f"heads/{self.branch_a}")
            ref_b = self.repo.get_git_ref(f"heads/{self.branch_b}")
            
            # 1. Construct the complete git tree elements
            tree_elements = []
            for path, info in self.resolved_files.items():
                if info["type"] == "deleted":
                    continue
                elif info["type"] == "sha":
                    element = InputGitTreeElement(path=path, mode="100644", type="blob", sha=info["sha"])
                    tree_elements.append(element)
                elif info["type"] == "content":
                    element = InputGitTreeElement(path=path, mode="100644", type="blob", content=info["content"])
                    tree_elements.append(element)

            self.merge_logs.append("📤 GitHub üzerinde yeni git ağacı oluşturuluyor...")
            new_tree = self.repo.create_git_tree(tree_elements)

            # 2. Create the merge commit (two parents)
            self.merge_logs.append("📝 Çift ebeveynli (Merge Commit) commit kaydı yapılıyor...")
            new_commit = self.repo.create_git_commit(
                message="merge: Semantic AST conflict resolution merge commit",
                tree=new_tree,
                parents=[self.repo.get_git_commit(ref_a.object.sha), self.repo.get_git_commit(ref_b.object.sha)]
            )

            # 3. Create or update the ref
            branch_name = "resolved-semantic-merge"
            self.merge_logs.append(f"🌿 '{branch_name}' şubesi güncelleniyor...")
            try:
                ref = self.repo.get_git_ref(f"heads/{branch_name}")
                ref.edit(sha=new_commit.sha, force=True)
            except Exception:
                self.repo.create_git_ref(f"refs/heads/{branch_name}", sha=new_commit.sha)

            self.merge_logs.append(f"🎉 Başarıyla pushlandı! '{branch_name}' şubesi oluşturuldu.")
            return f"https://github.com/{self.repo_name}/tree/{branch_name}"
            
        except Exception as e:
            raise ValueError(f"GitHub'a pushlanırken hata oluştu: {e}")
