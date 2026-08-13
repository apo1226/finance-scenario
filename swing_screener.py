import os
import json
import time
import datetime
import pandas as pd
import numpy as np
import requests
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
from bs4 import BeautifulSoup

# Paths
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE_PATH = os.path.join(SCRIPT_DIR, "news_data.json")
CONFIG_FILE_PATH = os.path.join(SCRIPT_DIR, "config.json")

# Calculate RSI(14)
def calculate_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.where(delta > 0, 0)
    loss = -delta.where(delta < 0, 0)
    
    avg_gain = gain.ewm(alpha=1/period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/period, adjust=False).mean()
    
    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    return rsi

# Calculate ATR(20)
def calculate_atr(df: pd.DataFrame, period: int = 20) -> pd.Series:
    high = df['High']
    low = df['Low']
    close_prev = df['Close'].shift(1)
    
    tr1 = high - low
    tr2 = (high - close_prev).abs()
    tr3 = (low - close_prev).abs()
    
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.rolling(window=period).mean()
    return atr

# Load monitored stock codes from news_data.json
def get_monitored_stock_codes(days_back: int = 5) -> list:
    if not os.path.exists(DATA_FILE_PATH):
        print(f"Database news_data.json not found at {DATA_FILE_PATH}")
        return []
        
    with open(DATA_FILE_PATH, "r", encoding="utf-8") as f:
        db = json.load(f)
        
    codes = set()
    now = datetime.datetime.now()
    
    print(f"Filtering news articles within past {days_back} days...")
    for news in db.get("news_list", []):
        try:
            news_date = datetime.datetime.fromisoformat(news["date"])
            if (now - news_date).days > days_back:
                continue
        except Exception:
            pass
            
        for stock in news.get("stocks", []):
            code = stock.get("code")
            if code:
                codes.add(code)
                
    return list(codes)

# Fetch historical daily quotes directly from Kabutan HTML (Highly robust & bypassing Yahoo/Stooq rate limits)
def fetch_kabutan_historical_data(code: str) -> pd.DataFrame:
    all_rows = []
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    
    # 1. Today's price (stock_kabuka0)
    url_p1 = f"https://kabutan.jp/stock/kabuka?code={code}&page=1"
    try:
        response = requests.get(url_p1, headers=headers, verify=False, timeout=10)
        response.encoding = "utf-8"
        soup = BeautifulSoup(response.text, "html.parser")
        
        today_table = soup.find("table", class_="stock_kabuka0")
        if today_table:
            rows = today_table.find_all("tr")[1:]
            for row in rows:
                cells = [c.get_text(strip=True) for c in row.find_all(["td", "th"])]
                if len(cells) >= 8:
                    date_str = cells[0]
                    open_str = cells[1].replace(",", "")
                    high_str = cells[2].replace(",", "")
                    low_str = cells[3].replace(",", "")
                    close_str = cells[4].replace(",", "")
                    vol_str = cells[7].replace(",", "")
                    
                    if open_str and open_str != "-" and vol_str != "-":
                        parts = date_str.split("/")
                        year = "20" + parts[0] if len(parts[0]) == 2 else parts[0]
                        all_rows.append({
                            "Date": f"{year}-{parts[1]}-{parts[2]}",
                            "Open": float(open_str),
                            "High": float(high_str),
                            "Low": float(low_str),
                            "Close": float(close_str),
                            "Volume": float(vol_str)
                        })
    except Exception as e:
        print(f"[{code}] Error fetching today price from Kabutan: {e}")

    # 2. Historical prices (stock_kabuka_dwm) - fetch 3 pages (approx. 90 days)
    for page in [1, 2, 3]:
        url = f"https://kabutan.jp/stock/kabuka?code={code}&page={page}"
        try:
            response = requests.get(url, headers=headers, verify=False, timeout=10)
            response.encoding = "utf-8"
            soup = BeautifulSoup(response.text, "html.parser")
            
            hist_table = soup.find("table", class_="stock_kabuka_dwm")
            if not hist_table:
                break
                
            rows = hist_table.find_all("tr")[1:]
            for row in rows:
                cells = [c.get_text(strip=True) for c in row.find_all(["td", "th"])]
                if len(cells) < 8:
                    continue
                date_str = cells[0]
                open_str = cells[1].replace(",", "")
                high_str = cells[2].replace(",", "")
                low_str = cells[3].replace(",", "")
                close_str = cells[4].replace(",", "")
                vol_str = cells[7].replace(",", "")
                
                if not open_str or open_str == "-" or vol_str == "-":
                    continue
                    
                try:
                    parts = date_str.split("/")
                    year = "20" + parts[0] if len(parts[0]) == 2 else parts[0]
                    all_rows.append({
                        "Date": f"{year}-{parts[1]}-{parts[2]}",
                        "Open": float(open_str),
                        "High": float(high_str),
                        "Low": float(low_str),
                        "Close": float(close_str),
                        "Volume": float(vol_str)
                    })
                except Exception:
                    continue
            # Short sleep to prevent heavy traffic
            time.sleep(0.3)
        except Exception as e:
            print(f"[{code}] Error page {page} from Kabutan: {e}")
            break
            
    if not all_rows:
        return pd.DataFrame()
        
    df = pd.DataFrame(all_rows)
    df = df.drop_duplicates(subset=["Date"])
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')
    df = df.sort_index(ascending=True)
    return df

