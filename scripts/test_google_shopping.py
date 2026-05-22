"""Probe Google Shopping HTML for product cards."""
import asyncio
import re
from urllib.parse import quote_plus

from playwright.async_api import async_playwright


async def main():
    query = "The Derma Co sunscreen SPF 50"
    urls = [
        f"https://www.google.com/search?q={quote_plus(query)}&tbm=shop&hl=en&gl=in",
        f"https://www.google.co.in/search?q={quote_plus(query + ' buy online')}&hl=en",
        f"https://www.bing.com/shop?q={quote_plus(query)}",
    ]
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True, args=["--disable-http2"])
        for test_url in urls:
            page = await browser.new_page()
            await page.goto(test_url, wait_until="domcontentloaded", timeout=60000)
            await page.wait_for_timeout(4000)
            html = await page.content()
            print("URL", test_url[:60], "len", len(html))
            for pat in ["Derma Co", "Flipkart", "Amazon", "Nykaa", "Meesho", "flipkart.com", "amazon.in"]:
                print(" ", pat, html.count(pat))
            await page.close()
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
