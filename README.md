# 🧬 AstroMerge: Multi-Agent AST & Semantic Git Conflict Resolver

AstroMerge, satır bazlı klasik Git birleştirme araçlarının aksine, kod tabanlarını yapısal düzeyde (Abstract Syntax Tree - AST) analiz ederek çakışmaları akıllıca ve semantik olarak çözen, tam proje tabanlı bir birleştirme (merge) simülatörü ve GitHub eşzamanlama motorudur.

---

## 🌟 Öne Çıkan Özellikler

1. **Soyut Sözdizimi Ağacı (AST) Tabanlı Birleştirme:**
   * Python kodlarını AST ağacına ayırarak fonksiyon, sınıf ve metot seviyesinde birleştirir.
   * Aynı dosyada farklı fonksiyonlar üzerinde yapılan düzenlemeleri çakışmasız otomatik birleştirir.

2. **Semantik Referans Yeniden Adlandırma (Semantic Reference Renaming):**
   * Eğer bir şube (branch) bir fonksiyonun adını değiştirirse (`calculate_price` -> `get_total_cost`) ve diğer şube bu fonksiyonu çağırıp gövdesini güncellerse, AstroMerge çağrı yapılan tüm noktaları otomatik olarak yeni fonksiyon ismiyle yeniden refaktör eder.

3. **Çoklu Dosya Formatı Desteği (Multi-Format Semantic Engine):**
   * **JSON Birleştirici:** JSON dosyalarını rekürsif veri sözlüğü olarak yapısal birleştirir. Geçerli JSON sözdizimini (syntax) korur.
   * **SQL Şema Birleştirici:** SQL DDL şemalarını (`CREATE TABLE`) kolon seviyesinde sentezler. Bir şube kolon eklerken diğeri kolon tipini güncellediyse bunları mantıksal birleştirir.
   * **Düz Metin Fallback:** Yapısal analizi desteklenmeyen diğer dosyalar için satır hizalamalı `difflib` birleştirmesi uygular.

4. **Yapay Zeka Destekli Çakışma Çözücü (AI Agent Solver):**
   * Aynı fonksiyonda yapılan karmaşık ve mantıksal çakışmaları, Gemini API entegrasyonu sayesinde kıdemli bir yazılım mimarı gibi analiz ederek iki mantığı harmanlar ve birleştirir.

5. **Uçtan Uca GitHub Entegrasyonu:**
   * Doğrudan GitHub API'si üzerinden bir deponun iki dalını (branch) okur, ortak atayı (merge-base) bulur, çakışan dosyaları semantik olarak birleştirir ve çift ebeveynli (Merge Commit) gerçek bir Git commit'i olarak `resolved-semantic-merge` adında yeni bir şubeye pushlar.

6. **Güvenlik Sertleştirme (Security Hardening):**
   * **XSS Koruması:** Arayüze basılan tüm kullanıcı logları ve çakışma detayları `html.escape` filtrelerinden geçirilerek script enjeksiyonları tamamen engellenmiştir.
   * **Girdi Validasyonu:** Depo ve şube isimleri API çağrılarına gönderilmeden önce katı Regex ifadeleriyle doğrulanarak Path Traversal (Dizin Geçişi) riskleri kapatılmıştır.

---

## 🛠️ Kurulum ve Çalıştırma

### Bağımlılıklar
AstroMerge, Python 3.8+ ve aşağıdaki kütüphanelere ihtiyaç duyar:
* `streamlit`
* `PyGithub`

### Başlatma Adımları

1. Proje dizinine gidin:
   ```cmd
   cd AstroMerge
   ```
2. Gerekli kütüphaneleri kurun:
   ```cmd
   pip install -r requirements.txt
   ```
3. Streamlit web arayüzünü başlatın:
   ```cmd
   python -m streamlit run app.py
   ```
4. Tarayıcınızda şu adresi açın:
   👉 **[http://localhost:8501](http://localhost:8501)**

---

## 🐙 Projeyi GitHub Reponuza Yükleme (Push)
Projenizi kendi GitHub hesabınıza yüklemek için klasör içindeki **`push_to_github.ps1`** PowerShell yardımcısını çalıştırabilir veya terminalinizde şu standart git komutlarını yürütebilirsiniz:

```bash
git init
git add .
git commit -m "initial commit: AstroMerge Semantic Conflict Resolver"
git branch -M main
git remote add origin https://github.com/<KULLANICI_ADINIZ>/<REPO_ADINIZ>.git
git push -u origin main
```
