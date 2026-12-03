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