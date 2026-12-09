---
title: "Reliability and Latency of Monitoring-to-Oversight Chains for Remote CO₂ Injection Facilities"
subtitle: "Project Technical Design Manual"
date: "Regulatory status verified December 9, 2026"
---

# 1. Project Specification

This manual is the complete technical specification for one computational research project. Its finished form is a reproducible research repository, a scientific preprint, and a formal regulatory comment. Section 1 specifies the project (A: identity and significance; B: methodology; C: data and references; D: codebase; E: experiments; F: validation and limitations; G: preprint; H: regulatory comment; I: final artifacts). Section 2 sets the scientific standards the work must meet. Section 3 defines the deliverable architecture.

**Conventions.** Every statement of regulatory status was verified from the Federal Register, Regulations.gov, agency web pages or docket documents on November 23, 2026, and must be re-verified on the day any comment is submitted. Sources marked **[verify]** were identified but not confirmed (DOI not resolved, document not read, or URL not tested); they must be confirmed before use, and may not be cited until they are. Facts drawn from secondary sources are labeled as such. Numbers quoted from Federal Register documents were read from text extractions and must be checked against the official PDF before they are quoted in a manuscript or comment. All scenario parameters not taken from a cited source are hypothetical and are labeled as such in code, figures and text.


## 1.A Project identity and research significance

**Manuscript title.** *Time to awareness: a stochastic reliability framework for monitoring, telemetry, inspection and reporting chains at remote geologic CO₂ injection facilities*

**Agency and docket.** U.S. Environmental Protection Agency, Office of Water. Docket EPA-HQ-OW-2026-4588.

**Verified proceeding.** "Alaska Underground Injection Control (UIC) Program; Class VI Primacy," proposed rule and notice of public hearing, FR Doc. 2026-22085, published October 29, 2026, at 91 FR 68091 (starting page per EPA's Alaska notice page; end page to be confirmed), FRL 13424-01-OW. EPA proposes to approve Alaska's SDWA §1422 application for Class VI primacy, excluding Indian country and areas of exclusive federal jurisdiction, administered by the **Alaska Oil and Gas Conservation Commission (AOGCC)**, and to add a new 40 CFR 147.100 (redesignating existing §§147.100–147.104). Incorporated state law: AS 41.06.105–41.06.210 "Carbon Storage and Injection" (enacted by HB 50, 2024; excluding AS 41.06.140 and 41.06.150(b)); AS 31.05.005–31.05.170; 20 AAC 25.442, 25.444, 25.990(79)–(83) and 20 AAC 25.1000–25.1900 (Article 9 "Carbon Storage," effective April 18, 2026). Alaska's complete application was filed May 22, 2026. EPA continues to administer Classes I, III, IV and V in Alaska; Alaska has held Class II primacy since 1986.

**Status (verified December 9, 2026).** Open. Federal Register API: proposed rule, 91 FR 68091, published October 29, 2026, comments close **December 14, 2026**; Regulations.gov document **EPA-HQ-OW-2026-4588-0001** shows an active Comment button and the DATES section reads "Comments must be received on or before December 14, 2026." No final rule. The published text (Section V.A) still refers to "Docket No. EPA-HQ-OW-2026-4855," a transposition of EPA-HQ-OW-2026-4588; this is a correction item for the comment. Comments cite EPA-HQ-OW-2026-4588. Docket supporting documents include the Program Description (EPA-HQ-OW-2026-4588-0010), the unsigned MOA (-0008), Alaska Statutes and Regulations (-0009, -0014), the Class VI crosswalk (-0012), public participation (-0011) and the Attorney General statement (-0006).

**Submission.** Regulations.gov only, through the Comment button on document EPA-HQ-OW-2026-4588-0001, category "Public Comment(s)".

**Scope of EPA's decision.** Program equivalence and adequacy under 40 CFR part 145 (145.11–145.13; 145.23 program description including staffing and funding; 145.24; 145.25 memorandum of agreement with Region 10) and stringency relative to 40 CFR 146.81–146.95. The notice makes generic findings and reports no staffing numbers, inspection frequencies or budget figures. A state-level comment by the Center for Biological Diversity opposed primacy on funding and oversight grounds; AOGCC's response is posted on its CCUS page. Docket references include AOGCC's program description (May 22, 2026), the Attorney General statement (May 19, 2026), the governor's letter (May 21, 2026), an undated MOA, and AOGCC's statutes-and-regulations and public-participation submissions.

**Federal provisions most relevant to monitoring-system reliability.** 40 CFR 146.88(e) (continuous monitoring devices; alarms and automatic shut-off systems for onshore wells); 146.89 (mechanical integrity testing, including continuous annulus pressure monitoring); 146.90(b) (continuous recording of injection pressure, rate and volume, and annulus pressure); 146.91(a) (semi-annual reports), 146.91(c) (24-hour reporting of specified events, including automatic shutdown and loss of mechanical integrity) and 146.91(e) (electronic reporting). The Article 9 analogs must be identified section by section from 20 AAC 25 and AOGCC's program description.

**Distinctness from Project 6.** Project 6 models subsurface physics and asks what a pressure measurement can reveal about the pressure front. This project holds the physical signal fixed and models the *observing and oversight system*: sensors, data loggers, power, telemetry, operator alarm handling, inspection visits and regulatory data review. Its outputs are probabilities and latency distributions for an anomaly becoming known to the operator and to the regulator. There is no shared code.

**Exact regulatory question.** Does Alaska's program description, with its regulations and MOA, describe monitoring, reporting and oversight arrangements (including AOGCC's capacity to receive and review continuous-monitoring data and to inspect remote facilities) adequate to meet the federal requirements and §145.23's staffing and funding expectations?

