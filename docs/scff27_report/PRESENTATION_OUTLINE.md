# Explainable AI Credit Risk Assessment with Blockchain-based Auditability

**Super Bells project presentation · 11 slides · 9:20 including the demo**

Follow the report in miniature: **problem · datasets · study design and pipeline · results · demo · limitations and conclusion**. Methodology and Results receive **7:40**, including the prototype demonstration. Keep each slide centered on one visual and use the speaker notes to connect it to the next finding.

| Slide | Headline | Report section | Time | End |
| --- | --- | --- | ---: | ---: |
| 1 | Explainable AI Credit Risk Assessment with Blockchain-based Auditability | Context | 0:20 | 0:20 |
| 2 | Same decision. Different reasons. | Context | 0:35 | 0:55 |
| 3 | What data did we use? | Methodology · §3.1 | 1:00 | 1:55 |
| 4 | How we tested explanation stability | Methodology · §3.2–3.4 | 0:50 | 2:45 |
| 5 | From a credit decision to a verifiable record | Methodology · §3.5 | 1:05 | 3:50 |
| 6 | Similar predictive scores on HELOC | Results · §4.1 | 0:40 | 4:30 |
| 7 | RQ1 · Same denial, different top-four features | Results · §4.2 and §4.4 | 0:55 | 5:25 |
| 8 | RQ2 · Same model, different reference population | Results · §4.3 and §4.4 | 0:55 | 6:20 |
| 9 | RQ3 · One on-chain write for 1,024 decisions | Results · §4.5 | 0:45 | 7:05 |
| 10 | Live demo · Score and verify a credit decision | Prototype demo · §4.5 | 1:30 | 8:35 |
| 11 | What an auditor can verify | Discussion · §5 | 0:45 | 9:20 |

## 1. Opening · 0:20

**Visual**

Center the full project title. Under it, place a simple diagram with one application card branching into two explanation cards. Use the team name and course as a small footer.

**On screen**

`Super Bells`

`One application. Two explanations?`

**Speaker notes**

“Good morning. We are Super Bells. Suppose two credit models deny the same application. Would they give the applicant the same reason? We tested that question, then built a prototype that lets an auditor compare a disclosed decision record with the scoring and explanation rules that were committed in advance.”

## 2. Same decision. Different reasons. · 0:35

**Visual**

Duplicate a single application card into two paths. Both end in a `Denied` badge. One highlights **Payment history**, the other **Credit utilization**. Label the graphic `Illustrative example`.

**On screen**

`Which explanation rules were used, and when were they chosen?`

**Speaker notes**

“Imagine receiving a credit denial. One model points to payment history. Another points to how much available credit you use. Both models reach the same decision, yet the explanations draw attention to different things. An auditor needs to know which model and which explanation settings were used for this application. If those settings can be chosen after the application is seen, the explanation can vary from one applicant to the next at the operator’s discretion. To see how much those choices matter, we first need a common set of credit profiles to compare.”

## 3. What data did we use? · 1:00

**Visual**

Use the comparison table as the main visual and highlight the HELOC row. The same editable table is on slide 3 of the revised PowerPoint.

**On screen**

| Dataset and role | What it measures | Profiles | Train / Val / Test | Features | Bad rate |
| --- | --- | ---: | --- | ---: | ---: |
| FICO HELOC (primary) | Risk on home equity credit lines | 5,842 | 3,739 / 935 / 1,168 | 43 encoded | 53.3% |
| Statlog German Credit (additional) | Good or bad credit risk | 1,000 | 640 / 160 / 200 | 20 raw | 30.0% |
| Taiwan Credit Card Default (additional) | Next-month card payment default | 30,000 | 21,000 / 4,500 / 4,500 | 23 | 22.1% |
| Give Me Some Credit (additional) | Serious delinquency within 2 years | 150,000 | 96,000 / 24,000 / 30,000 | 10 raw | 6.7% |

Source: Report §3.1 and Table 1.

**Speaker notes**

?Before comparing explanations, let?s look at the data. Our main example is FICO HELOC, a home equity line of credit benchmark with 5,842 profiles and 43 encoded features. These features describe aspects of a credit profile such as its history and delinquency. HELOC is also the dataset used in the scoring demo. We use the other three as additional benchmarks to test whether model disagreement and SHAP background sensitivity appear in other credit settings. German Credit gives us a smaller, mixed-attribute benchmark. Taiwan tests next-month credit card default. Give Me Some Credit tests the pattern at a larger scale with a lower adverse-outcome rate. For HELOC, we train on 3,739 profiles, choose models and thresholds on validation data, and evaluate on 1,168 held-out profiles. The positive class, labelled Bad, represents adverse credit risk. A denial in this study means the model predicts that class at its classification threshold.?

**Transition**

?With the data split defined, we can ask whether comparable models agree on explanations.?

