import re
from curl_cffi import requests
from urllib.parse import quote_plus
from bs4 import BeautifulSoup

q = "hyaluronic sunscreen spf 50"
r = requests.get(
    f"https://thedermaco.com/search?q={quote_plus(q)}",
    impersonate="chrome120",
    timeout=30,
)
html = r.text
soup = BeautifulSoup(html, "html.parser")
links = []
for a in soup.select("a[href*='/products/']"):
    href = a.get("href", "")
    title = a.get_text(strip=True) or a.get("title", "")
    if href and len(title) > 10:
        links.append((title[:60], href))
print("product links", len(links))
for t, h in links[:8]:
    print(t, h[:80])

# JSON product urls
for m in re.findall(r'"/products/([^"]+)"', html):
    if "sunscreen" in m or "hyaluronic" in m:
        print("slug", m[:80])
        break