**Scientific problem.** Regulatory requirements specify what must be monitored and reported, and within what time once an event is known, but the probability that an operational anomaly is observed and reported promptly depends on the reliability of a chain of components and procedures. Remote facilities can face longer repair and inspection logistics; whether this matters quantitatively depends on component reliability, redundancy and the architecture of data flow. No published framework, to the project's present knowledge, computes "time to awareness" distributions for Class VI monitoring chains **[confirm by documented literature search]**.

**Central research question.** For defined monitoring architectures and operational assumptions, what are the distributions of time from the onset of an injection-related anomaly to (a) automatic protective action, (b) operator awareness and (c) regulator awareness; which component reliabilities, redundancies, repair logistics and review intervals control these distributions; and how much do redundancy and data-access protocols change them?

**Original contribution.**

1. A semi-Markov reliability model of a Class VI monitoring-to-oversight chain, with common-cause failures, phase-type repair times reflecting access logistics, store-and-forward buffering, and alarm-handling and review processes.
2. Exact computation (where Markovian) and discrete-event simulation (in general) of time-to-awareness distributions, unavailability, and probability of missed 24-hour reporting windows for a catalogue of architectures.
3. Global sensitivity analysis distinguishing parameters that are design choices (redundancy, buffering, telemetry diversity), operating choices (inspection and review intervals) and environmental or logistical conditions (repair access times).

**Independent value.** The method applies to any remote continuous-monitoring regime (methane continuous monitoring, pipeline SCADA, dam instrumentation, groundwater monitoring).

**Relationship to the decision.** EPA must find that the state program and the state's resources are adequate. Quantitative evidence on which oversight arrangements materially affect detection latency informs what the program description and MOA should document; it does not presuppose that Alaska facilities will suffer particular failures.

**Chain of relevance.** Question (how quickly do anomalies become known under realistic reliability?) → semi-Markov chain + simulation + sensitivity → latency distributions and controlling parameters by architecture → 146.88(e), 146.90(b), 146.91(c),(e) analogs and 145.23/145.25 → recommendations on documentation of data access, review and inspection arrangements, determined by results.

## 1.B Mathematical and computational methodology

**B.1 System structure.** The chain comprises: downhole pressure/temperature gauges (DPG); surface injection pressure, rate and annulus pressure transmitters (SPT); local programmable logic and automatic shut-off (SIS); data logger with local storage of capacity \(B\) hours; power supply (grid, or solar–battery–generator hybrid); telemetry (one or two independent paths: satellite, cellular, licensed radio, fiber); operator control room with alarm handling; regulatory data access (real-time portal, periodic electronic submission, or report-only); and inspection visits. Each component \(i\) alternates between up and down states with failure rate \(\lambda_i\) (or a Weibull hazard for wear-out components) and repair-time distribution \(G_i\).

