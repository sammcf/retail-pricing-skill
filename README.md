# retail-pricing-skill

A [Claude Code skill](https://docs.anthropic.com/en/docs/claude-code/skills) for retrieving live product pricing from Australian supermarkets (Coles and Woolworths).

## Scripts

| Script | Retailer | Method |
|---|---|---|
| `coles_search.py` | Coles | Parses `__NEXT_DATA__` SSR payload — no API key required |
| `woolworths_search.py` | Woolworths | Cookie handshake + JSON API — works from any IP |

Both scripts use Python stdlib only. No pip installs required.

## Usage

```bash
python3 coles_search.py "free range eggs" --limit 5
python3 woolworths_search.py "free range eggs" --limit 5 --json
```

See `SKILL.md` for full schema reference, comparison and costing workflows.
