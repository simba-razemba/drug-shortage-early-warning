# Drug Shortage Early-Warning Graph

**Can public data tell a hospital pharmacy which generic drugs are about to go short?**

I built a graph of the US generic drug supply chain (products, manufacturers, recalls, shortages) from four public FDA and CMS sources, then tested whether supplier concentration, recalls and price trends could predict which drugs would be disrupted after 2022.

**Short answer:** dosage form dominates everything. Generic injectables were disrupted at about 3.5× the rate of other drugs since 2023. Every ranking I tried beat chance by about 2.4–2.9×, but a logistic regression did **not** beat the simple rule "list injectables first", and within injectables, supplier concentration, recalls and price trends ranked drugs no better than a coin flip. The project's value is in the data engineering, the graph analysis, and an honest test of a widely held idea.

**Stack:** Python (pandas, scikit-learn, rapidfuzz) · Neo4j + Graph Data Science · Power BI · pytest

📊 **[View the full dashboard (PDF)](powerbi/drug_shortage_dashboard.pdf)**

---

## Key findings

| Finding | Evidence |
|---|---|
| **Injectables are where shortages live** | 4.0% of generic injectables were disrupted since 2023 vs 1.1% of other forms. Injectables are 18% of the 1,499 modeled drug groups (277) but 44% of disruptions. |
| **A handful of companies make most generic injectables** | Across all 365 generic injectable drug groups on the market today (not just the model set), Fresenius Kabi makes 163 and Hikma 152. Those two are also the only maker for 10 and 8 injectables respectively. |
| **Shortage history differs by supplier cluster** | Grouping injectables by shared suppliers (Neo4j GDS) gives 26 clusters. The Fresenius Kabi / Hikma / Eugia cluster had 12 of 55 drug groups in shortage (22%), about twice the 11.5% average; two of the seven large clusters had none. |
| **The model doesn't beat a simple rule** | Rankings caught 2.4–2.9× more disruptions than chance, but logistic regression tied "injectables first" on the top 50. |
| **Within injectables, nothing ranks** | Supplier concentration, recalls and price trends gave ROC-AUC 0.41–0.44 within injectables, against 0.50 for a coin flip. |

![Injectables are where shortages live](powerbi/Screenshots/01_injectables.png)

---

## The business problem

Drug shortages hit hospitals hardest with generic sterile injectables. When one goes short, pharmacy staff hunt for substitutes, buy at a markup from secondary distributors and rework order sets. A pharmacy director's question is: *which drugs should we stockpile or line up a second source for now?*

The common belief is that drugs with few manufacturers are the most fragile. This project tests that belief with public data, using only information that would have been available before January 1, 2023 to predict disruptions that happened afterwards.

---

## Data

