from curl_cffi import requests
from urllib.parse import quote_plus, unquote
import re

PLATFORMS = ("flipkart.com", "amazon.in", "nykaa.com", "meesho.com", "jiomart.com", "tatacliq.com")


def web_discover(query: str, limit: int = 12):
    r = requests.get(
        "https://html.duckduckgo.com/html/?q=" + quote_plus(query),
        impersonate="chrome120",
        timeout=30,
    )
    links = [unquote(m) for m in re.findall(r"uddg=([^&\"]+)", r.text)]
    results = []
    seen = set()
    for href in links:
        if not any(p in href for p in PLATFORMS):
            continue
        if "/p/" not in href and "/dp/" not in href and "/p-" not in href:
            continue
        if href in seen:
            continue
        seen.add(href)
        # title from snippet near link in HTML — simplified: slug from URL
        title = href.split("/")[-1].split("?")[0].replace("-", " ")[:80]
        platform = next((p.split(".")[0] for p in PLATFORMS if p in href), "unknown")
        results.append({"platform": platform, "url": href, "title": title})
        if len(results) >= limit:
            break
    return results


if __name__ == "__main__":
    items = web_discover("The Derma Co hyaluronic sunscreen SPF 50")
    print(len(items))
    for x in items:
        print(x)
