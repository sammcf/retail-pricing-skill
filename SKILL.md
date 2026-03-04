---
name: retail-pricing
description: >
  Retrieve real-time product pricing from Australian supermarkets (Coles and Woolworths).
  Use this skill whenever the user asks about grocery prices, product costs, price comparisons
  between Australian supermarkets, ingredient costing, shopping budgets, or any query where
  knowing current Australian retail grocery prices would improve the answer. Also trigger when
  the user mentions Coles, Woolworths, or Woolies in the context of products or pricing.
---

# Australian Retail Pricing Skill

Retrieve current product pricing from Coles and Woolworths without needing an MCP server,
API keys, or third-party scraping services.

## Architecture

Both retailers are supported via bundled Python scripts. Both use stdlib only — no pip
installs required.

| Retailer       | Method                          | Reliability | Notes                                              |
|----------------|---------------------------------|-------------|----------------------------------------------------|
| **Coles**      | SSR extraction (`__NEXT_DATA__`)| High        | Parses Next.js SSR payload from search page        |
| **Woolworths** | Cookie handshake + JSON API     | High        | GET search page for Akamai cookies, then POST API  |

## Usage

```bash
# Coles — human-readable table
python3 /path/to/retail-pricing/coles_search.py "search term" --limit 10

# Coles — machine-readable JSON
python3 /path/to/retail-pricing/coles_search.py "search term" --limit 10 --json

# Woolworths — human-readable table
python3 /path/to/retail-pricing/woolworths_search.py "search term" --limit 10

# Woolworths — machine-readable JSON
python3 /path/to/retail-pricing/woolworths_search.py "search term" --limit 10 --json
```

Confirm the exact script paths with `ls` on the skill directory if needed.

## Output Schema (JSON mode)

Both scripts emit the same schema for easy cross-retailer comparison:

```json
{
  "keyword": "eggs",
  "total": 123,
  "count": 3,
  "products": [
    {
      "retailer": "Coles",
      "name": "Free Range Eggs 12 Pack",
      "brand": "Coles",
      "id": 9453478,
      "size": "700g",
      "price": 6.50,
      "was_price": null,
      "unit_price": 0.93,
      "unit_measure": "$0.93 / 100g",
      "promotion": "EVERYDAY",
      "on_special": false,
      "available": true,
      "category": "Eggs",
      "subcategory": "Dairy, Eggs & Fridge",
      "aisle": "Free Range Eggs",
      "image_url": "https://cdn.productimages.coles.com.au/productimages/9/9453478.jpg",
      "product_url": "https://www.coles.com.au/product/free-range-eggs-12-pack-9453478"
    }
  ]
}
```

### Key Fields

- `price`: Current selling price in AUD
- `was_price`: Previous price if on special (null otherwise)
- `unit_price`: Price per unit of measure (e.g., per 100g, per 1L)
- `unit_measure`: Human-readable unit price string (e.g., `$0.93 / 100g`)
- `promotion`: Promotion type string — Coles only (`"EVERYDAY"`, `"SPECIAL"`, `"DROPPED"`, etc.); null for Woolworths
- `on_special`: Boolean flag for active specials
- `category` / `subcategory` / `aisle`: Coles only; null for Woolworths

### Retailer Differences

| Field         | Coles              | Woolworths                     |
|---------------|--------------------|--------------------------------|
| `id`          | Coles product ID   | Stockcode                      |
| `promotion`   | String label       | null (not returned by API)     |
| `category`    | Populated          | null (not returned in search)  |
| `brand`       | Separate from name | May be included in name already|

## How the Woolworths Extraction Works

Woolworths' JSON search API (`/apis/ui/Search/products`) is protected by Akamai Bot
Manager. A direct POST is rejected, but the SSR search page itself loads freely. The
script performs a two-step handshake:

1. **GET** `https://www.woolworths.com.au/shop/search/products?searchTerm=...`
   — seeds Akamai session cookies via `http.cookiejar`
2. **POST** `https://www.woolworths.com.au/apis/ui/Search/products` with those
   cookies — accepted as a legitimate browser session

This is robust from any IP (tested from a cloud/VPN environment). If Akamai tightens
its fingerprinting requirements in future, real browser cookies (e.g. via a Chrome
extension) would be the fallback.

## Limitations

- Both scripts return the first page of results (up to 48 products)
- Results reflect online/delivery availability, which may differ from specific stores
- Some products may have `null` pricing if unavailable for online purchase

## Comparison Workflow

When the user wants to compare prices across both retailers:

1. Run both scripts for the same search term
2. Match products by name/size/brand (fuzzy — exact product names differ between retailers)
3. Present a comparison table sorted by `unit_price` for fair comparison

**Always compare by unit price**, not sticker price. A 700g pack at $6.50 is not
directly comparable to a 600g pack at $5.90 — use the per-100g or per-litre rate.

## Ingredient Costing Workflow

When the user wants to cost out a recipe or bill of materials:

1. Identify each ingredient and its required quantity
2. Run both scripts to find the cheapest matching product
3. Calculate fractional cost: `(required_qty / package_size) × price`
4. Sum for total recipe cost; present per-batch and per-serve

Use `unit_price` to simplify fractional calculations.

## Provenance

Inspired by [hung-ngm/coles-woolworths-mcp-server](https://github.com/hung-ngm/coles-woolworths-mcp-server).
That MCP server requires a rotating `COLES_API_KEY` and fails from non-residential IPs.
This skill eliminates both constraints: Coles via SSR extraction (no key), Woolworths
via cookie handshake (works from any IP).
