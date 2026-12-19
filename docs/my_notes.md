# My build notes

Day 2: generated 60 documents and ran the offline pipeline. Field accuracy 95.2% on 376 fields; determination agreement 93.3%; 0 unsafe approvals.

Day 3: the engine returns five kinds of determination and never recommends a denial. Agreement with the answer key is 93.3% offline (28 of 30) and 100% with Azure Content Understanding. The graph has 189 nodes and 317 edges.

Day 4: search recall at 5 rose from 0.843 to 0.948 with enrichment. Risk model ROC AUC 0.743 vs 0.663 baseline. Copilot-style agent: 100% vs 80% accuracy for about 12x the tokens.