**B.2 Repair logistics.** Repair of components requiring a site visit has time \(T_{\mathrm{rep}}=T_{\mathrm{detect}}+T_{\mathrm{mobilize}}+T_{\mathrm{access}}(s)+T_{\mathrm{fix}}\), where \(T_{\mathrm{access}}\) depends on access state \(s\) (for example road-accessible; seasonal access; aircraft-dependent), modeled as a Markov-modulated process whose states and transition rates are explicit scenario parameters. Values are not assumed for Alaska; the model is run over documented ranges, and any Alaska-specific logistics parameter must be supported by a cited source (for example AOGCC inspection practice described in the program description or AOGCC Class II inspection records), otherwise it is labeled hypothetical. Downhole gauge replacement requires a workover and is modeled as a long-duration repair with an explicit distribution.

**B.3 Anomaly process and detection logic.** Anomalies of type \(a\) (injection pressure exceeding the permit limit; loss of annulus pressure indicating mechanical-integrity loss; unexpected pressure change in a monitoring zone) arrive as a Poisson process (rates treated as scaling parameters; results are reported conditional on an anomaly occurring, so absolute anomaly frequencies are not needed). Each anomaly produces a signal of duration \(D_a\) (persistent or transient). Detection requires the relevant sensor to be up during the signal (or the signal to persist until repair), and awareness requires the data path to deliver the observation to the operator (immediately if telemetry is up; on restoration if buffered and \(B\) not exceeded; at the next visit otherwise). Regulator awareness occurs by the earliest of: operator report (within the 24-hour requirement after operator awareness, with a compliance-probability parameter), real-time data access plus regulatory review cadence, or inspection.

**B.4 Exact analysis.** For exponential failures and phase-type repairs, the system is a continuous-time Markov chain on the product state space (reduced by independence and lumping). Steady-state unavailabilities \(\pi\) solve \(\pi Q=0\). Time-to-awareness for an anomaly arriving in state \(x\) is a first-passage time to the absorbing "aware" set in an augmented chain; its distribution is phase-type,
\[
F(t)=1-\boldsymbol\alpha\,e^{\mathbf{T}t}\mathbf{1},
\]
with \(\boldsymbol\alpha\) the state distribution at anomaly arrival (the PASTA property gives \(\boldsymbol\alpha=\pi\) restricted appropriately) and \(\mathbf{T}\) the transient generator. Matrix exponentials via `scipy.linalg.expm` and uniformization for large chains.

**B.5 Simulation.** A discrete-event simulator (`simpy` or a custom event queue) handles Weibull hazards, deterministic inspection and review schedules, buffer overflow, and non-Markov repairs. It is verified against B.4 on Markovian configurations.

**B.6 Common-cause failures and automatic shut-off.** Redundant components use a beta-factor model (\(\lambda_{CCF}=\beta\lambda\)). The automatic shut-off function's average probability of failure on demand uses the IEC 61508/61511 low-demand relations (e.g., 1oo1: \(\mathrm{PFD_{avg}}\approx\lambda_{DU}T_{\mathrm{PT}}/2\); 1oo2 with common cause: \(\approx(\lambda_{DU}T_{\mathrm{PT}})^2/3+\beta\lambda_{DU}T_{\mathrm{PT}}/2\)), checked against the simulator, with proof-test interval \(T_{\mathrm{PT}}\) as a parameter.

**B.7 Metrics.** Per architecture and scenario: probability of operator awareness within 1 h, 24 h, 7 d; probability of regulator awareness within 24 h, 30 d, 6 months; mean and 95th-percentile latencies; fraction of time each monitored variable is unobserved; probability that an event requiring 24-hour reporting is not known to the operator within 24 hours; SIS PFD.

**B.8 Sensitivity.** Sobol indices (Saltelli sampling on the simulator or exact Markov evaluator) over failure rates (log-uniform within source-supported ranges), repair logistics, buffer size, inspection and review intervals, CCF β, and reporting compliance. Parameters grouped as design, operation and environment, with group Sobol indices.

## 1.C Data and scientific references

