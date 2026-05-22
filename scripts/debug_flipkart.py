from curl_cffi import requests
from urllib.parse import quote_plus
import re

r = requests.get(
    "https://www.flipkart.com/search?q=" + quote_plus("derma co sunscreen"),
    impersonate="chrome120",
    timeout=30,
)
text = r.text
print("len", len(text))
for pat in [
    r'"finalPrice"\s*:\s*(\d+)',
    r'"price"\s*:\s*(\d+)',
    r'"sellingPrice"\s*:\s*(\d+)',
    r'class="_30jeq3"[^>]*>([^<]+)',
    r"&#8377;([\d,]+)",
    r"Nx9bqj",
    r"4b5DiR",
    r"price",
]:
    ms = re.findall(pat, text)
    print(pat[:40], len(ms), str(ms[:8])[:200])

for key in ["__INITIAL_STATE__", "__NEXT_DATA__", "searchResult", "productInfo"]:
    if key in text:
        print("found", key)

from bs4 import BeautifulSoup
import json

# Parse __INITIAL_STATE__
m = re.search(r"window\.__INITIAL_STATE__\s*=\s*(\{.+?\})\s*;\s*</script>", text, re.DOTALL)
if not m:
    m = re.search(r"__INITIAL_STATE__\s*=\s*(\{.+?\})\s*;", text, re.DOTALL)
if m:
    raw = m.group(1)
    print("INITIAL_STATE len", len(raw))
    try:
        data = json.loads(raw)
        # walk for productInfo / prices
        def walk(obj, depth=0):
            if depth > 8:
                return
            if isinstance(obj, dict):
                if "productInfo" in obj or "titles" in obj and "pricing" in obj:
                    print("KEYS", list(obj.keys())[:15])
                    if "pricing" in obj:
                        print("pricing", obj.get("pricing"))
                    if "titles" in obj:
                        print("title", obj.get("titles"))
                for k, v in list(obj.items())[:50]:
                    if k in ("productInfo", "pricing", "titles", "value", "finalPrice"):
                        print(k, str(v)[:200])
                    walk(v, depth + 1)
            elif isinstance(obj, list):
                for item in obj[:5]:
                    walk(item, depth + 1)
        walk(data)
    except json.JSONDecodeError as e:
        print("json err", e)
        print(raw[:500])
else:
    print("no INITIAL_STATE match")

# Find product URL + price pairs in embedded JSON
pairs = re.findall(
    r'"url"\s*:\s*"(/[^"]+/p/[^"]+)"[^}]{0,2000}?"pricing"\s*:\s*\{[^}]*"finalPrice"\s*:\s*\{[^}]*"value"\s*:\s*(\d+)',
    text,
)
print("url+price pairs", len(pairs), pairs[:3])

# alternate: title + url blocks
blocks = re.findall(
    r'\{"title"\s*:\s*"([^"]+)"\s*,\s*"url"\s*:\s*"([^"]+)"',
    text,
)
derma_blocks = [(t, u) for t, u in blocks if "derma" in t.lower()][:5]
print("derma blocks", derma_blocks)

# price near url in same object (looser)
pid = "SNRHF3DXGSA2N9ZZ"  # aqua gel from nykaa match
idx = text.find(pid)
print("pid idx", idx)
if idx > 0:
    chunk = text[max(0, idx - 500) : idx + 2000]
    with open("scripts/flipkart_chunk.txt", "w", encoding="utf-8") as f:
        f.write(chunk)
    print("wrote scripts/flipkart_chunk.txt", len(chunk))

# Search for fsp or selling price patterns with pid
for pat in [r'SNRHF3DXGSA2N9ZZ', r'"fsp"\s*:\s*(\d+)', r'"amount"\s*:\s*(\d{2,5})', r'"decimalValue"\s*:\s*"([\d.]+)"']:
    ms = re.findall(pat, text)
    print(pat, len(ms), str(ms[:5])[:150])