## 4. How we tested explanation stability · 0:50

**Visual**

Use three side-by-side diagrams. First show three model labels converging on four ranked feature bars. Next show one XGBoost block connected to two SHAP reference sets. Finally show a record and a batch feeding into a registry. Use the same model and background symbols on the result slides.

**On screen**

`RQ1 · Vary the model` · `RQ2 · Vary the SHAP background` · `RQ3 · Verify and measure cost`

`FICO HELOC · German Credit · Taiwan Credit · Give Me Some Credit`

**Speaker notes**

“For RQ1, we compare logistic regression, random forest and XGBoost candidates whose validation average precision is close to the best score. We call this the Rashomon set. On the held-out test data, we compare the four highest-ranked SHAP features for each application. For RQ2, we keep XGBoost fixed and change its SHAP background, the reference population used to explain the score. That isolates one explanation choice. For RQ3, we compare the cost of writing records individually or in a batch. The architecture on the next slide shows what those writes represent.”

## 5. From a credit decision to a verifiable record · 1:05

**Visual**

Make [Report Fig. 1](figures/protocol.pdf) the main visual. Reveal or highlight one column at a time. The existing figure separates off-chain processing from on-chain evidence.

**On screen**

`Commit the configuration → Score and anchor → Verify the record`

**Speaker notes**

“Before scoring starts, the operator registers a configuration identifier and a fingerprint of the declared model and explanation settings. The commitment fixes what an auditor should expect to see. When an application arrives, the app calculates a risk score and SHAP attributions, then creates a decision record in a standard format. The applicant data, explanation and audit bundle stay off-chain. The registry receives a record fingerprint or a batch root. Later, an auditor recomputes the fingerprint, checks the declared configuration, and uses a Merkle proof to confirm that a batched record belongs to the anchored batch. Under a policy of one configuration per scoring period, the auditor can check whether the disclosed configuration matches the one declared for that period. Verifying what actually ran also requires evidence from the scoring process.”

**Transition**

?Now that we know what the system records, let?s see why those choices matter in the experiments.?

## 6. Similar predictive scores on HELOC · 0:40

**Visual**

Show three aligned number cards or a dot plot with direct labels. Use only HELOC test average precision. Leave the full predictive performance table in the appendix.

**On screen**

`HELOC · Test average precision`

`Logistic Regression 0.7990 · Random Forest 0.7981 · XGBoost 0.7995`

Source: Report §4.1 and Table 2(a).

**Speaker notes**

?The three HELOC baselines have very similar held-out average precision. The paired intervals for the XGBoost differences include zero. That makes this a useful comparison: similar aggregate performance still leaves open the question of whether models highlight the same features for a particular applicant. Next, we compare explanations across a wider set of candidate fits.?

**Transition**

?Let?s look at the profiles where every candidate in the comparison agreed on the denial.?

## 7. RQ1 · Same denial, different top-four features · 0:55

**Visual**

Use a large `664 / 666` next to a horizontal bar. Give the small remaining segment an explicit label or callout. If more context is needed, use panel (b) of [Report Fig. 2](figures/multiplicity.pdf) as a backup.

**On screen**

`664 / 666 had different top-four feature sets`

`FICO HELOC · Denied by all 106 candidate fits · Validation AP tolerance 0.020`

Source: Report Table 3.

**Speaker notes**

“Here we look only at the 666 HELOC test profiles that every one of the 106 candidate fits denied. For 664 of those profiles, at least two models ranked different features in their top four. This group is especially informative because the decision is held constant. The disagreement is in which factors the models highlight. We also saw top-four disagreement in all four benchmarks, with different rates across datasets. For an audit, that means the decision outcome by itself leaves out the choice of model that shaped the explanation.”

**Transition**

?Could the explanation still change if we kept the model fixed??

## 8. RQ2 · Same model, different reference population · 0:55

**Visual**

Draw two bars on one zero-based percentage axis. Label the bars directly with **28.23%** and **10.77%**, plus their counts. Use [Report Fig. 3b](figures/backgrounds.pdf) as backup for the full curve.

**On screen**

`Per-application weights · 118/418 (28.23%)`

`One validation-selected weight vector · 45/418 (10.77%)`

`HELOC · Share of eligible profiles where NoDelqEver left the top four · TV budget 0.10`

Source: Report Fig. 3b and Table 4.

**Speaker notes**

“SHAP explains a prediction relative to a reference population. In this experiment the XGBoost model stays fixed. We start from 418 denied profiles where a feature about past delinquency already appears in the top four. At the same allowed amount of background shift, the feature drops out for about 28 percent of profiles when weights are selected separately for each applicant, and about 11 percent when one set of weights is chosen on validation data. This is why our commitment includes the explanation configuration as well as the model.”

**Transition**

?These results explain why the pipeline commits both the model and its explanation settings. The next question is what it costs to anchor the records.?