| Source | Identifier | Use | Limitations |
|---|---|---|---|
| Proposed rule | FR Doc 2026-22085; 91 FR 68091; https://www.federalregister.gov/documents/2026/10/29/2026-22085/alaska-underground-injection-control-uic-program-class-vi-primacy ; public-inspection PDF https://public-inspection.federalregister.gov/2026-22085.pdf | Scope; incorporated law | Generic findings only |
| Alaska Class VI primacy application (program description) | https://www.commerce.alaska.gov/web/Portals/18/pub/Events/Public%20Hearings/2026/2026-05-14/Alaska%20Class%20VI%20UIC%20Primacy%20Application.pdf | AOGCC staffing, inspection practice, data systems, Article 9 section mapping | Not yet read; must be read before parameterizing oversight |
| AOGCC CCUS page (comments and responses) | https://www.commerce.alaska.gov/web/aogcc/ccus | State-level comments on oversight capacity | Positions of commenters, not evidence |
| 20 AAC 25 Article 9; AS 41.06 | Alaska Administrative Code and Statutes **[verify URLs]** | Rule text | Must be read directly |
| 40 CFR 146.88–146.91; part 145 | eCFR | Federal requirements | — |
| NUREG/CR-6928 industry-average component reliability (2020 update) | https://nrcoe.inl.gov/AvgPerf ; OSTI https://www.osti.gov/biblio/1847110 | Failure rates and uncertainty for transmitters, valves, logic, power components | Nuclear-grade components; used as priors with documented transfer assumptions |
| IEC 61508 / IEC 61511 | Standards (proprietary) | PFD formulas | Formulas also in open literature |
| Permanent downhole gauge reliability studies (e.g., Frota & Destro, SPE paper on Campos Basin PDG reliability) | **[locate and verify]** | DPG survival functions | Offshore context |
| Telemetry availability specifications (satellite and cellular service-level data) | **[locate primary sources; otherwise parameter ranges labeled hypothetical]** | Telemetry availability | Vendor data |
| EPA Class VI Testing and Monitoring guidance; Recordkeeping, Reporting and Data Management guidance | EPA Class VI hub **[verify]** | Monitoring practice, electronic reporting (GSDT) | Guidance |
| Public Class VI permits' testing and monitoring plans | EPA permit tracker **[verify]** | Realistic architectures (instrument redundancy, alarm set points) | — |

**References.** Rausand, M., & Høyland, A. (2004). *System Reliability Theory: Models, Statistical Methods, and Applications* (2nd ed.). Wiley **[verify]**. Neuts, M. F. (1981). *Matrix-Geometric Solutions in Stochastic Models*. Johns Hopkins University Press (phase-type distributions) **[verify]**. Hauge, S., et al. PDS method handbook (SINTEF) for SIS reliability with CCF **[verify availability]**. Jenkins, Chadwick & Hovorka (2015) as in Project 6 (monitoring practice context).

## 1.D Research codebase specification

Repository `remote-monitoring-reliability`, package `remotemon`.

| Module | Function |
|---|---|
| `remotemon.components` | Component definitions, hazards, repair-time distributions, source metadata |
| `remotemon.architecture` | Declarative YAML architectures (series/parallel, buffering, paths), compiled to models |
| `remotemon.markov` | CTMC construction, lumping, steady state, phase-type first-passage distributions |
| `remotemon.des` | Discrete-event simulator with schedules and non-Markov repairs |
| `remotemon.sis` | PFD calculations with CCF |
| `remotemon.metrics` | Latency and awareness metrics |
| `remotemon.sensitivity` | Grouped Sobol analysis |

Libraries: NumPy, SciPy, simpy, networkx (architecture graphs), SALib, matplotlib, pydantic, pytest, hypothesis.

Tests: two-state component availability \(\mu/(\lambda+\mu)\); series and parallel system availability formulas; phase-type distribution of a known chain; DES agrees with CTMC within Monte Carlo error; PFD formulas match DES estimates for long horizons; latency monotone non-increasing in added redundancy (property test).

Network hosts required: nrcoe.inl.gov, www.osti.gov, www.commerce.alaska.gov, www.epa.gov.

## 1.E Computational experiments

| # | Varied | Output | Purpose | Criteria |
|---|---|---|---|---|
| E1 | Architecture catalogue A1–A8 (single vs redundant DPG/SPT; one vs two telemetry paths; buffer size; power redundancy) | Awareness probabilities and latencies | Effect of design redundancy | Differences with intervals |
| E2 | Repair-access scenarios (access-state processes) | Same | Effect of logistics, explicitly parameterized | Response surfaces |
| E3 | Regulatory data access (real-time, monthly, semi-annual report only) and review cadence | Regulator awareness latency | Value of data-access protocols | Ratio of 95th-percentile latencies |
| E4 | Inspection frequency | Latency for anomalies missed by instruments | Role of inspection | Curves |
| E5 | Proof-test interval, CCF β | SIS PFD | Automatic shut-off reliability | PFD vs interval |
| E6 | All parameters (grouped Sobol) | Key metrics | Design vs operation vs environment | Group indices |
| E7 | Transient vs persistent anomaly durations | Missed-detection probability | Interaction of signal duration and outages | Probability curves |

