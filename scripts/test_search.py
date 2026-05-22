import re
from urllib.parse import quote_plus, unquote
from bs4 import BeautifulSoup
from curl_cffi import requests

q = "derma co hyaluronic sunscreen spf 50"
url = f"https://www.flipkart.com/search?q={quote_plus(q)}"
r = requests.get(url, impersonate="chrome120", timeout=30)
print("status", r.status_code, len(r.text))
soup = BeautifulSoup(r.text, "html.parser")

# find product links
links = soup.select("a[href*='/p/']")
print("p links", len(links))
seen = set()
for a in links[:20]:
    href = a.get("href", "")
    title = a.get("title") or a.get_text(strip=True)
    if not title or len(title) < 10:
        continue
    if href in seen:
        continue
    seen.add(href)
    if "derma" in title.lower():
        print("MATCH", title[:80])
        # price near parent
        parent = a.find_parent("div")
        price_el = parent.select_one("._30jeq3, .Nx9bqj") if parent else None
        print("  price", price_el.get_text() if price_el else "?")

# Amazon with session warmup
session = requests.Session(impersonate="chrome120")
session.get("https://www.amazon.in/", timeout=20)
ar = session.get(f"https://www.amazon.in/s?k={quote_plus(q)}", timeout=30)
print("amazon", ar.status_code, len(ar.text))
soup2 = BeautifulSoup(ar.text, "html.parser")
for card in soup2.select("[data-asin]")[:10]:
    asin = card.get("data-asin", "")
    if not asin or len(asin) < 5:
        continue
    t = card.select_one("h2 span, .a-text-normal")
    if t and "derma" in t.get_text().lower():
        print("AMZ", t.get_text()[:80], asin)
