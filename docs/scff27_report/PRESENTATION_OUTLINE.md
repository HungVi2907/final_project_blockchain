# Explainable AI Credit Risk Assessment with Blockchain-based Auditability

**Super Bells project presentation · 9 slides · 8:35 including the demo**

Use a 16:9 layout. Give the main visual roughly two-thirds of the slide. Keep the headline, labels and source footnote on screen. Put the rest in speaker notes. Reuse the linked report figures at their original resolution.

| Slide | Headline | Time | End |
| --- | --- | ---: | ---: |
| 1 | Explainable AI Credit Risk Assessment with Blockchain-based Auditability | 0:25 | 0:25 |
| 2 | Same decision. Different reasons. | 0:50 | 1:15 |
| 3 | How we tested explanation stability | 0:55 | 2:10 |
| 4 | RQ1 · Models agree on denial and still disagree on why | 0:55 | 3:05 |
| 5 | RQ2 · Changing the reference population changes the explanation | 0:55 | 4:00 |
| 6 | From a credit decision to a verifiable record | 1:10 | 5:10 |
| 7 | RQ3 · One on-chain write for 1,024 decisions | 0:50 | 6:00 |
| 8 | Live demo · Score and verify a credit decision | 1:35 | 7:35 |
| 9 | What an auditor can verify | 1:00 | 8:35 |

## 1. Opening · 0:25

**Visual**  
Center the full project title. Under it, place a simple diagram with one application card branching into two explanation cards. Use the team name and course as a small footer.

**On screen**  
`Super Bells`  
`One application. Two explanations?`

**Speaker notes**  
“Good morning. We are Super Bells. Suppose two credit models deny the same application. Would they give the applicant the same reason? We tested that question, then built a prototype that lets an auditor compare a disclosed decision record with the scoring and explanation rules that were committed in advance.”

## 2. Same decision. Different reasons. · 0:50

**Visual**  
Duplicate a single application card into two paths. Both end in a `Denied` badge. One highlights **Payment history**, the other **Credit utilization**. Label the graphic `Illustrative example`.

**On screen**  
`Which explanation rules were used, and when were they chosen?`

**Speaker notes**  
“Imagine receiving a credit denial. One model points to payment history. Another points to how much available credit you use. Both models reach the same decision, yet the explanations draw attention to different things. An auditor needs to know which model and which explanation settings were used for this application. If those settings can be chosen after the application is seen, the explanation can vary from one applicant to the next at the operator’s discretion. Our first task was to measure how much those choices matter. Our second was to make those choices easier to audit.”

## 3. How we tested explanation stability · 0:55

**Visual**  
Use three side-by-side diagrams. First show three model labels converging on four ranked feature bars. Next show one XGBoost block connected to two SHAP reference sets. Finally show a record and a batch feeding into a registry. Put the dataset names on a single footer line.

**On screen**  
`RQ1 · Vary the model` · `RQ2 · Vary the SHAP background` · `RQ3 · Verify and measure cost`  
`FICO HELOC · German Credit · Taiwan Credit · Give Me Some Credit`

**Speaker notes**  
“We use four public credit datasets, with FICO HELOC as the main example. For RQ1, we compare logistic regression, random forest and XGBoost candidates whose validation average precision is close to the best score. On the held-out test data, we compare the four highest-ranked SHAP features for each application. For RQ2, we keep XGBoost fixed and change its SHAP background, the reference population used to explain the score. That isolates one explanation choice. For RQ3, we test which records the registry can verify and what it costs to write them individually or in a batch.”

## 4. RQ1 · Models agree on denial and still disagree on why · 0:55

**Visual**  
Use a large `664 / 666` next to a horizontal bar. Give the small remaining segment an explicit label or callout. If more context is needed, use panel (b) of [Report Fig. 2](figures/multiplicity.pdf) as a backup.

**On screen**  
`664 / 666 had different top-four feature sets`  
`FICO HELOC · Denied by all 106 candidate fits · Validation AP tolerance 0.020`  
Source: Report Table 3.

**Speaker notes**  
“Here we look only at the 666 HELOC test profiles that every one of the 106 candidate fits denied. For 664 of those profiles, at least two models ranked different features in their top four. This group is especially informative because the decision is held constant. The disagreement is in which factors the models highlight. We also saw top-four disagreement in all four benchmarks, with different rates across datasets. For an audit, that means the decision outcome by itself leaves out the choice of model that shaped the explanation.”

## 5. RQ2 · Changing the reference population changes the explanation · 0:55

**Visual**  
Draw two bars on one zero-based percentage axis. Label the bars directly with **28.23%** and **10.77%**, plus their counts. Use [Report Fig. 3b](figures/backgrounds.pdf) as backup for the full curve.

**On screen**  
`Per-application weights · 118/418 (28.23%)`  
`One validation-selected weight vector · 45/418 (10.77%)`  
`HELOC · Share of eligible profiles where NoDelqEver left the top four · TV budget 0.10`  
Source: Report Fig. 3b and Table 4.

**Speaker notes**  
“SHAP explains a prediction relative to a reference population. In this experiment the XGBoost model stays fixed. We start from 418 denied profiles where a feature about past delinquency already appears in the top four. At the same allowed amount of background shift, the feature drops out for about 28 percent of profiles when weights are selected separately for each applicant, and about 11 percent when one set of weights is chosen on validation data. This is why our commitment includes the explanation configuration as well as the model.”

## 6. From a credit decision to a verifiable record · 1:10

**Visual**  
Make [Report Fig. 1](figures/protocol.pdf) the main visual. Reveal or highlight one column at a time. The existing figure separates off-chain processing from on-chain evidence.