**Competing outcomes.** Redundancy may dominate latency outcomes (making architecture the key documentation item), or review and access protocols may dominate regulator awareness irrespective of field redundancy, or logistics may dominate only for transient anomalies. Results determine which oversight elements are quantitatively material.

## 1.F Validation and limitations

1. *Numerical correctness*: closed-form checks; CTMC–DES agreement; convergence of simulation estimates.
2. *Model verification*: reproduction of textbook reliability examples; IEC PFD formulas.
3. *Empirical validity*: limited by public data on Class VI monitoring-system performance. If public records of Class II or Class VI monitoring outages or reporting timeliness can be compiled (e.g., from AOGCC or EPA permit annual reports), use them to test plausibility of availability assumptions; otherwise state that the model is a verified model of stated assumptions.
4. *Regulatory applicability*: findings speak to what documentation and arrangements bear on program adequacy, not to any facility's performance and not to an assumption that Alaska facilities will experience particular failures.

## 1.G Scientific preprint

**Title.** *Time to awareness: a stochastic reliability framework for monitoring, telemetry, inspection and reporting chains at remote geologic CO₂ injection facilities.*

**Target venues.** *Reliability Engineering & System Safety*; *International Journal of Greenhouse Gas Control*. Preprint on arXiv (stat.AP or eess.SY).

**Structure.** Abstract; 1 Introduction (Class VI monitoring and reporting requirements; reliability of monitoring systems; gap); 2 Methods (system structure; logistics model; anomaly and detection logic; CTMC and phase-type analysis; DES; SIS PFD; metrics; sensitivity); 3 Results (architecture comparison; logistics; data access; inspection; SIS; sensitivity; anomaly duration); 4 Discussion; 5 Limitations; 6 Conclusions. *Figures*: (1) chain schematic; (2) CTMC–DES verification; (3) awareness CDFs by architecture; (4) latency vs repair access; (5) regulator-awareness latency vs data-access protocol; (6) SIS PFD vs proof-test interval; (7) grouped Sobol indices; (8) missed-detection vs anomaly duration. *Tables*: component parameters with sources; architecture catalogue; headline metrics; sensitivity results. *SI*: generator matrices, lumping proofs, simulation verification.

## 1.H Formal regulatory comment

**Proceeding and route.** Docket EPA-HQ-OW-2026-4588, document EPA-HQ-OW-2026-4588-0001, via Regulations.gov by December 14, 2026.

**Issues within EPA's decision.** Whether the program description, regulations and MOA demonstrate adequate arrangements and capacity for continuous-monitoring oversight, 24-hour reporting, electronic reporting and inspection (145.23, 145.25; Article 9 analogs of 146.88(e), 146.90(b), 146.91(c),(e)); docket-number and codification errors.

**Findings that could support recommendations (determined by results).** If E3 shows regulator-awareness latency is dominated by data-access protocol, a recommendation that EPA's final action or the MOA document how AOGCC will access and review continuous-monitoring data. If E1–E2 show redundancy and buffering materially change operator-awareness probabilities under plausible logistics, a recommendation that the program description state how monitoring-plan review will address data-path redundancy for remote sites. If results show these factors are not material, the comment states so. All recommendations are framed as program-adequacy documentation, within EPA's authority in this action.

**Structure.** Identification; summary; provisions at issue; methods; findings with Figures 3, 5, 7; recommendations; corrections; limitations; references; technical attachment.

## 1.I Final artifacts

Repository `remote-monitoring-reliability`; component-parameter dataset with sources; architecture catalogue; results; eight figures, four tables; manuscript (LaTeX, PDF, DOCX) and SI; comment (DOCX, PDF) with technical attachment.

# 2. Scientific Standards

The standards in this section apply to every part of this project. Where Section 1 is more specific, Section 1 governs.

## 2.1 Computational reproducibility

