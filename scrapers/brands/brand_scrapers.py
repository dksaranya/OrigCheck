from scrapers.brands.base_brand_scraper import BaseBrandScraper
from origcheck.types import ProductListing


class PumaScraper(BaseBrandScraper):
    product_card_selector = ".product-tile, [data-product-id]"
    product_name_selector = "h1.product-name, .pdp-product-name"


class AdidasScraper(BaseBrandScraper):
    product_card_selector = ".product-tile, .grid-item"
    product_name_selector = "h1, .product-name"


class NikeScraper(BaseBrandScraper):
    product_card_selector = ".product-card, figure[data-testid]"
    product_name_selector = "h1#pdp_product_title, h1"


class ReebokScraper(BaseBrandScraper):
    product_card_selector = ".product-tile"
    product_name_selector = "h1.product-name"


class LorealScraper(BaseBrandScraper):
    product_card_selector = ".product-item, .product"
    product_name_selector = "h1.page-title"
    ingredients_selector = ".ingredients-list, .product-ingredients"


class NeutrogenaScraper(BaseBrandScraper):
    product_card_selector = ".product-card, .product"
    product_name_selector = "h1.product-title"
    ingredients_selector = ".ingredients, .active-ingredients"


class MamaearthScraper(BaseBrandScraper):
    product_card_selector = ".product-card, [class*='ProductCard']"
    product_name_selector = "h1"
    ingredients_selector = "[data-section='ingredients'], .ingredients"


class TheOrdinaryScraper(BaseBrandScraper):
    product_card_selector = ".product-item"
    product_name_selector = "h1.page-title"
    ingredients_selector = ".ingredients, #ingredients"


class LakmeScraper(BaseBrandScraper):
    product_card_selector = ".product-card"
    product_name_selector = "h1.product-title"


class BoatScraper(BaseBrandScraper):
    product_card_selector = ".product-card, .grid__item"
    product_name_selector = "h1.product__title"


class NoiseScraper(BaseBrandScraper):
    product_card_selector = ".product-card"
    product_name_selector = "h1.product-title"


class WildcraftScraper(BaseBrandScraper):
    product_card_selector = ".product-item"
    product_name_selector = "h1.product-name"


class WoodlandScraper(BaseBrandScraper):
    product_card_selector = ".product-tile"
    product_name_selector = "h1.pdp-product-name"


class DermaCoScraper(BaseBrandScraper):
    """The Derma Co — Shopify store with HTTP search + product.js API."""

    product_card_selector = "a[href*='/products/']"
    product_name_selector = "h1, .product__title"
    product_price_selector = ".price, .product__price, [class*='price']"

    async def search(self, query: str, limit: int = 10) -> list[ProductListing]:
        import asyncio
        from scrapers.brand_http import search_shopify_store

        try:
            results = await asyncio.to_thread(
                search_shopify_store,
                self.base_url,
                query,
                self.brand_name,
                self.platform_id,
                self.category,
                limit,
            )
            if results:
                return results
        except Exception:
            pass
        return await super().search(query, limit)

    async def scrape_product(
        self, url: str, match_listing: ProductListing | None = None
    ) -> ProductListing | None:
        import asyncio
        from scrapers.brand_http import fetch_shopify_product

        try:
            listing = await asyncio.to_thread(
                fetch_shopify_product,
                url,
                self.brand_name,
                self.platform_id,
                self.category,
                match_listing,
            )
            if listing and listing.name:
                listing.metadata["is_brand_official"] = True
                return listing
        except Exception:
            pass
        try:
            listing = await super().scrape_product(url)
            if listing:
                listing.metadata["is_brand_official"] = True
            return listing
        except Exception:
            return None
