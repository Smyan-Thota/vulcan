# W0 blinded reviewer packets

This directory contains independently randomized packets for the registered
W0 claim-taxonomy experiment. Each packet exposes prompts and source digests,
not the answer-bearing vignette fields or reviewer notes. No labels are present
and `qualified_claim=false` is intentional.

Give one packet to each independent reviewer. Collect one JSON label object per
vignette, then run `scripts/score_reviewer_agreement.py` with the two label
files. Missing, duplicate, malformed, or identity-mismatched submissions fail
closed; the scorer never reads expected answers to manufacture agreement.
