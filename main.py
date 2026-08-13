import os
import re
import json
import time
import datetime
import subprocess
import requests
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
from bs4 import BeautifulSoup

# Configurations
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE_PATH = os.path.join(SCRIPT_DIR, "news_data.json")

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
HEADERS = { "User-Agent": USER_AGENT }

# Logging helper (outputs to GitHub Actions console log)
def write_log(message: str):
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] {message}")

# Send email notification via Gmail SMTP using Environment Variables (GitHub Secrets)
def send_email_notification(subject: str, body_text: str):
    sender = os.environ.get("GMAIL_SENDER")
    password = os.environ.get("GMAIL_PASSWORD")
    receiver = os.environ.get("GMAIL_RECEIVER")
    
    if not sender or not password or not receiver:
        write_log("WARNING: Gmail credentials not found in environment variables. Skipping email notification.")
        return
        
    write_log(f"Sending email notification to {receiver}...")
    
    msg = MIMEMultipart() if False else None # Avoid unresolved MIMEMultipart if not imported properly
    # Correct import-less email MIME generation
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart
    import smtplib
    
    msg = MIMEMultipart()
    msg['From'] = sender
    msg['To'] = receiver
    msg['Subject'] = subject
    msg.attach(MIMEText(body_text, 'plain', 'utf-8'))
    
    try:
        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(sender, password)
        server.sendmail(sender, receiver, msg.as_string())
        server.quit()
        write_log("Email notification sent successfully!")
    except Exception as e:
        write_log(f"ERROR: Failed to send email notification: {e}")

# Format email subject and body for a news object
def format_email_body(news: dict) -> tuple[str, str]:
    try:
        date_obj = datetime.datetime.fromisoformat(news['date'])
        formatted_date = date_obj.strftime("%Y年%m月%d日 %H時%M分")
    except Exception:
        formatted_date = news['date']
        
    subject = f"【株探速報】{news['title']}"
    
    body = f"=========================================\n"
    body += f" 株探ニュース速報自動配信\n"
    body += f"=========================================\n\n"
    body += f"■ タイトル: {news['title']}\n"
    body += f"■ 配信時間: {formatted_date}\n"
    body += f"■ 元記事リンク: {news['url']}\n\n"
    
    if news.get("lead_text"):
        body += "-----------------------------------------\n"
        body += "【記事前書き (引用)】\n"
        body += f"{news['lead_text']}\n"
        body += "-----------------------------------------\n\n"
        
    body += "★ 抽出注目銘柄リスト ★\n"
    body += "-----------------------------------------\n"
    
    for stock in news.get("stocks", []):
        stars = stock.get("stars", "")
        code = stock.get("code", "")
        name = stock.get("name", "")
        market = f" [{stock['market']}]" if stock.get("market") else ""
        category = stock.get("category", "")
        content = stock.get("content", "")
        
        body += f"▼ {stars}{name} <{code}>{market}\n"
        if category:
            body += f"  [材料区分]: {category}\n"
        body += f"  [材料本文]: {content}\n"
        body += f"  [株探個別ページ]: https://kabutan.jp/stock/?code={code}\n"
        body += "-----------------------------------------\n"
        
    body += "\n※このメールはGitHub Actionsによる自動巡回システムより送信されました。\n"
    return subject, body

# Clean and normalize text extracted from HTML
def clean_text(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r'<[^>]+>', '', text)
    text = text.replace("&nbsp;", " ").replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
    return text.strip()

# Extract article inner HTML safely using the outer article tag structure
def get_article_body(soup: BeautifulSoup, type_class: str) -> str:
    article = soup.find("article")
    if not article:
        return ""
    
    target_div = article.find(class_=type_class)
    if not target_div:
        return ""
    
    return str(target_div)

# Parse Morning News ("今朝の注目ニュース！")
def parse_morning_news(html_content: str, url: str) -> dict:
    soup = BeautifulSoup(html_content, "html.parser")
    
    time_tag = soup.find("time", class_="s_news_date")
    date_str = time_tag["datetime"] if time_tag and time_tag.has_attr("datetime") else datetime.datetime.now().isoformat()
    
    h1_tag = soup.find("h1")
    title = clean_text(h1_tag.text) if h1_tag else "今朝の注目ニュース！"
    
    body_html = get_article_body(soup, "body")
    if not body_html:
        return None
        
    raw_lines = re.split(r'<br\s*/?>|\n', body_html)
    
    stocks = []
    lead_lines = []
    current_category = "その他"
    current_stock = None
    collecting_lead = True
    
    pattern_category = re.compile(r'【(.*?)】')
    pattern_stock = re.compile(r'^([★]+)\s*(.*?)\s*<(\d{4})>\s*\[(.*?)\]')
    
    for raw_line in raw_lines:
        line = clean_text(raw_line)
        if not line:
            continue
            
        category_match = pattern_category.search(line)
        if category_match:
            collecting_lead = False
            current_category = category_match.group(1).strip()
            if current_stock and current_stock.get("stars"):
                stocks.append(current_stock)
            current_stock = None
            continue
            
        stock_match = pattern_stock.search(line)
        if stock_match:
            collecting_lead = False
            if current_stock and current_stock.get("stars"):
                stocks.append(current_stock)
                
            current_stock = {
                "code": stock_match.group(3),
                "name": stock_match.group(2).strip(),
                "market": stock_match.group(4).strip(),
                "stars": stock_match.group(1),
                "category": current_category,
                "content": ""
            }
        elif current_stock:
            if not current_stock["content"]:
                current_stock["content"] = line
            else:
                current_stock["content"] += " " + line
        elif collecting_lead:
            lead_lines.append(line)
                
    if current_stock and current_stock.get("stars"):
        stocks.append(current_stock)
        
    lead_text = "\n".join(lead_lines)
        
    news_id = "morning_" + str(int(time.time()))
    id_match = re.search(r'b=(n\d+)', url)
    if id_match:
        news_id = id_match.group(1)
        
    return {
        "id": news_id,
        "title": title,
        "url": url,
        "date": date_str,
        "type": "morning",
        "lead_text": lead_text,
        "stocks": stocks
    }

