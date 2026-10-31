#!/usr/bin/env python3
"""
IGA product search via storefront API.

Fetches product data from IGA's internal storefront API.
Prices and availability at IGA are store-specific, so a location
(postcode or suburb) can be provided to find the nearest store.

Usage:
    python3 iga_search.py "search term" [--location "postcode or suburb"] [--limit N] [--json]

Examples:
    python3 iga_search.py "eggs" --location "2000"
    python3 iga_search.py "coke" --location "Bondi" --limit 5
"""

import argparse
import json
import math
import re
import sys
import urllib.request
import urllib.parse
import urllib.error

SEARCH_API_URL = "https://www.igashop.com.au/api/storefront/stores/{store_id}/search"
STORE_LOCATOR_API = "https://www.igashop.com.au/api/storefront/stores?postcode={location}"

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

def parse_price(value, *, unit_price=False):
    """Return a finite AUD amount, or None for missing/unsupported values.

    Unit-price labels retain their denominator separately in unit_measure;
    this parses the amount only, not a conversion between kg, 100g, etc.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        try:
            amount = float(value)
        except OverflowError:
            return None
    elif isinstance(value, str):
        label = value.strip()
        if unit_price and "/" in label:
            label, measure = label.split("/", 1)
            if not measure.strip():
                return None
        # Accept numeric strings and Australian dollar labels. Reject unknown
        # currencies, malformed grouping and trailing text instead of guessing.
        if not re.fullmatch(r"\$?\s*(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?", label.strip()):
            return None
        amount = float(label.strip().lstrip("$").strip().replace(",", ""))
    else:
        return None
    return amount if math.isfinite(amount) and amount >= 0 else None

def get_store_info(location: str) -> dict:
    """Finds the nearest IGA store for a given postcode or suburb."""
    url = "https://www.igashop.com.au/api/storefront/stores"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            items = data.get("items", [])
            
            query_loc = location.lower().strip()
            for store in items:
                postcode = str(store.get("postCode", "")).lower()
                city = str(store.get("city", "")).lower()
                
                if query_loc == postcode or query_loc in city:
                    return {
                        "id": store.get("retailerStoreId"),
                        "name": store.get("name"),
                        "postcode": store.get("postCode"),
                        "city": store.get("city")
                    }
            
            return {"error": f"No stores found matching location: {location}"}
    except Exception as e:
        return {"error": f"Store lookup failed: {e}"}

def search_iga(query: str, limit: int = 10, location: str = None) -> dict:
    """Search IGA for products matching `query`."""
    
    # 1. Resolve store ID
    store_info = {"id": "17742", "name": "Ashcroft's IGA Erskine Park (Default)"} # Fallback
    if location:
        resolved = get_store_info(location)
        if "error" in resolved:
            return {"error": resolved["error"], "products": []}
        store_info = resolved

    # 2. Search products
    params = urllib.parse.urlencode({"q": query, "take": limit})
    url = SEARCH_API_URL.format(store_id=store_info["id"]) + f"?{params}"

    req = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
    })

    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return {"error": f"HTTP {e.code}: {e.reason}", "products": []}
    except Exception as e:
        return {"error": str(e), "products": []}

    raw_items = data.get("items", [])
    products = []

    for item in raw_items:
        # Extract unit size from name or unitOfSize if available
        size = ""
        unit_size = item.get("unitOfSize") or {}
        if unit_size.get("size"):
            size = f"{unit_size['size']}{unit_size.get('abbreviation', '')}"

        product = {
            "retailer": "IGA",
            "name": item.get("name"),
            "brand": item.get("brand"),
            "id": item.get("productId"),
            "size": size,
            "price": parse_price(item.get("priceNumeric")),
            "was_price": parse_price(item.get("wasPriceNumeric")) or None,
            "unit_price": parse_price(item.get("pricePerUnit"), unit_price=True),
            "unit_measure": item.get("pricePerUnit"),
            "on_special": item.get("priceSource") == "tpr",
            "available": item.get("available", False),
            "image_url": (item.get("image") or {}).get("default"),
            "product_url": (
                f"https://www.igashop.com.au/product/{item['name'].lower().replace(' ', '-')}-{item['productId']}"
                if item.get("name") and item.get("productId")
                else None
            ),
        }
        products.append(product)

    return {
        "keyword": query,
        "store": store_info,
        "total": data.get("total", 0),
        "count": len(products),
        "products": products,
    }

def format_table(results: dict) -> str:
    """Format results as a human-readable text table."""
    products = results.get("products", [])
    if not products:
        err = results.get("error", "No products found")
        return f"Error: {err}"

    store_name = results.get('store', {}).get('name', 'Unknown Store')
    
    lines = [
        f"IGA search: \"{results['keyword']}\" at {store_name} — {results['total']} total results",
        f"Showing {results['count']} products:\n",
    ]

    for i, p in enumerate(products, 1):
        special = " [SPECIAL]" if p.get("on_special") else ""
        was = f" (was ${p['was_price']:.2f})" if p.get("was_price") else ""
        price_str = f"${p['price']:.2f}" if p.get("price") is not None else "N/A"
        lines.append(
            f"  {i}. {p['brand'] or ''} {p['name']} — {p['size'] or ''}\n"
            f"     {price_str}{was}{special}  |  {p['unit_measure'] or ''}"
        )

    return "\n".join(lines)

def main():
    parser = argparse.ArgumentParser(description="Search IGA products")
    parser.add_argument("query", help="Product search term")
    parser.add_argument("--location", help="Postcode or suburb to find nearest IGA (e.g. 2000 or Bondi)")
    parser.add_argument("--limit", type=int, default=10, help="Max results (default: 10)")
    parser.add_argument("--json", action="store_true", help="Output raw JSON")
    args = parser.parse_args()

    results = search_iga(args.query, limit=args.limit, location=args.location)

    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
    else:
        print(format_table(results))

if __name__ == "__main__":
    main()
