import re
import json
from scrapers.http_fetcher import fetch_html
from scrapers.http_product import fetch_product_page
from pipeline.product_variant import enrich_listing_pack_size

url = "https://www.flipkart.com/derma-co-sunscreen-spf-50-pa-1-hyaluronic-hydrating-gel-dry-sensitive-skin/p/itm57f8764d8a226"
s, html = fetch_html(url, referer="https://www.flipkart.com/")
print("status", s, len(html or ""))

# Shopify official variants
from scrapers.brand_http import _session
r = _session().get("https://thedermaco.com/products/1-hyaluronic-sunscreen-aqua-gel-with-spf-50-pa-80g.js")
if r.status_code == 200:
    data = r.json()
    print("variants:")
    for v in data.get("variants", []):
        print(" ", v.get("title"), v.get("option1"), v.get("price"))

    for m in re.finditer(r'"key"\s*:\s*"([^"]+)"\s*,\s*"value"\s*:\s*"([^"]+)"', html):
        k, v = m.group(1), m.group(2)
        if any(x in k.lower() for x in ("pack", "quantity", "weight", "volume", "size")):
            print("spec", k, "=>", v)

p = fetch_product_page(url, "flipkart", "beauty")
if p:
    print("name", p.name[:100])
    print("price", p.price)
    enrich_listing_pack_size(p, url)
    print("pack", p.metadata.get("pack_size"), p.metadata.get("pack_size_source"))