**On screen**  
`Commit the configuration → Score and anchor → Verify the record`

**Speaker notes**  
“Before scoring starts, the operator registers a configuration identifier and a fingerprint of the declared model and explanation settings. When an application arrives, the app calculates a risk score and SHAP attributions, then creates a decision record in a standard format. The applicant data, explanation and audit bundle stay off-chain. The registry receives a record fingerprint or a batch root. Later, an auditor recomputes the fingerprint, checks the declared configuration, and uses a Merkle proof to confirm that a batched record belongs to the anchored batch. Under a policy of one configuration per scoring period, the auditor can check whether the disclosed configuration matches the one declared for that period. Verifying what actually ran also requires evidence from the scoring process.”

## 7. RQ3 · One on-chain write for 1,024 decisions · 0:50

**Visual**  
Show a small tree compressing many record cards into one root and then one transaction. Place the two gas figures underneath as large number cards. Avoid a linear bar chart that would make the smaller value nearly invisible.

**On screen**  
`353,638 gas per decision · Individual V2 write`  
`453.25 gas per decision · V2 batch of 1,024`  
`Anvil · Amsterdam rules · Excludes configuration registration`  
Source: Report Table 5.

**Speaker notes**  
“A Merkle tree lets us share one on-chain write across a batch while each record still has its own proof. In our Anvil benchmark under Amsterdam rules, an individual V2 write used roughly 354 thousand gas. At a batch size of 1,024, the root write averaged about 453 gas per decision. Charging one configuration registration to the same batch brings the figure to about 688 gas per decision. The savings come from spreading a single root write across many records.”

## 8. Live demo · Score and verify a credit decision · 1:35

**Visual**  
Keep the browser full screen. Use three consecutive views instead of shrinking several screenshots onto one slide. The backup assets are the [configuration screenshot](figures/dapp_config.png) and [scoring screenshot](figures/dapp_scoring.png). The scoring crop ends at the result headings. If a verification result is captured during rehearsal, keep a separate full-size backup image for it. [Open the Super Bells demo](https://finalprojectblockchaingit-fp88wdgqkrr5ymgurbw8yg.streamlit.app/).

**On screen**  
`1. Configuration match → 2. Risk score and TreeSHAP → 3. Verification`

| Demo time | Action | Speaker notes |
| --- | --- | --- |
| 0:00–0:25 | Open the configuration tab and point to the match status. | “This tab checks the declared configuration against the commitment on Sepolia. We start here because the configuration tells the auditor which rules the operator had declared.” |
| 0:25–0:55 | Load a held-out HELOC sample and score it. Point to the probability and TreeSHAP panel. | “Here is the estimated probability of the adverse outcome. The explanation panel shows which features contribute to the model output for this sample.” |
| 0:55–1:25 | Switch to public verification and load a prepared, already anchored bundle. | “For this step, I am opening a record that was anchored before the presentation. The app recomputes the evidence and compares it with the registry.” If the app shows VERIFIED, add “The disclosed record matches the commitment under the app’s verification checks.” |
| 1:25–1:35 | Pause on the result or return to the architecture figure. | “The scoring output is useful to the applicant, and the commitment gives the auditor a way to check the disclosed record later.” |

Use one Decision ID throughout only if the scored record and the prepared bundle match. Otherwise, introduce the already anchored record as a second example. If live verification is unavailable, show the archived screenshots and walk through the verification step on the architecture figure.

## 9. What an auditor can verify · 1:00

**Visual**  
Use three large boxes with sparse labels, then a small `Thank you · Q&A` footer. The boxes can reuse the model, registry and magnifying-glass shapes from earlier slides.

**On screen**  
`Measured · Explanation disagreement`  
`Verified · Consistency with the commitment`  
`Further evidence · Fairness and inference execution`

**Speaker notes**  
“Our results show that an explanation can change even when the credit outcome stays the same, and that it can change even with a fixed model if the reference population changes. The prototype gives the auditor a way to check the disclosed configuration and record against commitments made in advance or anchored after scoring, respectively. The HELOC results come from one test fold, so we report them for the benchmark we ran. Fairness and proof that the declared model actually ran require separate evidence. The contribution is a measurement of where explanation choices matter and a working audit trail for checking those choices. Thank you. We are happy to take questions.”

## Timing adjustments and backup slides

- **About 7 minutes.** Use stills on slide 8 and spend about 45 seconds on it. Shorten slides 2, 3 and 7 by about 15 seconds each. Keep slides 4–6 and the limits on slide 9.
- **About 9–10 minutes.** Add 45–60 seconds to the demo. If rehearsed, show the app’s off-chain probability-change simulation and explain the displayed MISMATCH result.
- **Backup A · Results.** Report Tables 3–4 and the full Fig. 2–3. The top four come from a signed SHAP ranking and can include non-positive contributions. The validation AP tolerance sets the comparison cohort.
- **Backup B · Benchmark and prototype.** Report Table 5. Keep the local Anvil gas experiment separate from the Sepolia prototype. The demo uses XGBoost’s native path-dependent TreeSHAP. The offline tree-model analysis uses interventional TreeSHAP.
- **Backup C · References.** Use the existing BibTeX records for Fisher et al. and Marx et al. on model multiplicity, Lundberg et al. on SHAP, Laberge et al. on background sampling, and Merkle and EIP-8037 on commitments and gas.

Sources: [Report PDF](SCFF27_SuperBells_Draft.pdf) · [Evidence map](README.md#evidence-map) · [BibTeX references](references.bib)
