import json
from curl_cffi import requests

session = requests.Session(impersonate="chrome120")
session.get("https://www.nykaa.com/", timeout=30)

slug = "the-derma-co-1percent-hyaluronic-sunscreen-aqua-gel-spf-50"
pid = "19428950"

endpoints = [
    f"https://www.nykaa.com/app-api/index.php/products/details?product_id={pid}",
    f"https://www.nykaa.com/app-api/index.php/products/details?slug={slug}",
    f"https://www.nykaa.com/app-api/index.php/products/details?url={slug}",
    f"https://www.nykaa.com/gateway-api/products/details/{pid}",
    f"https://www.nykaa.com/gateway-api/products/details?slug={slug}",
    "https://www.nykaa.com/gateway-api/aggregator/products/detail",
]

for u in endpoints[:5]:
    r = session.get(u, timeout=15)
    print("GET", u.split("nykaa.com")[-1][:70], r.status_code, r.text[:180])

body = {"productId": pid, "slug": slug}
r = session.post(
    "https://www.nykaa.com/gateway-api/aggregator/products/detail",
    json=body,
    timeout=15,
)
print("POST detail", r.status_code, r.text[:400])

# Auto-suggest search
r = session.get(
    "https://www.nykaa.com/app-api/index.php/auto_suggest/auto_suggest",
    params={"q": "derma co hyaluronic sunscreen"},
    timeout=15,
)
print("autosuggest", r.status_code, r.text[:500])
