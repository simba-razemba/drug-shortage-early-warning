// Drug shortage graph: analysis queries
// Run after: python -m src.graph_load
// Results noted below are from the Dec 16, 2026 build.

// ---------------------------------------------------------------
// Q1. Hidden single source: several labelers, one corporate family
// Result: rare after family-level merging; mostly 2 labelers -> 1 company (e.g. selexipag).
MATCH (d:DrugGroup)<-[:IN_GROUP]-(:Product)-[:LABELED_BY]->(l:Labeler)-[:PART_OF]->(c:Company)
WITH d, count(DISTINCT l) AS labelers, count(DISTINCT c) AS companies
WHERE labelers >= 2 AND companies = 1
RETURN d.key AS drug_group, labelers, companies
ORDER BY labelers DESC
LIMIT 20;

// ---------------------------------------------------------------
// Q2. Share ever in shortage, by number of supplier companies (today's counts)
// Result: 1: 2.0% | 2: 1.7% | 3-4: 3.2% | 5+: 4.0%. Runs AGAINST the concentration hypothesis.
MATCH (d:DrugGroup)<-[:IN_GROUP]-(:Product)-[:LABELED_BY]->(:Labeler)-[:PART_OF]->(c:Company)
WITH d, count(DISTINCT c) AS companies
OPTIONAL MATCH (s:Shortage)-[:OF]->(d)
WITH CASE WHEN companies = 1 THEN 1 WHEN companies = 2 THEN 2
          WHEN companies <= 4 THEN 3 ELSE 4 END AS sort_key,
     CASE WHEN companies = 1 THEN '1' WHEN companies = 2 THEN '2'
          WHEN companies <= 4 THEN '3-4' ELSE '5+' END AS suppliers, d, s
RETURN suppliers, count(d) AS drug_groups, count(s) AS ever_short,
       round(100.0 * count(s) / count(d), 1) AS pct_short
ORDER BY min(sort_key);

// ---------------------------------------------------------------
// Q3. Q2 split by dosage form
// Result: injectables 5.9-16.1% short at every supplier level; everything else 0-1.3% (~10x).
//         Within injectables, supplier count still doesn't line up with risk.
MATCH (d:DrugGroup)<-[:IN_GROUP]-(:Product)-[:LABELED_BY]->(:Labeler)-[:PART_OF]->(c:Company)
WITH d, count(DISTINCT c) AS companies
OPTIONAL MATCH (s:Shortage)-[:OF]->(d)
WITH d.form = 'injection' AS injectable,
     CASE WHEN companies = 1 THEN '1' WHEN companies = 2 THEN '2'
          WHEN companies <= 4 THEN '3-4' ELSE '5+' END AS suppliers, d, s
RETURN injectable, suppliers, count(d) AS drug_groups, count(s) AS ever_short,
       round(100.0 * count(s) / count(d), 1) AS pct_short
ORDER BY injectable DESC, suppliers;

// ---------------------------------------------------------------
// Q4. Injectables: share ever in shortage, by product count
// Result: 1-2: 3.3% | 3-5: 12.7% | 6-15: 9.1% | 16+: 20.6%. Size is the strongest pattern.
MATCH (d:DrugGroup {form: 'injection'})<-[:IN_GROUP]-(p:Product)
WITH d, count(p) AS products
OPTIONAL MATCH (s:Shortage)-[:OF]->(d)
WITH CASE WHEN products <= 2 THEN 1 WHEN products <= 5 THEN 2
          WHEN products <= 15 THEN 3 ELSE 4 END AS sort_key,
     CASE WHEN products <= 2 THEN '1-2' WHEN products <= 5 THEN '3-5'
          WHEN products <= 15 THEN '6-15' ELSE '16+' END AS product_count, d, s
RETURN product_count, count(d) AS drug_groups, count(s) AS ever_short,
       round(100.0 * count(s) / count(d), 1) AS pct_short
ORDER BY min(sort_key);

// ---------------------------------------------------------------
// Q5. Systemic risk: companies that are the sole source for the most model drug groups
// Result: hikma 24 | padagis israel 20 | sun industries 19 | amneal 17 | fresenius kabi 14
MATCH (d:DrugGroup {in_model: 1})<-[:IN_GROUP]-(:Product)-[:LABELED_BY]->(:Labeler)-[:PART_OF]->(c:Company)
WITH d, collect(DISTINCT c) AS cs
WHERE size(cs) = 1
UNWIND cs AS c
RETURN c.name AS company, count(d) AS sole_source_groups
ORDER BY sole_source_groups DESC
LIMIT 15;

// ---------------------------------------------------------------
// Q6. Picture: one drug group, its products, labelers, companies and shortage
MATCH (d:DrugGroup {key: 'clindamycin | injection'})<-[:IN_GROUP]-(p:Product)-[:LABELED_BY]->(l:Labeler)-[:PART_OF]->(c:Company)
OPTIONAL MATCH (s:Shortage)-[:OF]->(d)
RETURN d, p, l, c, s
LIMIT 100;