1. **Single-command reproduction.** Every repository exposes one entry point (`make all`, or `python -m remotemon.pipeline run --config configs/paper.yaml`) that regenerates every number, table and figure in the manuscript and the comment attachments from raw inputs. A second target (`make quick`) runs a reduced configuration (fewer Monte Carlo replicates, coarser grids) for continuous integration and must finish on a laptop.
2. **Pinned environments.** Python ≥ 3.11. Dependencies are declared in `pyproject.toml` and locked (`uv.lock` or `conda-lock.yml`). A `Dockerfile` or `environment.yml` reproduces the environment. Solvers external to Python (HiGHS, AERMOD, AERMET) are pinned by version and checksum, and the build fetches them by script.
3. **Seeded randomness.** All stochastic code takes an explicit `numpy.random.Generator`. Seeds are stored in the configuration file and written into every output's metadata. Parallel Monte Carlo uses `SeedSequence.spawn` so results do not depend on worker count.
4. **Configuration as data.** Every experiment is a YAML file under `configs/` validated by a schema (pydantic). No parameter that appears in the manuscript may be hard-coded in a module.
5. **Output provenance.** Each output file (Parquet, NetCDF, CSV, PNG/PDF) carries or is accompanied by a JSON sidecar recording the git commit, configuration hash, input-data checksums, package versions and seed.
6. **Deterministic figures.** Figures are produced only by scripts in `figures/` reading saved results, never by notebooks with hidden state. Fonts and styles are fixed in a shared `matplotlibrc`.

## 2.2 Numerical validation

Each project separates four levels of evidence, and each manuscript reports them separately:

| Level | Question | Typical evidence |
|---|---|---|
| Numerical correctness | Does the code compute what the equations say? | Unit tests, analytical solutions, conservation and identity checks, convergence under refinement, solver optimality certificates |
| Model verification | Do the equations represent the intended conceptual model? | Comparison with independent implementations or published benchmark cases; limiting-case behavior; dimensional analysis |
| Empirical validity | Does the model reproduce observations of the real system? | Out-of-sample comparison with measured data where any exist; otherwise explicitly stated as not established |
| Regulatory applicability | Does the result bear on the decision the agency is actually making? | Mapping from result to a specific provision, question or criterion in the docket |

Minimum requirements for all projects:

- Monte Carlo estimators report standard errors and the replicate count is chosen so that the Monte Carlo standard error of every reported headline quantity is below 2% of its value (or a stated absolute tolerance), demonstrated by a convergence plot in the supporting information.
- Discretized solvers report a grid- or time-step-refinement study with the observed order of convergence.
- Optimization models report solver status, optimality gap (MILP gap ≤ 0.1% unless stated) and verify primal feasibility of the returned solution with an independent check.
- Units are carried with `pint` in input parsing and checked by dimensional tests at module boundaries; core numerical kernels may operate on plain arrays in SI units.
- Property-based tests (`hypothesis`) cover invariants (non-negativity, monotonicity in a parameter where theory requires it, conservation).

## 2.3 Source reliability and hierarchy

Sources are ranked and the rank is recorded in the bibliography database:

1. Statute, regulation (eCFR), and Federal Register documents; docket documents (technical support documents, supporting statements, memoranda to the docket).
2. Agency datasets with documented methodology (EPA AQS, EIA-930, PHMSA incident data, EMTS, AP-42, USGS).
3. Peer-reviewed literature and recognized technical standards (NFPA, IEC, API, ASTM).
4. National-laboratory and government technical reports (NREL, LBNL, Sandia, GAO, OIG, CRS).
5. Grey literature from trade associations, advocacy organizations and consultancies, used only to locate primary sources or to represent stakeholder positions, never as the sole basis of a quantitative parameter.

A parameter taken from rank-5 material must be flagged in the parameter table and included in the sensitivity analysis.

## 2.4 Data provenance

- Raw downloaded files are stored unmodified under `data/raw/` (or fetched on demand by `scripts/fetch_data.py` when licensing or size forbids redistribution), with a `data/MANIFEST.yaml` recording source organization, URL, retrieval date, SHA-256 checksum, license or terms of use, and the exact query parameters used.
- All transformations from raw to analysis-ready data are code in `src/remotemon/data/` and are idempotent. No manual spreadsheet edits.
- Synthetic data are generated only by code, stored under `data/synthetic/`, and every synthetic file name and metadata record carries the word `synthetic`. Figures based on synthetic data say so in the caption.
- Values digitized or transcribed from documents (tables in a Federal Register notice, a technical support document, a figure in a paper) are stored in `data/transcribed/` with a citation to page and table, and are double-entered and reconciled by a test that compares the two entries.

