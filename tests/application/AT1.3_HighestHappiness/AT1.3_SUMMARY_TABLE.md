# AT1.3 - Summary Table (Sanitised)

This summary table is schema-agnostic and avoids embedding dataset-specific table/column names or exact numeric outputs.

| # | Test case | Intent | Expected output shape | Status |
|---|----------|--------|-----------------------|--------|
| 1 | Top 5 happiest | Highest/top ranking | 5 rows; country + numeric score; DESC order | ✅ Verified by execution |
| 2 | Top 10 happiest | Highest/top ranking | 10 rows; country + numeric score; DESC order | ✅ Verified by execution |
| 3 | Bottom 5 happiest | Lowest/bottom ranking | 5 rows; country + numeric score; ASC order | ✅ Verified by execution |
| 4 | Score above threshold | Filter + ranking | 1+ rows; country + numeric score; bounded output | ✅ Verified by execution |
| 5 | Score in range | Filter + ranking | 1+ rows; country + numeric score; bounded output | ✅ Verified by execution |
| 6 | Invalid threshold (negative) | Input quality | empty result or clean rejection | ✅ Verified by execution |
| 7 | Empty query (negative) | Input validation | clean rejection | ✅ Verified by execution |