# Parse Digest News ("話題株ダイジェスト")
def parse_digest_news(html_content: str, url: str) -> dict:
    soup = BeautifulSoup(html_content, "html.parser")
    
    time_tag = soup.find("time", class_="s_news_date")
    date_str = time_tag["datetime"] if time_tag and time_tag.has_attr("datetime") else datetime.datetime.now().isoformat()
    
    h1_tag = soup.find("h1")
    title = clean_text(h1_tag.text) if h1_tag else "今週の【話題株ダイジェスト】"
    
    body_html = get_article_body(soup, "mono")
    if not body_html:
        return None
        
    raw_lines = re.split(r'<br\s*/?>|\n', body_html)
    
    stocks = []
    lead_lines = []
    current_category = "話題株"
    collecting_lead = True
    
    pattern_category_half = re.compile(r'^\s*\(([^)]+)\)\s*(.*?)$')
    pattern_category_full = re.compile(r'^\s*（([^）]+)）\s*(.*?)$')
    pattern_stock = re.compile(r'^\s*・\s*<(\d{4})>\s*(.*?)\s*─+\s*(.*)$')
    
    for raw_line in raw_lines:
        line = clean_text(raw_line)
        if not line:
            continue
            
        cat_match = pattern_category_half.search(line) or pattern_category_full.search(line)
        if cat_match:
            collecting_lead = False
            current_category = cat_match.group(2).strip()
            continue
            
        stock_match = pattern_stock.search(line)
        if stock_match:
            collecting_lead = False
            stocks.append({
                "code": stock_match.group(1),
                "name": stock_match.group(2).strip(),
                "market": "",
                "stars": "",
                "category": current_category,
                "content": stock_match.group(3).strip()
            })
        elif collecting_lead:
            lead_lines.append(line)
            
    lead_text = "\n".join(lead_lines)
            
    news_id = "digest_" + str(int(time.time()))
    id_match = re.search(r'b=(n\d+)', url)
    if id_match:
        news_id = id_match.group(1)
        
    return {
        "id": news_id,
        "title": title,
        "url": url,
        "date": date_str,
        "type": "digest",
        "lead_text": lead_text,
        "stocks": stocks
    }

# Read database file safely
def read_data_store() -> dict:
    if os.path.exists(DATA_FILE_PATH):
        try:
            with open(DATA_FILE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            write_log(f"Failed to read data store: {e}")
    return {
        "last_updated": "",
        "news_list": []
    }

# Write database file safely
def write_data_store(data: dict):
    try:
        data["last_updated"] = datetime.datetime.now().isoformat()
        with open(DATA_FILE_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        write_log("Updated data store JSON file successfully.")
    except Exception as e:
        write_log(f"Failed to write data store: {e}")

# Crawl index page and parse new target articles
def check_new_articles():
    write_log("Scanning Kabutan Market News index...")
    index_url = "https://kabutan.jp/news/marketnews/"
    
    try:
        response = requests.get(index_url, headers=HEADERS, timeout=15, verify=False)
        if response.status_code != 200:
            write_log(f"Failed to fetch market news index (status code: {response.status_code})")
            return
    except Exception as e:
        write_log(f"Failed to fetch market news index: {e}")
        return
        
    db = read_data_store()
    existing_ids = {news["id"] for news in db["news_list"]} if db.get("news_list") else set()
    
    soup = BeautifulSoup(response.content, "html.parser")
    news_links = soup.find_all("a", href=re.compile(r'/news/marketnews/\??&?b=n\d{12}'))
    
    found_new = False
    k_chumoku = "今朝の注目ニュース"
    k_wadaikabu = "話題株ダイジェスト"
    
    for link in news_links:
        href = link["href"]
        title = clean_text(link.text)
        
        id_match = re.search(r'b=(n\d{12})', href)
        if not id_match:
            continue
        news_id = id_match.group(1)
        
        is_target = False
        article_type = ""
        
        if k_chumoku in title:
            is_target = True
            article_type = "morning"
        elif k_wadaikabu in title:
            is_target = True
            article_type = "digest"
            
        if is_target and news_id not in existing_ids:
            write_log(f"New target article found: ID={news_id}, Title={title}")
            detail_url = f"https://kabutan.jp/news/marketnews/?b={news_id}"
            
            try:
                detail_resp = requests.get(detail_url, headers=HEADERS, timeout=15, verify=False)
                if detail_resp.status_code == 200:
                    news_object = None
                    if article_type == "morning":
                        news_object = parse_morning_news(detail_resp.text, detail_url)
                    elif article_type == "digest":
                        news_object = parse_digest_news(detail_resp.text, detail_url)
                        
                    if news_object and news_object.get("stocks"):
                        db["news_list"].insert(0, news_object)
                        found_new = True
                        write_log(f"Successfully aggregated article: {title}")
                        
                        # Gmail Push Notification (directly inline during Actions runs)
                        subject, email_body = format_email_body(news_object)
                        send_email_notification(subject, email_body)
                    else:
                        write_log("Parsing detailed article returned no stocks or failed.")
            except Exception as e:
                write_log(f"Error fetching/parsing detailed article {news_id}: {e}")
                
    if found_new:
        write_data_store(db)
    else:
        write_log("No new target articles found on this check.")

if __name__ == "__main__":
    write_log("Starting single-run check for new articles...")
    check_new_articles()
