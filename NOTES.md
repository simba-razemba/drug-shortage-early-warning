In phase 0 i learnt how to use Git in a project and connecting neo4j with python libraries as well. The biggest lesson was on how my home folder turned out to be a github repo.
The data shows a different angle from what was expected when we framed the project:
-The openFDA feed is mostly a snapshot of today, not a history
-That design labels historical shortage onsets, so it needs shortages that started and ended. With this data, almost every past snapshot would look like "no shortage happened", and the model would learn from a biased sample
89% of shortage records have openFDA links (product_ndc, unii). Use UNII as the ingredient key.
About 11% need name-based fallback matching (note what kinds of drugs they were).
openFDA fields are lists, so explode before joining.
The 179 unlinked records are 109 To Be Discontinued (labels gone after discontinuation) and 70 Current, including major injectables.
Fix: borrow the UNII from same-name linked records. Recovered X of 179, with Y still unmatched.
Borrowing UNII from same-name records recovered 102 of 186. Remaining: 5 Current and 79 To Be Discontinued, to match via the NDC directory in Phase 2.
Tot_Mftr is a current-year snapshot (leakage), so manufacturers are rebuilt per year from claims.
Raw manufacturer counts are noisy, so use claims-share HHI and effective suppliers for 2021.
Part D names use abbreviations ("HCl") and have no dosage form, so they join at ingredient level.
Part D is outpatient only, so expect partial coverage of injectables.
The initial HHI mixed brand and generic rows and dosage forms. Restricting to generics changed the list by X drugs.
Part D grouped by generic name mixes brand and generic products. Narcan held about 95% of naloxone claims, so naloxone looked falsely single-source.
Generic rows have a * on Brnd_Name. The first filter missed them, and the row-level check caught it.
Fix: strip the *, then compute HHI on generic rows only.
"* = spending reflects multiple routes of administration (per the data dictionary). Kept as a multi_route flag.
define each column in one place only. That's also why, in Phase 2, this logic moves out of the notebook into src/clean.py as a function. Notebooks are for exploring, and the reusable logic lives in src/.
Recall linking looks better than it first seemed. Overall only 51.6% of recalls can be linked to products. But for recalls from ANDA labelers, the ones that actually matter for generic supply, 79.5% are linkable. Most of the unlinkable recalls come from compounders and homeopathic firms you were going to drop anyway. That's a nice line for your README: "Filtering out compounders raised the recall link rate from 52% to 80%."

The openFDA IDs add almost nothing on top of the text NDCs (51.5% → 51.6%). Recalls that have openFDA IDs nearly always have an NDC in the text too. So in Phase 2, regex NDC extraction is the main linking method, with openFDA IDs as a cross-check.

About 33% of recalls (roughly 6,000) come from ANDA labelers. That's still plenty for recall features.

1900-01-01 is a placeholder, not a real date. Nobody marketed a drug in 1900. It's a sentinel value someone used for "unknown". This trap hides in a lot of real data.
46,072 ANDA prescription products. None have the 1900-01-01 placeholder.
Some ANDA start dates come before 1984, which is impossible for that approval route. They don't affect the pre-2023 universe, but cap or drop them if you add a product-age feature.
331 ANDA products have start dates before 1984. Most date from 1971 on, which fits pre-Hatch-Waxman ANDAs for older drugs. About 6 are dated before 1970 and are likely data errors. None of this affects the pre-2023 universe.
test files only import functions. They never define them. Then this kind of overriding can't happen.
UNII keys split one drug into several groups (clindamycin injection had 4) because of salt-form UNIIs, and borrowing created fake combinations.
Switched the drug group to the active ingredient name (salts, forms and strengths stripped) plus coarse form. This also works with Part D, which has no UNIIs.
Kept unii_group for checking and for linking to the NDC directory.
After merging: 72 drug groups ever short, 28 new since 2023, 44 excluded.
152 drug groups with discontinuation notices since 2023. Counting all of them would reward manufacturer count (a confound). Plan: count a discontinuation only when it leaves 2 or fewer manufacturers.
46% of ANDA listings are repackagers (original_packager is blank). Keeping only True removed them, and median manufacturers per group went from 5 to 4.
442 of 1,795 generic drug groups (25%) have a single manufacturer.
78 drug groups are listed only by repackagers, so they're missing from the manufacturer counts.
Final labels: 1,757 drug groups, 17 shortage positives, 30 disruption positives (1.7%).
With 30 positives, use at most 3–5 features, and report lift over random.
Today's manufacturer count is used for labels only, never as a feature.
when cleaning code changes, every file built from it goes stale. Rerunning notebooks by hand in the right order is fragile. At the end of Phase 2, we'll write one script, src/pipeline.py, that rebuilds everything from data/raw/ in the correct order, so one command keeps everything consistent.
Company resolution: 561 → 517 manufacturers. Single-maker groups 442 → 447, risky exits 15 → 18, disruption positives 30 → 33.
Product NDCs are exact IDs, while firm names are fuzzy. Firm matching becomes a cross-check instead of the filter.
a link rate much lower than expected is a finding, not just a nuisance. Note the expected and actual numbers, then the cause once you know it.
The name fallback trusts the labeler code. Labeler codes can occasionally move between companies after acquisitions.
About 14,700 recalls are still unlinked. That's expected, since most are compounders, homeopathics, OTC or brand products outside the generic universe.
moiety_name drops words containing digits (to remove strengths). This affected only 3 products (NH3N13, a radiotracer), but names like "Vitamin B12" would lose information.
A spot-check of cluster results caught liraglutide (generic launched 2024) in the pre-2023 universe. The universe filter wasn't applied in code. Fixed: drug groups must have a product with a start date before 2023
code that starts with def or sits indented inside a function goes in a .py file.
FORM_WORDS lacks emulsion, kit and preparation. Sorted word order makes display names awkward (for example sodium tetradecyl sulfate).