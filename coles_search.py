#!/usr/bin/env python3
"""
Coles product search via SSR data extraction.

Fetches the Coles search results page and extracts product data from the
server-side rendered __NEXT_DATA__ JSON payload. No API key required.

Usage:
    python3 coles_search.py "search term" [--limit N] [--json]

Examples:
    python3 coles_search.py "eggs"
    python3 coles_search.py "olive oil" --limit 5
    python3 coles_search.py "dijon mustard" --limit 3 --json
"""

import argparse
import json
import re
import sys
import urllib.request
import urllib.parse
import urllib.error


COLES_SEARCH_URL = "https://www.coles.com.au/search/products"
IMAGE_BASE_URL = "https://cdn.productimages.coles.com.au/productimages"

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def search_coles(query: str, limit: int = 10) -> dict:
    """
    Search Coles for products matching `query`.

    Returns a dict with keys:
        keyword:     the search term echoed back
        total:       total number of matching products
        count:       number of products in this response
        products:    list of product dicts
    """
    params = urllib.parse.urlencode({"q": query})
    url = f"{COLES_SEARCH_URL}?{params}"

    req = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-AU,en;q=0.9",
    })

    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            html = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return {"error": f"HTTP {e.code}: {e.reason}", "products": []}
    except Exception as e:
        return {"error": str(e), "products": []}

    # Extract __NEXT_DATA__ JSON from SSR
    m = re.search(
        r'<script\s+id="__NEXT_DATA__"[^>]*>(.*?)</script>',
        html,
        re.DOTALL,
    )
    if not m:
        return {"error": "Could not find __NEXT_DATA__ in page", "products": []}

    try:
        payload = json.loads(m.group(1))
    except json.JSONDecodeError as e:
        return {"error": f"JSON parse error: {e}", "products": []}

    search_results = (
        payload.get("props", {})
        .get("pageProps", {})
        .get("searchResults", {})
    )

    raw_products = search_results.get("results", [])
    products = []

    for p in raw_products:
        # Skip non-product entries (ads, banners, tiles)
        if p.get("_type") != "PRODUCT":
            continue

        pricing = p.get("pricing", {}) or {}
        unit = pricing.get("unit", {}) or {}
        heirs = p.get("onlineHeirs", [{}]) or [{}]
        heir = heirs[0] if heirs else {}
        image_uris = p.get("imageUris", []) or []
        image_uri = image_uris[0] if image_uris else {}

        product = {
            "retailer": "Coles",
            "name": p.get("name"),
            "brand": p.get("brand"),
            "id": p.get("id"),
            "size": p.get("size"),
            "price": pricing.get("now"),
            "was_price": pricing.get("was") or None,
            "unit_price": unit.get("price"),
            "unit_measure": pricing.get("comparable"),
            "promotion": pricing.get("promotionType"),
            "on_special": pricing.get("onlineSpecial", False),
            "available": p.get("availability", False),
            "category": heir.get("category"),
            "subcategory": heir.get("subCategory"),
            "aisle": heir.get("aisle"),
            "image_url": (
                f"{IMAGE_BASE_URL}{image_uri['uri']}"
                if image_uri.get("uri")
                else None
            ),
            "product_url": (
                f"https://www.coles.com.au/product/{p['name'].lower().replace(' ', '-')}-{p['id']}"
                if p.get("name") and p.get("id")
                else None
            ),
        }

        # Clean: drop None was_price of 0
        if product["was_price"] == 0:
            product["was_price"] = None

        products.append(product)

        if len(products) >= limit:
            break

    return {
        "keyword": search_results.get("keyword", query),
        "total": search_results.get("noOfResults", 0),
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
        f"Coles search: \"{results['keyword']}\" — {results['total']} total results",
        f"Showing {results['count']} products:\n",
    ]

    for i, p in enumerate(products, 1):
        special = " [SPECIAL]" if p.get("on_special") else ""
        was = f" (was ${p['was_price']:.2f})" if p.get("was_price") else ""
        price_str = f"${p['price']:.2f}" if p.get("price") is not None else "N/A"
        lines.append(
            f"  {i}. {p['brand'] or ''} {p['name']} — {p['size'] or ''}\n"
            f"     {price_str}{was}{special}  |  {p['unit_measure'] or ''}\n"
            f"     Category: {p.get('category', 'N/A')}"
        )

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Search Coles products")
    parser.add_argument("query", help="Product search term")
    parser.add_argument("--limit", type=int, default=10, help="Max results (default: 10)")
    parser.add_argument("--json", action="store_true", help="Output raw JSON")
    args = parser.parse_args()

    results = search_coles(args.query, limit=args.limit)

    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
    else:
        print(format_table(results))


if __name__ == "__main__":
    main()