## 2.5 Citation accuracy

- Every reference is held in a single BibTeX file per repository. Every DOI is resolved through doi.org and the resolved metadata (title, authors, year, venue) is checked against the entry by a script (`scripts/check_refs.py`) that queries Crossref; mismatches fail the build.
- Federal Register documents are cited by volume, page, date and FR document number; regulations by CFR section and the eCFR "current as of" date; docket documents by their Regulations.gov document ID or FERC eLibrary accession number.
- A reference is cited only for a claim it actually supports. Statements in this manual marked **[verify]** identify sources that must be located and checked before use; they may not be cited until verified.
- No preprint DOI, journal acceptance or review status is stated unless it exists.

## 2.6 Statistical rigor

- Uncertainty is propagated, not appended: reported quantities are accompanied by intervals derived from the uncertainty model (parametric distributions, bootstrap, or posterior), with the interval type stated.
- Global sensitivity analysis uses variance-based Sobol indices (Saltelli estimator with Jansen formulas, implemented with `SALib`) when inputs are independent and the model is cheap enough for N(k+2) evaluations with N ≥ 2¹²; otherwise Morris elementary effects for screening followed by Sobol indices on the retained factors. Bootstrap confidence intervals on indices are reported.
- Hypothesis tests are pre-specified in the configuration, with multiplicity controlled (Holm or Benjamini–Hochberg as stated) when more than one comparison supports a single claim.
- Rare-event probabilities below 10⁻³ are estimated with variance reduction (importance sampling or subset simulation) or analytically, never by naive Monte Carlo with too few events. The number of observed events behind each estimate is reported.
- Distributions fitted to data report goodness of fit (Anderson–Darling or a likelihood-based comparison) and the effect of the distributional choice on headline results is tested.

## 2.7 Professional manuscript preparation

- Manuscripts are written in LaTeX (`revtex4-2` or `elsarticle` class, per the intended venue) with a single notation table per paper, SI units, and equations numbered. Every number in the text is generated by the pipeline into `paper/generated/values.tex` as LaTeX macros, so prose and results cannot drift apart. A test fails if any macro is undefined or stale.
- Figures are vector PDF with embedded fonts, colorblind-safe palettes (Okabe–Ito or viridis family), labeled axes with units, and captions that state the data basis (observed, modeled, synthetic, hypothetical scenario).
- Editable output: the LaTeX source plus a DOCX produced with `pandoc` from the same source. PDF output: compiled with `latexmk`.
- Author contributions, funding and competing-interest statements follow venue conventions. Acknowledgments name only people and organizations that contributed.
- Target venues are suggested in each project specification; the manuscript must also stand alone as a preprint (arXiv physics.soc-ph, stat.AP, eess.SY, or EarthArXiv / ESS Open Archive, as appropriate).

## 2.8 Regulatory relevance

Each comment satisfies these tests before it is finalized:

1. **Proceeding test.** The comment is addressed to the exact document and docket identified in the project specification and was confirmed open on the date of submission from the Federal Register or the agency docket. If the period has closed, the comment is not filed as if timely; the specification states the alternative (later stage of the same proceeding, or no filing).
2. **Scope test.** Each recommendation names the provision, question, criterion or decision in the docket it addresses and the agency authority under which it could be acted on in that proceeding.
3. **Evidence test.** Each recommendation is traced to a specific figure or table in the attachment and to the validation level (Section 2.2) that supports it. Recommendations resting only on hypothetical scenarios are phrased as requests for analysis, disclosure or clarification, not as findings about real facilities.
4. **Restraint test.** No claim of harm, violation, or benefit at a real facility is made without facility-specific evidence. Adverse or null results that bear on the question are reported.

Comments follow a common structure: (i) identification of commenter and docket; (ii) summary of recommendations (one page); (iii) the specific issue in the proposal; (iv) analysis and findings, with figures; (v) recommendations, each tied to a provision; (vi) limitations; (vii) references; (viii) technical attachment (a condensed version of the preprint and the repository archive identifier, if public). Comments are submitted as PDF with an editable DOCX retained.

