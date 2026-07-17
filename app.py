"""
Streamlit Application for Multi-Agent AST Git Conflict Resolver & Merge Simulator.
Provides a modern visual interface to:
1. Simulates AST-based merging of standalone code snippets (Local Simulator).
2. Connects to GitHub API to pull, semantically merge, and push a full repository (GitHub Integration).
"""

import streamlit as st
import ast
import pandas as pd
import html
from parser_engine import parse_code, reconstruct_code
from merge_agents import merge_ast_trees
from github_sync import GitHubMergeClient

# Page configuration
st.set_page_config(
    page_title="AstroMerge: Multi-Agent AST Git Conflict Resolver",
    page_icon="🧬",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom premium CSS styling for modern visuals
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;800&family=JetBrains+Mono:wght@400;700&display=swap');
    
    html, body, [class*="css"] {
        font-family: 'Outfit', sans-serif;
    }
    
    .stTextArea textarea {
        font-family: 'JetBrains Mono', monospace;
        font-size: 14px;
        background-color: #0e1117;
        color: #c9d1d9;
        border-radius: 8px;
        border: 1px solid #30363d;
    }
    
    .stTextArea textarea:focus {
        border-color: #58a6ff;
        box-shadow: 0 0 0 1px #58a6ff;
    }
    
    .header-container {
        padding: 2rem 1.5rem;
        background: linear-gradient(135deg, #1f1a3a 0%, #0d0b18 100%);
        border-radius: 12px;
        border: 1px solid #3a1c5d;
        margin-bottom: 2rem;
        box-shadow: 0 4px 20px rgba(0,0,0,0.4);
    }
    
    .header-title {
        font-size: 2.2rem;
        font-weight: 800;
        background: linear-gradient(90deg, #a855f7 0%, #6366f1 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 0.5rem;
    }
    
    .header-subtitle {
        color: #94a3b8;
        font-size: 1rem;
    }
    
    .card {
        background-color: #161b22;
        padding: 1.5rem;
        border-radius: 10px;
        border: 1px solid #30363d;
        margin-bottom: 1rem;
    }
    
    .conflict-card {
        border-left: 5px solid #ff7b72 !important;
        background-color: #211517 !important;
    }
    
    .log-card {
        border-left: 5px solid #58a6ff !important;
        background-color: #0f1d30 !important;
    }
    
    .success-card {
        border-left: 5px solid #56d364 !important;
        background-color: #132317 !important;
    }
</style>
""", unsafe_allow_html=True)

# ----------------- ALL PRESETS BY FILE TYPE -----------------
PRESETS = {
    "Python": {
        "Semantic Rename & Call Updates (Akıllı Refaktör)": {
            "description": "Branch A fonksiyon adını değiştirdi (calculate_price -> get_total_cost). Branch B ise fonksiyon adını aynı tutup gövdeyi güncelledi (vergi ekledi). Sistem hem bunları birleştirir hem de alttaki print_invoice() içindeki eski çağrıları otomatik olarak get_total_cost() olarak yeniden refaktör eder!",
            "base": '''def calculate_price(item_count, price_per_item):
    total = item_count * price_per_item
    return total

def print_invoice():
    price = calculate_price(5, 100)
    print("Fatura Tutarı:", price)
''',
            "branch_a": '''def get_total_cost(item_count, price_per_item):
    total = item_count * price_per_item
    return total

def print_invoice():
    price = calculate_price(5, 100)
    print("Fatura Tutarı:", price)
''',
            "branch_b": '''def calculate_price(item_count, price_per_item):
    total = item_count * price_per_item
    tax = total * 0.18
    return total + tax

def print_invoice():
    price = calculate_price(5, 100)
    print("Fatura Tutarı:", price)
'''
        },
        "Semantik AI Çakışma Çözümü (LLM)": {
            "description": "Her iki branch de aynı fonksiyonun gövdesini farklı mantıklarla değiştirdi. Semantik AI Çözümü aktif edildiğinde, sistem Gemini AI Ajanını çalıştırır ve iki mantığı akıllıca birleştirir (Önce A'nın %15 indirimini yapar, ardından kalan tutar 200 TL'den fazlaysa B'nin 50 TL indirimini uygular).",
            "base": '''def calculate_discount(price):
    return price * 0.1
''',
            "branch_a": '''def calculate_discount(price):
    # Branch A: %15 indirim uygula
    return price * 0.15
''',
            "branch_b": '''def calculate_discount(price):
    # Branch B: Sabit 50 TL indirim uygula
    if price > 200:
        return price - 50
    return price
'''
        },
        "Sınıf Metodu Ekleme & Güncelleme (Otomatik)": {
            "description": "Sınıf içi metot düzeyinde yeniden adlandırma (add -> sum_values) ve gövde güncellemelerinin akıllıca birleştirilmesi simülasyonu.",
            "base": '''class Calculator:
    def add(self, a, b):
        return a + b
        
    def subtract(self, a, b):
        return a - b
''',
            "branch_a": '''class Calculator:
    def sum_values(self, a, b):
        return a + b
        
    def subtract(self, a, b):
        return a - b
''',
            "branch_b": '''class Calculator:
    def add(self, a, b):
        print("Adding two values structurally...")
        return a + b
        
    def subtract(self, a, b):
        return a - b
'''
        }
    },
    
    "JSON": {
        "JSON Yapısal Konfigürasyon Birleştirme": {
            "description": "Branch A 'settings.port' değerini güncelledi. Branch B ise yeni bir 'settings.theme' anahtarı ve 'api_timeout' parametresi ekledi. Sistem bunları çakışmasız tek bir JSON objesinde birleştirir.",
            "base": '''{
    "app_name": "ConflictResolver",
    "version": "1.0.0",
    "settings": {
        "port": 8080,
        "debug": true
    }
}''',
            "branch_a": '''{
    "app_name": "ConflictResolver",
    "version": "1.0.0",
    "settings": {
        "port": 9000,
        "debug": true
    }
}''',
            "branch_b": '''{
    "app_name": "ConflictResolver",
    "version": "1.0.0",
    "settings": {
        "port": 8080,
        "debug": true,
        "theme": "dark"
    },
    "api_timeout": 30
}'''
        },
        "JSON Çakışmalı Değer Değişimi": {
            "description": "Her iki branch de aynı konfigürasyon anahtarının (port) değerini farklı şekilde değiştirdi. Sistem JSON geçerliliğini bozmadan çakışma bilgisini değerin içine yerleştirir.",
            "base": '''{
    "port": 8080
}''',
            "branch_a": '''{
    "port": 9000
}''',
            "branch_b": '''{
    "port": 5000
}'''
        }
    },
    
    "SQL": {
        "SQL Şema Kolon Ekleme & Tip Değişimi": {
            "description": "Branch A 'users' tablosuna yeni bir 'age' kolonu ekledi. Branch B ise 'email' kolonunun tipini VARCHAR(255) yaptı. Sistem bunları akıllıca tek bir CREATE TABLE şemasında birleştirir.",
            "base": '''CREATE TABLE users (
    id INT PRIMARY KEY,
    username VARCHAR(50) NOT NULL,
    email VARCHAR(100)
);''',
            "branch_a": '''CREATE TABLE users (
    id INT PRIMARY KEY,
    username VARCHAR(50) NOT NULL,
    email VARCHAR(100),
    age INT
);''',
            "branch_b": '''CREATE TABLE users (
    id INT PRIMARY KEY,
    username VARCHAR(50) NOT NULL,
    email VARCHAR(255) NOT NULL
);'''
        },
        "SQL Tablo Ekleme & Güncelleme": {
            "description": "Branch A 'posts' adında yeni bir tablo ekledi. Branch B ise 'users' tablosunun kolonlarını güncelledi. Sistem her iki tabloyu da tek SQL şemasında çakışmasız sentezler.",
            "base": '''CREATE TABLE users (
    id INT PRIMARY KEY,
    username VARCHAR(50) NOT NULL
);''',
            "branch_a": '''CREATE TABLE users (
    id INT PRIMARY KEY,
    username VARCHAR(50) NOT NULL
);

CREATE TABLE posts (
    id INT PRIMARY KEY,
    title VARCHAR(100),
    user_id INT
);''',
            "branch_b": '''CREATE TABLE users (
    id INT PRIMARY KEY,
    username VARCHAR(50) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);'''
        }
    },
    
    "Düz Metin": {
        ".env Konfigürasyon Dosyası Birleştirme": {
            "description": "difflib satır tabanlı hizalama. Branch A ve Branch B .env dosyasına farklı değişkenler ekledi. Sistem bunları çakışmasız satır bazlı birleştirir.",
            "base": '''PORT=8080
DB_HOST=localhost
DB_USER=root''',
            "branch_a": '''PORT=9000
DB_HOST=localhost
DB_USER=root
DB_PASS=secret123''',
            "branch_b": '''PORT=8080
DB_HOST=192.168.1.50
DB_USER=root
LOG_LEVEL=debug'''
        },
        "Metin Çakışması (Conflict) Senaryosu": {
            "description": "Aynı satır üzerinde iki şube de farklı değişiklik yaptı. difflib Fallback Ajanı standart git çakışma belirteçleri ekler.",
            "base": '''Proje Adı: AST Resolver
Versiyon: 1.0.0''',
            "branch_a": '''Proje Adı: AST Semantic Merge Resolver
Versiyon: 1.0.0''',
            "branch_b": '''Proje Adı: AST Merge Simulator Engine
Versiyon: 1.0.0'''
        }
    }
}

# Header banner
st.markdown(f"""
<div class="header-container">
    <div class="header-title">🧬 AstroMerge: Multi-Agent AST Git Conflict Resolver</div>
    <div class="header-subtitle">GitHub Entegreli - Soyut Sözdizimi Ağacı (AST) ve AI Ajanları Kullanan Tam Proje Semantik Birleştirme Sunucusu</div>
</div>
""", unsafe_allow_html=True)

# ----------------- TABS SETUP -----------------
tab_local, tab_github = st.tabs(["💻 Yerel Simülatör", "🐙 GitHub Entegrasyonu"])

# ==================== TAB 1: LOCAL SIMULATOR ====================
with tab_local:
    # Sidebar control triggers
    st.markdown("### 🧬 Tekil Dosya Simülasyonu")
    st.write("Bilgisayarınızdaki kod parçalarını veya yerel dosyaları anında test etmek için bu sekmeyi kullanabilirsiniz.")

    # Show warning if file uploaders are active in sidebar
    st.sidebar.markdown("---")
    st.sidebar.markdown("### 💡 İpucu")
    st.sidebar.info("Aşağıdaki ayarlar 'Yerel Simülatör' sekmesi için geçerlidir.")

    # 1. Select File Type
    local_file_type = st.sidebar.selectbox(
        "Simülatör Dosya Türü:",
        options=["Python", "JSON", "SQL", "Düz Metin"],
        key="local_file_type_select"
    )

    # 2. Select Preset based on File Type
    local_presets = PRESETS[local_file_type]
    local_preset_selected = st.sidebar.selectbox(
        "Simülatör Şablonu Seçin:",
        options=list(local_presets.keys()),
        key="local_preset_select"
    )

    # File upload section (dynamic extensions based on file type)
    file_exts = {
        "Python": ["py"],
        "JSON": ["json"],
        "SQL": ["sql"],
        "Düz Metin": ["txt", "env", "md"]
    }

    st.sidebar.markdown("### 📁 Yerel Dosya Yükle")
    base_file = st.sidebar.file_uploader(f"Base Dosyası ({', '.join(file_exts[local_file_type])})", type=file_exts[local_file_type], key="base_file_up")
    branch_a_file = st.sidebar.file_uploader(f"Branch A (Ours) ({', '.join(file_exts[local_file_type])})", type=file_exts[local_file_type], key="branch_a_file_up")
    branch_b_file = st.sidebar.file_uploader(f"Branch B (Theirs) ({', '.join(file_exts[local_file_type])})", type=file_exts[local_file_type], key="branch_b_file_up")

    # ----------------- RESOLVE SOURCE CODES -----------------
    default_base = local_presets[local_preset_selected]["base"]
    default_a = local_presets[local_preset_selected]["branch_a"]
    default_b = local_presets[local_preset_selected]["branch_b"]

    if base_file is not None:
        default_base = base_file.getvalue().decode("utf-8")
    if branch_a_file is not None:
        default_a = branch_a_file.getvalue().decode("utf-8")
    if branch_b_file is not None:
        default_b = branch_b_file.getvalue().decode("utf-8")

    st.info(f"**Senaryo Açıklaması:** {local_presets[local_preset_selected]['description']}")

    # Code Editors Column Setup
    col1, col2, col3 = st.columns(3)

    with col1:
        st.subheader("📁 Base Kod (Ortak Ata)")
        base_code = st.text_area("Base Source", value=default_base, height=280, key="base_editor_txt", label_visibility="collapsed")

    with col2:
        st.subheader("🌿 Branch A (Ours)")
        branch_a_code = st.text_area("Branch A Source", value=default_a, height=280, key="branch_a_editor_txt", label_visibility="collapsed")

    with col3:
        st.subheader("🌿 Branch B (Theirs)")
        branch_b_code = st.text_area("Branch B Source", value=default_b, height=280, key="branch_b_editor_txt", label_visibility="collapsed")

    # Determine Syntax Highlighting and Download Filename
    syntax_langs = {"Python": "python", "JSON": "json", "SQL": "sql", "Düz Metin": "plaintext"}
    download_filenames = {"Python": "main_resolved.py", "JSON": "config_resolved.json", "SQL": "schema_resolved.sql", "Düz Metin": "resolved.txt"}
    download_mimes = {"Python": "text/x-python", "JSON": "application/json", "SQL": "application/sql", "Düz Metin": "text/plain"}

    st.markdown("<br>", unsafe_allow_html=True)
    if st.button(f"🧬 {local_file_type} Dosyasını Birleştir (Yerel)", type="primary", use_container_width=True):
        with st.spinner("AST ve mantık analiz ediliyor..."):
            # Use general key/toggle from sidebar
            result = merge_ast_trees(
                base_code, branch_a_code, branch_b_code, 
                enable_semantic=enable_semantic, api_key=api_key,
                file_type=local_file_type
            )
            
        st.markdown("---")
        st.markdown("## 📊 Birleştirme Sonuçları")
        res_col1, res_col2 = st.columns([2, 1])
        
        with res_col1:
            st.subheader("📝 Birleştirilmiş Çıktı")
            if result["merged_code"]:
                st.code(result["merged_code"], language=syntax_langs[local_file_type])
                st.download_button(
                    label=f"📥 {download_filenames[local_file_type]} Olarak İndir",
                    data=result["merged_code"],
                    file_name=download_filenames[local_file_type],
                    mime=download_mimes[local_file_type],
                    use_container_width=True
                )
            else:
                st.warning("Kod oluşturulamadı. Sözdizimini kontrol edin.")
                
        with res_col2:
            st.subheader("🤖 Birleştirici Ajan Günlüğü")
            if result["success"]:
                st.markdown('<div class="card success-card"><strong>✅ Birleştirme Başarılı!</strong><br>Çakışmalar çözüldü.</div>', unsafe_allow_html=True)
            else:
                st.markdown(f'<div class="card conflict-card"><strong>⚠️ Çakışma Tespit Edildi ({len(result["conflicts"])} adet)</strong></div>', unsafe_allow_html=True)
                
            if result["logs"]:
                st.markdown("#### ⚙️ Yapılan İşlemler:")
                for log in result["logs"]:
                    st.markdown(f'<div class="card log-card" style="padding:0.5rem; margin-bottom:0.3rem; font-size:0.85rem;">{html.escape(log)}</div>', unsafe_allow_html=True)
            if result["conflicts"]:
                st.markdown("#### 🚨 Çakışma Detayları:")
                for conf in result["conflicts"]:
                    st.markdown(f'<div class="card conflict-card" style="padding:0.5rem; margin-bottom:0.3rem; font-size:0.85rem;">💥 <strong>{html.escape(conf["target"])}</strong> ({html.escape(conf["type"])}):<br>{html.escape(conf["description"])}</div>', unsafe_allow_html=True)


# ==================== TAB 2: GITHUB INTEGRATION ====================
with tab_github:
    st.markdown("### 🐙 GitHub Proje Entegrasyon Paneli")
    st.write("Doğrudan GitHub API'si üzerinden bir reponun iki branch'ini karşılaştırıp tüm klasör ağacını semantik birleştirin ve yeni bir branch'e commit yapın.")
    
    # 2-Column form layout
    git_col1, git_col2 = st.columns(2)
    
    with git_col1:
        git_token = st.text_input("GitHub Personal Access Token (PAT):", type="password", help="GitHub repo erişimi için yetkilendirme jetonu.")
        git_repo = st.text_input("GitHub Repository (Kullanici/Repo):", placeholder="Orn: dogukan/my-python-app")
        
    with git_col2:
        git_branch_a = st.text_input("Branch A (Ours - Temel Dal):", value="main", help="Birleştirilecek ve üzerine yeni kod eklenecek ana dal.")
        git_branch_b = st.text_input("Branch B (Theirs - Karşı Dal):", value="dev", help="Değişikliklerin çekileceği dal.")

    # Action triggers
    st.markdown("<br>", unsafe_allow_html=True)
    if st.button("🐙 GitHub Projesini Çek ve Semantik Merge Et", type="primary", use_container_width=True):
        if not git_token or not git_repo or not git_branch_a or not git_branch_b:
            st.error("Lütfen tüm GitHub bağlantı alanlarını doldurun.")
        else:
            with st.spinner("GitHub reposu taranıyor, şubeler indiriliyor ve semantik çakışmalar çözülüyor..."):
                try:
                    # Initialize and store client in session state
                    client = GitHubMergeClient(git_token, git_repo, git_branch_a, git_branch_b)
                    
                    # Run the sync analyzer and merge
                    file_list = client.analyze_and_merge(enable_semantic=enable_semantic, api_key=api_key)
                    
                    st.session_state.git_client = client
                    st.session_state.git_file_list = file_list
                    st.success("Analiz ve Semantik Birleştirme başarıyla tamamlandı!")
                except Exception as e:
                    st.error(f"Birleştirme hatası: {e}")

    # Render results if client state is stored
    if "git_client" in st.session_state:
        client = st.session_state.git_client
        file_list = st.session_state.git_file_list
        
        st.markdown("---")
        st.markdown("### 📊 GitHub Proje Birleştirme Raporu")
        
        # Grid layout for files list and agent logs
        git_res1, git_res2 = st.columns([1, 1])
        
        with git_res1:
            st.subheader("📁 Proje Klasör Ağacı Durumu")
            # Show interactive table of files
            df_files = pd.DataFrame(file_list)
            if not df_files.empty:
                # Rename headers for better visuals
                df_files.columns = ["Dosya Yolu", "Durum", "Detaylar"]
                st.dataframe(df_files, use_container_width=True, hide_index=True)
            else:
                st.info("Repoda dosya bulunamadı.")
                
            # If successfully merged, show the green Push Button!
            st.markdown("<br>", unsafe_allow_html=True)
            if st.button("🟢 Çözülmüş Projeyi GitHub'a Pushla!", type="primary", use_container_width=True):
                with st.spinner("Yeni 'resolved-semantic-merge' şubesi oluşturuluyor ve çift ebeveynli merge commit pushlanıyor..."):
                    try:
                        branch_url = client.push_resolved_tree()
                        st.balloons()
                        escaped_url = html.escape(branch_url)
                        st.markdown(
                            f'<div class="card success-card" style="padding:1.5rem;">'
                            f'🎉 <strong>Harika! Proje başarıyla pushlandı!</strong><br>'
                            f'Oluşturulan yeni şubeyi incelemek için tıklayın:<br>'
                            f'<a href="{escaped_url}" target="_blank" style="color:#56d364; font-size:1.1rem; font-weight:600;">🔗 GitHub Şube Bağlantısı (resolved-semantic-merge)</a>'
                            f'</div>',
                            unsafe_allow_html=True
                        )
                    except Exception as push_err:
                        st.error(f"Push hatası: {push_err}")
                        
        with git_res2:
            st.subheader("🤖 Ajan Birleştirme Günlüğü (Logs)")
            
            # Status card
            if not client.conflicts:
                st.markdown('<div class="card success-card"><strong>✅ Çakışmasız Birleştirme</strong><br>Klasördeki tüm çakışmalar semantik olarak çözüldü ve pushlanmaya hazır.</div>', unsafe_allow_html=True)
            else:
                st.markdown(f'<div class="card conflict-card"><strong>⚠️ Çakışma Tespit Edildi ({len(client.conflicts)} adet)</strong><br>Kodlarda çözülemeyen çakışmalar var. Çakışma işaretleri dosyaların içine yerleştirildi.</div>', unsafe_allow_html=True)
                
            # Logs list
            if client.merge_logs:
                st.markdown("#### ⚙️ Yapılan Semantik/Klasör İşlemleri:")
                for log in client.merge_logs:
                    escaped_log = html.escape(log)
                    if "Semantik Referans" in log or "🔗" in log:
                        st.markdown(f'<div class="card log-card" style="padding:0.4rem; margin-bottom:0.2rem; font-size:0.8rem; border-left: 3px solid #a855f7 !important; background-color: #1a0f2b !important;">{escaped_log}</div>', unsafe_allow_html=True)
                    elif "başarıyla" in log or "✅" in log:
                        st.markdown(f'<div class="card success-card" style="padding:0.4rem; margin-bottom:0.2rem; font-size:0.8rem; border-left: 3px solid #56d364 !important; background-color: #132317 !important;">{escaped_log}</div>', unsafe_allow_html=True)
                    elif "⚠️" in log:
                        st.markdown(f'<div class="card conflict-card" style="padding:0.4rem; margin-bottom:0.2rem; font-size:0.8rem; border-left: 3px solid #ff7b72 !important; background-color: #211517 !important;">{escaped_log}</div>', unsafe_allow_html=True)
                    else:
                        st.markdown(f'<div class="card log-card" style="padding:0.4rem; margin-bottom:0.2rem; font-size:0.8rem;">{escaped_log}</div>', unsafe_allow_html=True)
                        
            # Conflicts detail list
            if client.conflicts:
                st.markdown("#### 🚨 Çakışma Detayları:")
                for conf in client.conflicts:
                    st.markdown(f'<div class="card conflict-card" style="padding:0.4rem; margin-bottom:0.2rem; font-size:0.8rem;">💥 <strong>{html.escape(conf["target"])}</strong> ({html.escape(conf["type"])}):<br>{html.escape(conf["description"])}</div>', unsafe_allow_html=True)
