## ADR-001: Use sqlglot AST parsing instead of regex
- **Context:** 
- **Options Considered:** regex vs AST vs Database-side enforcement
- **Decision:** AST
- **Trade-off:** The gate gains structural, evasion-resistant checks and exact rewriting the AST only rejects what it explicitly looks for anything the code forgets to inspect passes silently. 