# Analyze single stock dataframe
def analyze_stock_data(code: str, df: pd.DataFrame, risk_allowance: float = 10000) -> dict:
    if df.empty or len(df) < 26:
        return None
        
    try:
        df = df.copy()
        
        # Calculate SMAs
        df['SMA5'] = df['Close'].rolling(window=5).mean()
        df['SMA25'] = df['Close'].rolling(window=25).mean()
        df['SMA75'] = df['Close'].rolling(window=75).mean()
        
        # Calculate technical indicators
        df['RSI14'] = calculate_rsi(df['Close'], 14)
        df['ATR20'] = calculate_atr(df, 20)
        
        today = df.iloc[-1]
        yesterday = df.iloc[-2]
        
        close_val = float(today['Close'])
        open_val = float(today['Open'])
        high_val = float(today['High'])
        low_val = float(today['Low'])
        
        # 25 SMA Deviation
        sma25_val = float(today['SMA25'])
        deviation = ((close_val - sma25_val) / sma25_val) * 100
        
        # Relative Volume
        vol_25_avg = df['Volume'].iloc[-26:-1].mean()
        today_vol = float(today['Volume'])
        relative_vol = today_vol / vol_25_avg if vol_25_avg > 0 else 0
        
        # Gap Analysis
        gap_opened = low_val > float(yesterday['High'])
        gap_held = close_val > float(yesterday['High'])
        breakaway_gap = gap_opened and gap_held
        
        # Perfect Order
        perfect_order = float(today['SMA25']) > float(today['SMA75'])
        
        # Fibonacci Retracement from 60-day range
        recent_60 = df.iloc[-60:]
        recent_low = float(recent_60['Low'].min())
        recent_high = float(recent_60['High'].max())
        fibo_range = recent_high - recent_low
        fibo_382 = recent_high - (fibo_range * 0.382)
        fibo_500 = recent_high - (fibo_range * 0.500)
        
        # Position Sizing
        atr_val = float(today['ATR20'])
        suggested_shares = 0
        if not np.isnan(atr_val) and atr_val > 0:
            suggested_shares = int(np.floor(risk_allowance / (atr_val * 100)) * 100)
            suggested_shares = max(suggested_shares, 100)
            
        near_sma25 = abs(close_val - sma25_val) / sma25_val <= 0.02
        is_bullish_reversal = close_val > open_val
        
        is_breakout_candidate = relative_vol >= 1.5 and today_vol >= 100000
        
        return {
            "code": code,
            "close": close_val,
            "sma25": sma25_val,
            "deviation_25": deviation,
            "rsi14": float(today['RSI14']),
            "atr20": atr_val,
            "volume": today_vol,
            "vol_ratio": relative_vol,
            "breakaway_gap": breakaway_gap,
            "perfect_order": perfect_order,
            "fibo_382": fibo_382,
            "fibo_500": fibo_500,
            "suggested_shares": suggested_shares,
            "near_sma25": near_sma25,
            "reversal_candle": is_bullish_reversal,
            "is_breakout_candidate": is_breakout_candidate
        }
    except Exception as e:
        print(f"  [ERROR] Failed to compute metrics for stock {code}: {e}")
        return None