## 2.9 Scientific integrity

- Conclusions are determined by validated results. Each project specification lists competing hypotheses and the observations that would distinguish them; the manuscript reports which outcome occurred, including null or unfavorable results.
- No empirical data, measurements, validation results, citations, or publication metadata are fabricated. A model that cannot be validated against observations is described as a verified model of stated assumptions, not as a prediction.
- Hypothetical scenarios are labeled as such everywhere they appear: configuration names (`scenario_hypothetical_*`), figure captions, table headers, and text.
- Any facility, site, or company is analyzed only from public documents, and inferences about it are stated with the evidence they rest on.

## 2.10 Research repository organization

The repository `remote-monitoring-reliability` uses this skeleton:

```
remote-monitoring-reliability/
├── README.md               # purpose, installation, reproduction, citation
├── LICENSE                 # BSD-3-Clause for code; CC BY 4.0 for text, figures, derived data
├── CITATION.cff
├── pyproject.toml
├── uv.lock                 # or conda-lock.yml
├── Dockerfile
├── Makefile
├── configs/                # experiment configurations (YAML), schema-validated
├── data/
│   ├── MANIFEST.yaml       # provenance of every input
│   ├── raw/                # unmodified downloads (or fetched by script)
│   ├── transcribed/        # values transcribed from documents, double-entered
│   ├── synthetic/          # generated synthetic inputs
│   └── processed/          # analysis-ready derived data
├── src/remotemon/          # importable library
├── scripts/                # fetch_data.py, check_refs.py, run_experiments.py
├── figures/                # one script per manuscript figure
├── notebooks/              # exploratory analysis with scientific content only
├── tests/                  # unit, property, validation and regression tests
├── results/                # generated outputs (git-ignored except small summaries)
├── docs/
│   ├── model.md            # mathematical specification of the model
│   ├── data.md             # data sources, variables, limitations
│   └── reproduction.md     # step-by-step reproduction and expected runtimes
├── paper/                  # LaTeX manuscript, SI, bibliography, generated values
└── comment/                # regulatory comment source, attachments, final PDF
```

Files that do not serve a scientific, computational, documentation, publication or regulatory function are not created. In particular, repositories contain no development logs, progress records, session notes, change narratives beyond conventional `git` history and a `CHANGELOG.md` limited to released versions, task lists, or files describing how the repository was produced.

Continuous integration (GitHub Actions) runs linting (`ruff`), type checking (`mypy --strict` on `src/`), the test suite, `make quick`, and the reference checker on every push.

# 3. Deliverable Architecture

## 3.1 Repository

The project is implemented as one self-contained repository, `remote-monitoring-reliability`, with importable Python package `remotemon`, organized as in Section 2.10 and with the modules listed in Section 1.D. It has no code dependency on any other repository and can be archived, cited and reproduced alone.

## 3.2 Publication package

Each project produces, inside its repository:

- `paper/manuscript.tex`, `paper/manuscript.pdf`, `paper/manuscript.docx` — the preprint.
- `paper/si.tex`, `paper/si.pdf` — supporting information (extended methods, verification results, convergence studies, full parameter tables, additional figures).
- `paper/figures/` — final vector figures as used in the manuscript.
- `comment/comment.docx`, `comment/comment.pdf` — the formal regulatory comment.
- `comment/attachment_technical.pdf` — the technical attachment (condensed methods, results and figures, written for agency technical staff).
- A tagged release (`v1.0.0`) archived to Zenodo when made public, producing a DOI that is then (and only then) cited in the comment and manuscript.

## 3.3 Relationship to companion projects

- **Projects 6 and 10 (Class VI primacy, Utah and Alaska).** Project 6 models the physics of the subsurface (pressure diffusion and its parametric uncertainty) and asks what a monitoring well can detect. Project 10 holds the physical signal fixed and models the reliability of the observing system itself (instrument failure, telemetry outages, inspection cadence, data review latency) and asks how long an anomaly can go unobserved. They share no code. Project 10 may take a stylized anomaly signal as an input with a citation to standard literature, but does not import Project 6.
- **Projects 7 and 10 (detection under intermittency).** Project 7 concerns spatially distributed, heavy-tailed emission sources surveyed by mobile instruments; Project 10 concerns a fixed, small network of permanent instruments subject to failure. The mathematics differ (marked point processes and survey sampling versus Markov reliability).