## 9. RQ3 · One on-chain write for 1,024 decisions · 0:45

**Visual**

Show a small tree compressing many record cards into one root and then one transaction. Place the two gas figures underneath as large number cards. Avoid a linear bar chart that would make the smaller value nearly invisible.

**On screen**

`353,638 gas per decision · Individual V2 write`

`453.25 gas per decision · V2 batch of 1,024`

`Anvil · Amsterdam rules · Excludes configuration registration`

Source: Report Table 5.

**Speaker notes**

“A Merkle tree lets us share one on-chain write across a batch while each record still has its own proof. In our Anvil benchmark under Amsterdam rules, an individual V2 write used roughly 354 thousand gas. At a batch size of 1,024, the median root-write gas divided by 1,024 was about 453 gas per decision. Charging one configuration registration to the same batch brings the figure to about 688 gas per decision. The savings come from spreading a single root write across many records.”

## 10. Live demo · Score and verify a credit decision · 1:30

**Visual**

Keep the browser full screen. Use three consecutive views instead of shrinking several screenshots onto one slide. The backup assets are the [configuration screenshot](figures/dapp_config.png) and [scoring screenshot](figures/dapp_scoring.png). The scoring image shows the 70.45% Bad-class score and the full TreeSHAP panel. If a verification result is captured during rehearsal, keep a separate full-size backup image for it. [Open the Super Bells demo](https://finalprojectblockchaingit-fp88wdgqkrr5ymgurbw8yg.streamlit.app/).

**On screen**

`1. Configuration match → 2. Risk score and TreeSHAP → 3. Verification`

| Demo time | Action | Speaker notes |
| --- | --- | --- |
| 0:00–0:25 | Open the configuration tab and point to the match status. | “This tab checks the declared configuration against the commitment on Sepolia. We start here because the configuration tells the auditor which rules the operator had declared.” |
| 0:25–0:55 | Load a held-out HELOC sample and score it. Point to the probability and TreeSHAP panel. | “Here is the estimated probability of the adverse outcome. The explanation panel shows which features contribute to the model output for this sample.” |
| 0:55–1:25 | Switch to public verification and load a prepared, already anchored bundle. | “For this step, I am opening a record that was anchored before the presentation. The app recomputes the evidence and compares it with the registry.” If the app shows VERIFIED, add “The disclosed record matches the commitment under the app’s verification checks.” |
| 1:25–1:35 | Pause on the result or return to the architecture figure. | “The scoring output is useful to the applicant, and the commitment gives the auditor a way to check the disclosed record later.” |

Use one Decision ID throughout only if the scored record and the prepared bundle match. Otherwise, introduce the already anchored record as a second example. If live verification is unavailable, show the archived screenshots and walk through the verification step on the architecture figure.

## 11. What an auditor can verify · 0:45

**Visual**

Use three large boxes with sparse labels, then a small `Thank you · Q&A` footer. The boxes can reuse the model, registry and magnifying-glass shapes from earlier slides.

**On screen**

`Measured · Explanation disagreement`

`Verified · Consistency with the commitment`

`Further evidence · Fairness and inference execution`

**Speaker notes**

“Our results show that an explanation can change even when the credit outcome stays the same, and that it can change even with a fixed model if the reference population changes. The prototype lets an auditor compare the disclosed configuration with the earlier commitment and the decision record with its later anchor. The HELOC results come from one test fold, so we report them for the benchmark we ran. Fairness and proof that the declared model actually ran require separate evidence. The contribution is a measurement of where explanation choices matter and a working audit trail for checking those choices. Thank you. We are happy to take questions.”

## Update the existing PowerPoint

Keep the title and problem slides. Insert the dataset slide before the existing methods slide. Move the architecture diagram ahead of the results, then add the HELOC baseline score cards as a bridge into RQ1. Keep the current RQ1, RQ2 and gas visuals. Replace the scoring backup with the new Fig. 5 and keep the existing result tables and bibliography after the closing slide.

- **About 7 minutes.** Cover the data in 40 seconds, shorten baseline scores to 15 seconds, use about 35 seconds for the demo with prepared images, and shorten the pipeline and methods by 30 seconds combined. Keep the RQ1/RQ2 examples and the audit limits.
- **About 9–10 minutes.** Use the full script. If the demo was rehearsed, use up to 30 extra seconds to show the simulated MISMATCH result.
- **Appendix.** Keep the full dataset splits and predictive metrics, the cross-dataset disagreement table, the gas benchmark and the selected bibliography. Explain during Q&A that the live demo uses native path-dependent TreeSHAP while the offline tree experiments use interventional TreeSHAP.

Sources: [Report PDF](SCFF27_SuperBells_Draft.pdf) · [Evidence map](README.md#evidence-map) · [BibTeX references](references.bib)
