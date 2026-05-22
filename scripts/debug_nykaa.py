from scrapers.http_fetcher import fetch_html
import re

BASE = "https://www.nykaa.com/the-derma-co-1percent-hyaluronic-sunscreen-aqua-gel-spf-50/p/19428950"
urls = [
    BASE,
    BASE + "?ptype=product",
    BASE + "/",
]
for test_url in urls:
    s, h = fetch_html(test_url, "https://www.nykaa.com/")
    print("URL", test_url[-20:], "status", s, "len", len(h))
    for key in ["__NEXT_DATA__", "productData", "sellingPrice", "mrp", "699", "productPrice"]:
        print(" ", key, h.count(key))
    m = re.search(r'__NEXT_DATA__[^>]*>({.+?})</script>', h, re.S)
    if m:
        print("  NEXT_DATA len", len(m.group(1)))
        for pat in [r'"price"\s*:\s*(\d+)', r'"mrp"\s*:\s*(\d+)', r'"offerPrice"\s*:\s*(\d+)']:
            ms = re.findall(pat, m.group(1))
            if ms:
                print("  ", pat, ms[:5])
    print()

for pat in [
    r'"offerPrice"\s*:\s*(\d+)',
    r'"mrp"\s*:\s*(\d+)',
    r'"price"\s*:\s*(\d{2,5})',
    r'"discountedPrice"\s*:\s*(\d+)',
    r"offerPrice.{0,30}(\d{2,4})",
    r"699",
]:
    ms = re.findall(pat, h)
    print(repr(pat[:35]), ms[:5])

for m in re.finditer("699", h):
    ctx = h[max(0, m.start() - 60) : m.start() + 60]
    if "price" in ctx.lower() or "mrp" in ctx.lower() or "offer" in ctx.lower():
        print("699 ctx", repr(ctx))
        break

for pat in [
    r'"sellingPrice"\s*:\s*(\d+)',
    r'"discounted_price"\s*:\s*(\d+)',
    r'"final_price"\s*:\s*(\d+)',
    r'productPrice["\']?\s*[:=]\s*(\d+)',
    r'price["\']?\s*:\s*(\d{2,4})\s*[,}]',
]:
    ms = re.findall(pat, h, re.I)
    if ms:
        print(pat, ms[:5])