| Source | What it provides | Pulled |
|---|---|---|
| [openFDA Drug Shortages](https://open.fda.gov/apis/drug/drugshortages/) | Shortage and discontinuation records: generic name, company, status, dates | Dec 2026 (API, paginated) |
| [openFDA NDC Directory](https://open.fda.gov/apis/drug/ndc/) | Every listed drug product: NDC, labeler, dosage form, marketing category, DEA schedule | Dec 2026 (bulk download) |
| [openFDA Drug Enforcement](https://open.fda.gov/apis/drug/enforcement/) | 18,202 recalls: firm, class, reason, date | Dec 2026 (bulk download) |
| [CMS Medicare Part D Spending by Drug](https://data.cms.gov/summary-statistics-on-use-and-payments/medicare-medicaid-spending-by-drug/medicare-part-d-spending-by-drug) | Claims and spending by drug and manufacturer, 2020–2024 | 2024 release |

Raw data isn't committed (the NDC file alone is 170 MB). `src/ingest.py` re-downloads it.

---

## How it works

```
openFDA + CMS  →  src/ingest.py     raw JSON/CSV
               →  src/pipeline.py   clean, resolve entities, build labels and features
               →  src/graph_load.py load into Neo4j
               →  src/graph_gds.py  supplier degree + supplier-similarity clusters
               →  src/model.py      repeated cross-validation vs baselines
               →  src/export_dashboard.py  tables for Power BI
```

**Unit of analysis: the drug group** = active ingredient + dosage form (for example `clindamycin | injection`).

**Design: a single cutoff.** Features use only data dated before January 1, 2023. Labels come from after it.

**Model universe:** 1,499 generic (ANDA) drug groups with a product on the market before 2023, excluding 44 groups already in shortage before the cutoff.

**Labels:**
- `label_shortage` (14 positives): a new FDA shortage first reported in 2023 or later.
- `label_disruption` (25 positives, 1.7%): a new shortage, **or** a discontinuation notice that leaves the drug group with 2 or fewer manufacturers.

### Graph model (Neo4j)

`DrugGroup` ← `IN_GROUP` ← `Product` → `LABELED_BY` → `Labeler` → `PART_OF` → `Company`, plus `Recall`, `Shortage` and `Discontinuation` nodes linked to drug groups and companies. 24,405 products<!-- CHECK: 24,405 isn't in any committed output; confirm from Neo4j (MATCH (p:Product) RETURN count(p)) -->, 561 labelers, 517 manufacturing companies, 3,493 linked recalls.

---

## The hard parts

This is where most of the work went. Each item changed the results.

### 1. The shortage data is a snapshot, not a history
The openFDA feed had 1,575 records: 1,116 current, 400 to-be-discontinued and only **59 resolved**. Older shortages drop off the list once resolved. A model trained on historical shortage start dates would learn from a heavily biased sample, so I reframed the problem around a single cutoff date.

### 2. Ingredient IDs were too precise
UNII codes (FDA's ingredient IDs) split one drug into several groups. Clindamycin phosphate injection appeared under **4 different UNII groups** because of salt forms. I switched to a normalized active-ingredient name key (salts, forms and strengths stripped), which also works for Part D, which has no UNIIs. Borrowing IDs from records with the same name recovered 102 of 186 records that lacked them.

### 3. Almost half the "manufacturers" were repackagers
46% of generic product listings come from repackagers, not makers. Filtering them out (via openFDA's `is_original_packager`) took the median manufacturers per drug group from 5 to 4, and metformin tablets from 65 "makers" to 40.<!-- CHECK: metformin 65 to 40 is only in the build guide notes; confirm from notebook 04 or drop -->

### 4. Company names: 561 → 517 manufacturers
Fuzzy matching (rapidfuzz) merged 17 spelling variants automatically. I hand-reviewed 251 more pairs at the corporate-family level (Mylan had 9 names, Amneal 4). The review decisions are committed in `data/reference/` so they can be audited. Resolving names changed real results: single-maker drug groups went from 442 to 447 and risky exits from 15 to 18.

### 5. Most recalled products no longer exist
**78% of the NDCs in recall records** point to products missing from today's NDC directory, because recalls often push products off the market. NDC-only linking would undercount quality problems for exactly the worst drugs. A fallback using the NDC's labeler code plus the drug name in the recall text raised linked recalls from 1,914 to 3,493.<!-- CHECK: 3,493 matches notebook 06; 1,914 isn't in any committed output (notebook 06 shows 1,893 original-maker NDC links), so confirm or reword -->

### 6. Counting every discontinuation would have rewarded the wrong thing
152 drug groups got discontinuation notices from 2023 on. But a drug with 15 makers is more likely to get *some* notice simply because more companies could leave. Counting them all would teach the model that more suppliers means more risk. Only exits that leave 2 or fewer makers count.

### 7. Leakage guards
- Part D's `Tot_Mftr` column is a current-year snapshot, so manufacturer counts were rebuilt per year from claims.
- Today's manufacturer count is used only to build labels, in a column named `n_mfr_2026_LABEL_ONLY`.
- A spot-check caught liraglutide (generic launched 2024) in the "pre-2023" universe. The rule wasn't enforced in code; fixing it shrank the universe from 1,757 to 1,499.

---

## Results

### Graph analysis
- Linking injectables that share any manufacturer connects 98% of all possible pairs: a few companies make most of the market.
- Jaccard node similarity + Louvain (Neo4j GDS) found **26 supplier clusters** (modularity 0.64), including real niche markets the algorithm found from who-makes-what alone: radiopharmaceuticals and dental anesthetic cartridges.

![Supplier clusters](powerbi/Screenshots/03_clusters.png)

### Model
Logistic regression on 3 features (injectable flag, 2021 effective suppliers from Part D, any Class I/II recall in 2021–2022), evaluated with **10 × 5-fold out-of-fold cross-validation**. A random top 50 would catch 0.85 disruptions.

| Ranking | Disruptions in top 50 | Lift vs random | ROC-AUC |
|---|---|---|---|
| Injectables first (rule) | 2.0 | 2.4× | 0.63 |
| Logistic regression | 2.0 (1–3) | 2.4× | 0.66 |
| Logistic regression + price trend | 2.4 (1–3.1) | 2.9× | 0.66 |

Ranges show the 10th–90th percentile across repeats. Odds ratios per standard deviation: injectable 1.69, effective suppliers 0.62, any recall 1.38. The directions make sense, but with 25 positives they add nothing measurable beyond the injectable flag.

**Within injectables only**, ranking by supplier concentration, recalls and price gave ROC-AUC 0.41–0.44, against 0.50 for a coin flip.

![What predicts disruption](powerbi/Screenshots/05_model.png)

### A pattern that didn't carry over
In the graph, large injectables (16+ products) had been in shortage 20.6% of the time vs 3.3% for small ones. But that came from chronic shortages that began before 2023. For new disruptions after the cutoff, product count had no predictive value at all. A descriptive pattern isn't automatically a predictive one.

---

## Limitations

- **Labels:** "disruption" means shortages still listed, or recently resolved, at the time of the pull. Short-lived post-2023 shortages may have dropped off FDA's list.
- **Small sample:** 25 positives limits the model to 2–4 features and makes small improvements impossible to detect.
- **Part D** covers outpatient spending only, so many hospital injectables have no price or supplier-share data. It also has no dosage form, so those features are per ingredient across all forms.
- **Relisted products** can look new in the NDC directory (vancomycin capsules and leuprolide injection are likely false exclusions from the universe).
- **Corporate-family merging** treats subsidiaries as one supplier, even with separate factories.
- **Associations, not causes:** cluster and supplier-count analyses use today's suppliers.
- **Known gaps:** a few dosage forms are grouped imperfectly (for example "emulsion" and "kit" aren't stripped from ingredient names).

## What would improve this

1. **More labeled history.** Rebuild shortage start and end dates from Internet Archive snapshots of FDA's shortage pages. This would allow a true time-based backtest. (A 2025 HHS/ASPE analysis took the same approach.)
2. **Data the public sources lack:** hospital usage, therapeutic class, and manufacturing-site data.

---

## Dashboard

Five pages in Power BI, each titled with its finding:

1. Injectables are where shortages live
2. A handful of companies make most generic injectables
3. Shortage risk differs by supplier cluster
4. Injectable watchlist (a lookup tool, not a ranking)
5. Every ranking beats chance, but the model doesn't beat "injectables first"

Files: [`powerbi/drug_shortage_dashboard.pbix`](powerbi/drug_shortage_dashboard.pbix) · [PDF export](powerbi/drug_shortage_dashboard.pdf)

To refresh the dashboard on another machine, update the CSV paths in Power Query (Transform data → Data source settings).

---

## Reproduce it

**Requirements:** Python 3.10+, Neo4j 5+ with the Graph Data Science and APOC plugins, Power BI Desktop (for the dashboard).

```bash
git clone https://github.com/simba-razemba/drug-shortage-early-warning.git
cd drug-shortage-early-warning
python -m venv .venv
source .venv/Scripts/activate        # Windows Git Bash; use .venv/bin/activate on Mac/Linux
pip install -r requirements.txt
```

Create a `.env` file:

```
NEO4J_URI=neo4j://127.0.0.1:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password
OPENFDA_API_KEY=your_key
```

In Neo4j's settings, point the import folder at this repo: `server.directories.import=<path to repo>/neo4j/import`.

Download [Part D Spending by Drug](https://data.cms.gov/summary-statistics-on-use-and-payments/medicare-medicaid-spending-by-drug/medicare-part-d-spending-by-drug) as `data/raw/partd_spending.csv`, then:

```bash
python src/ingest.py                 # openFDA shortages, NDC directory, recalls
python -m src.pipeline               # clean, resolve, labels, features
python -m src.graph_load             # load Neo4j (database running)
python -m src.graph_gds              # supplier degree and clusters
python -m src.model                  # cross-validated results -> reports/
python -m src.export_dashboard       # tables -> powerbi/data/
python -m pytest tests/              # 25 tests
```

Expected pipeline summary: 517 manufacturer companies · 1,499 drug groups · 14 shortage and 25 disruption positives · 3,493 linked recalls. Live openFDA data changes daily, so counts will drift slightly over time.

---

## Repository structure

```
data/raw/            downloaded source data (not committed)
data/interim/        cleaned tables (not committed)
data/processed/      model features (not committed)
data/reference/      hand-reviewed company name decisions (committed)
docs/                CMS Part D data dictionary
notebooks/           exploration and profiling, in order (01–07)
src/
  ingest.py          openFDA API pagination and bulk downloads
  clean.py           name normalization, NDC formatting, drug groups
  resolve.py         fuzzy company-name resolution (union-find)
  recalls.py         recall-to-drug-group linking with survivorship fallback
  features.py        pre-cutoff features
  pipeline.py        rebuilds all interim and processed files
  graph.py           Neo4j connection
  graph_load.py      CSV export and Neo4j load
  graph_gds.py       Graph Data Science steps
  model.py           baselines, logistic regression, repeated CV
  export_dashboard.py tables for Power BI
neo4j/queries.cypher analysis queries with their results
reports/             cross-validation results
powerbi/             dashboard (.pbix, PDF, screenshots, data)
tests/               pytest suite
NOTES.md             working notes and decisions log
```

---

## About

Built by **Simbarashe Razemba** · [LinkedIn](https://www.linkedin.com/in/simba-razemba) · [srazemba@mail.yu.edu](mailto:srazemba@mail.yu.edu)
