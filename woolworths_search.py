#!/usr/bin/env python3
"""
Woolworths product search via API with cookie handshake.

Woolworths uses Akamai Bot Manager. A direct API call is rejected, but a
two-step approach works: first GET the SSR search page (which sets Akamai
cookies), then POST to the JSON API with those cookies — mimicking a real
browser session.

Usage:
    python3 woolworths_search.py "search term" [--limit N] [--json]

Examples:
    python3 woolworths_search.py "eggs"
    python3 woolworths_search.py "olive oil" --limit 5
    python3 woolworths_search.py "dijon mustard" --limit 3 --json
"""

import argparse
import http.cookiejar
import json
import sys
import urllib.parse
import urllib.request
import urllib.error


SEARCH_PAGE_URL = "https://www.woolworths.com.au/shop/search/products"
API_URL = "https://www.woolworths.com.au/apis/ui/Search/products"
IMAGE_BASE_URL = "https://cdn0.woolworths.media/content/wowproductimages/small"

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

HEADERS_HTML = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-AU,en;q=0.9",
}

HEADERS_API = {
    "User-Agent": USER_AGENT,
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-AU,en;q=0.9",
    "Content-Type": "application/json",
    "Origin": "https://www.woolworths.com.au",
}


def _make_opener() -> urllib.request.OpenerDirector:
    jar = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def search_woolworths(query: str, limit: int = 10) -> dict:
    """
    Search Woolworths for products matching `query`.

    Returns a dict with keys:
        keyword:     the search term echoed back
        total:       total number of matching products
        count:       number of products in this response
        products:    list of product dicts
    """
    opener = _make_opener()

    # Step 1: GET the search page to seed Akamai cookies.
    params = urllib.parse.urlencode({"searchTerm": query})
    page_url = f"{SEARCH_PAGE_URL}?{params}"
    page_req = urllib.request.Request(page_url, headers=HEADERS_HTML)

    try:
        with opener.open(page_req, timeout=20) as resp:
            resp.read()  # consume body so cookies are committed
    except urllib.error.HTTPError as e:
        return {"error": f"Page fetch HTTP {e.code}: {e.reason}", "products": []}
    except Exception as e:
        return {"error": f"Page fetch failed: {e}", "products": []}

    # Step 2: POST to the search API with the now-seeded cookies.
    referer = page_url
    api_headers = {**HEADERS_API, "Referer": referer}

    payload = json.dumps({
        "Filters": [],
        "IsSpecial": False,
        "Location": f"/shop/search/products?searchTerm={urllib.parse.quote(query)}",
        "PageNumber": 1,
        "PageSize": min(limit, 48),
        "SearchTerm": query,
        "SortType": "TraderRelevance",
    }).encode("utf-8")

    api_req = urllib.request.Request(API_URL, data=payload, headers=api_headers, method="POST")

    try:
        with opener.open(api_req, timeout=20) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return {"error": f"API HTTP {e.code}: {e.reason}", "products": []}
    except Exception as e:
        return {"error": f"API request failed: {e}", "products": []}

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        return {"error": f"JSON parse error: {e}", "products": []}

    # Results are grouped (one group per product name / variant cluster).
    # Flatten all groups into a single product list.
    groups = data.get("Products", [])
    products = []

    for group in groups:
        for p in group.get("Products", []):
            stockcode = p.get("Stockcode")
            url_name = p.get("UrlFriendlyName")
            product = {
                "retailer": "Woolworths",
                "name": p.get("Name"),
                "brand": p.get("Brand"),
                "id": stockcode,
                "size": p.get("PackageSize"),
                "price": p.get("Price"),
                "was_price": p.get("WasPrice") or None,
                "unit_price": p.get("CupPrice"),
                "unit_measure": p.get("CupString"),
                "promotion": None,         # Woolworths doesn't expose a promotion type string
                "on_special": p.get("IsOnSpecial", False),
                "available": p.get("IsInStock", False),
                "category": None,          # not returned in search results
                "subcategory": None,
                "aisle": None,
                "image_url": (
                    f"{IMAGE_BASE_URL}/{stockcode}.jpg" if stockcode else None
                ),
                "product_url": (
                    f"https://www.woolworths.com.au/shop/productdetails/{stockcode}/{url_name}"
                    if stockcode and url_name else None
                ),
            }

            # Clean: don't report was_price == price (no actual discount)
            if product["was_price"] == product["price"]:
                product["was_price"] = None

            products.append(product)

            if len(products) >= limit:
                break

        if len(products) >= limit:
            break

    return {
        "keyword": query,
        "total": data.get("SearchResultsCount", 0),
        "count": len(products),
        "products": products,
    }


def format_table(results: dict) -> str:
    """Format results as a human-readable text table."""
    products = results.get("products", [])
    if not products:
        err = results.get("error", "No products found")
        return f"Error: {err}"

    lines = [
        f"Woolworths search: \"{results['keyword']}\" — {results['total']} total results",
        f"Showing {results['count']} products:\n",
    ]

    for i, p in enumerate(products, 1):
        special = " [SPECIAL]" if p.get("on_special") else ""
        was = f" (was ${p['was_price']:.2f})" if p.get("was_price") else ""
        price_str = f"${p['price']:.2f}" if p.get("price") is not None else "N/A"
        lines.append(
            f"  {i}. {p['name']} — {p['size'] or ''}\n"
            f"     {price_str}{was}{special}  |  {p['unit_measure'] or ''}\n"
        )

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Search Woolworths products")
    parser.add_argument("query", help="Product search term")
    parser.add_argument("--limit", type=int, default=10, help="Max results (default: 10)")
    parser.add_argument("--json", action="store_true", help="Output raw JSON")
    args = parser.parse_args()

    results = search_woolworths(args.query, limit=args.limit)

    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
    else:
        print(format_table(results))


if __name__ == "__main__":
    main()
