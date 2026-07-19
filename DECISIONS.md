# Decisions

- **24-hour window:** `FDA_REQUEST_RESPONSE_HOURS` reflects 21 CFR 1.1455 and the FDA rule overview.
- **Date caveat:** `COMPLIANCE_DATE` retains the requested `2028-07-20` forcing-function value. FDA currently describes January 20, 2026 as the original compliance date and says Congress directed it not to enforce before July 20, 2028. This prototype is not legal advice.
- **CTE/KDE profiles:** Requirements are CTE- and circumstance-specific under 21 CFR 1.1325–1.1350. The baseline and romaine profiles are explicit prototype interpretations; harvesting/cooling fields are scenario requirements, not claimed universal mappings.
- **TLC validation:** FDA does not prescribe a universal format. The regex is a conservative structural proxy: 3–50 uppercase letters, digits, dots, underscores, or hyphens.
- **Graph implementation:** Plain Python is sufficient for a small deterministic traversal; no graph dependency is justified.
- **Link definition:** Shipping/receiving links require an explicit correlation key plus matching TLC, endpoints, and chronology. Transformations require explicit output/input lot rows.
- **Accuracy:** Labeled-fixture accuracy is a synthetic regression measure, not evidence of production or regulatory accuracy.

Primary references:

- https://www.ecfr.gov/current/title-21/chapter-I/subchapter-A/part-1/subpart-S
- https://www.fda.gov/food/food-safety-modernization-act-fsma/fsma-final-rule-requirements-additional-traceability-records-certain-foods

