import urllib.request
import re
import ssl

def fetch_html(url):
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
    }
    req = urllib.request.Request(url, headers=headers)
    context = ssl._create_unverified_context()
    try:
        with urllib.request.urlopen(req, context=context) as response:
            html = response.read().decode('utf-8', errors='ignore')
            return html
    except Exception as e:
        print(f"Error fetching {url}: {e}")
        return None

def analyze_page(url):
    print(f"Analyzing {url}...")
    html = fetch_html(url)
    if not html:
        return
    
    print("HTML Length:", len(html))
    
    title_match = re.search(r'<title>(.*?)</title>', html)
    if title_match:
        print("Title:", title_match.group(1))
        
    # 本文とおぼしき場所を正規表現で探す
    # 株探の個別記事の本文は <div id="koi_f_text"> などのクラスやIDで囲まれている
    body_match = re.search(r'<div\s+id="koi_f_text"[^>]*>(.*?)</div>', html, re.DOTALL)
    if not body_match:
        # id="kotoba" なども試す
        body_match = re.search(r'<div\s+id="kotoba"[^>]*>(.*?)</div>', html, re.DOTALL)
        
    if body_match:
        print("Found article body!")
        content = body_match.group(1)
        # タグを除去して表示
        clean_text = re.sub(r'<[^>]+>', '', content)
        # 余分な改行を整理
        lines = [line.strip() for line in clean_text.split('\n') if line.strip()]
        print("\n--- Body Content (First 30 lines) ---")
        for line in lines[:30]:
            print(line)
        print("-------------------------------------\n")
    else:
        print("Article body not found. Saving HTML first 2000 chars.")
        print(html[:2000])

analyze_page("https://kabutan.jp/news/marketnews/?b=n202608100022")
analyze_page("https://kabutan.jp/news/marketnews/?b=n202608080159")