# Send email notification using Gmail settings in config.json
def send_email_notification(subject: str, body_text: str):
    if not os.path.exists(CONFIG_FILE_PATH):
        print("config.json not found. Skipping email notification.")
        return
        
    with open(CONFIG_FILE_PATH, "r", encoding="utf-8") as f:
        config = json.load(f)
        
    gmail_settings = config.get("gmail_settings", {})
    if not gmail_settings.get("enabled", False):
        print("Gmail notification is disabled in config.json. Skipping.")
        return
        
    sender = gmail_settings.get("sender_email")
    password = gmail_settings.get("sender_app_password")
    receiver = gmail_settings.get("receiver_email")
    
    if not sender or not password or not receiver:
        print("Gmail configuration is incomplete. Skipping.")
        return
        
    print(f"Sending email notification to {receiver}...")
    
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
        print("Email notification sent successfully!")
    except Exception as e:
        print(f"ERROR: Failed to send email: {e}")

def main():
    print("=========================================")
    print("  Swing Trading Strategy Screener (Beta)")
    print("=========================================")
    
    # 1. Fetch preselected stock codes from news_data.json
    codes = get_monitored_stock_codes(days_back=5)
    codes = [c for c in codes if c.isdigit()]
    print(f"Found {len(codes)} stocks to evaluate in database: {codes}")
    
    if not codes:
        print("No stock codes found to analyze. Exiting.")
        return
        
    # FOR TEST PURPOSE: Select up to 10 stocks to limit time/rate
    test_codes = codes[:10]
    print(f"Selecting {len(test_codes)} stocks for test-run analysis: {test_codes}")
    
    candidates = []
    
    # 2. Pull data directly from Kabutan and analyze
    for code in test_codes:
        print(f"[{code}] Fetching data from Kabutan...")
        df = fetch_kabutan_historical_data(code)
        
        if not df.empty:
            result = analyze_stock_data(code, df)
            if result:
                candidates.append(result)
        # short sleep between stocks
        time.sleep(0.5)
            
    # 3. Format email body
    print("\n\n" + "="*50)
    print("            SCREENING REPORT")
    print("="*50)
    
    email_body = "=========================================\n"
    email_body += "  スイングトレード・スクリーニング速報 (テスト版)\n"
    email_body += "=========================================\n"
    email_body += f"実行時間: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
    email_body += f"テスト分析銘柄数: {len(candidates)}銘柄\n\n"
    
    for c in candidates:
        # Formulate badges / signals
        badges = []
        if c['perfect_order']: badges.append("トレンド順張り")
        if c['breakaway_gap']: badges.append("Breakaway Gap(窓開け)")
        if c['near_sma25']: badges.append("25日線接近")
        if c['reversal_candle']: badges.append("反発陽線")
        if c['is_breakout_candidate']: badges.append("出来高急増ブレイク")
        
        badge_text = f" [シグナル: {', '.join(badges)}]" if badges else " [特になし]"
        
        # Test mode: Always include all analyzed stocks in email report so the user sees results!
        line1 = f"■ 銘柄コード: {c['code']}.T{badge_text}\n"
        line2 = f"  - 終値: {c['close']:.1f}円 (25日線: {c['sma25']:.1f}円, 乖離率: {c['deviation_25']:.2f}%)\n"
        line3 = f"  - 出来高比 (25日平均比): {c['vol_ratio']:.2f}倍 (当日出来高: {c['volume']:,.0f})\n"
        line4 = f"  - RSI(14): {c['rsi14']:.2f} | ATR(20): {c['atr20']:.1f}円\n"
        line5 = f"  - 推奨購入株数 (許容リスク1万円): {c['suggested_shares']:,}株\n"
        line6 = f"  - 押し目買い目処 (Fib 38.2%): {c['fibo_382']:.1f}円 | (Fib 50.0%): {c['fibo_500']:.1f}円\n"
        
        block = line1 + line2 + line3 + line4 + line5 + line6 + "\n"
        
        # Output to console
        print(block, end="")
        email_body += block
        
    subject = f"【スイングテスト】本日({datetime.date.today().strftime('%m/%d')})の分析銘柄リスト (抽出 {len(candidates)}件)"
    send_email_notification(subject, email_body)
            
if __name__ == "__main__":
    main()
