import re
from curl_cffi import requests

def test(url, label):
    r = requests.get(url, impersonate="chrome120", timeout=30)
    print(label, "status", r.status_code, "len", len(r.text))
    t = re.search(r'id="productTitle"[^>]*>\s*([^<]+)', r.text)
    if t:
        print("  amazon title:", t.group(1).strip()[:80])
    t2 = re.search(r"<title>([^<]+)</title>", r.text, re.I)
    if t2:
        print("  title tag:", t2.group(1)[:80])
    for pat in [r'"name"\s*:\s*"([^"]{20,100})"', r'"title"\s*:\s*"([^"]{20,100})"']:
        m = re.search(pat, r.text)
        if m and "banner" not in m.group(1).lower():
            print("  json name:", m.group(1)[:80])
            break

test("https://www.amazon.in/Neutrogena-Ultra-Sheer-Sunscreen-SPF/dp/B00E4MKKM8", "amazon")
test("https://www.flipkart.com/neutrogena-ultra-sheer-dry-touch-sunblock-spf-50/p/itm123", "flipkart")
test("https://www.nykaa.com/the-derma-co-1percent-hyaluronic-sunscreen-aqua-gel-spf-50/p/19428950", "nykaa")
