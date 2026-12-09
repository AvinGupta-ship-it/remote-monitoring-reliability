# Data sources, variables and limitations

## Regulatory documents (source rank 1)

| Document | Identifier | Used for |
|---|---|---|
| Proposed rule | 91 FR 68091–68097, FR Doc. 2026-22085 (October 29, 2026) | docket facts, proposed 40 CFR 147.100, correction items |
| Program Description | EPA-HQ-OW-2026-4588-0010 | staffing, funding, inspection, data management, electronic reporting; permit template |
| MOA (unsigned) | EPA-HQ-OW-2026-4588-0008 | 145.25 provisions |
| Crosswalk | EPA-HQ-OW-2026-4588-0012 | 146.88–146.91 to 20 AAC 25 mapping |
| Statutes and regulations compilation | EPA-HQ-OW-2026-4588-0014 | text of 20 AAC 25.1230, 25.1240, 25.1250, 25.1610 |
| Public participation | EPA-HQ-OW-2026-4588-0011 | positions of commenters |
| eCFR | 40 CFR 146.88–146.91, 145.23, 145.25 (current as of December 7, 2026) | federal text |

Document EPA-HQ-OW-2026-4588-0009 was marked "Content Restricted (Copyrighted)" on
Regulations.gov on December 9, 2026 and could not be read.

The mapping of provisions is transcribed, double-entered, in
`data/transcribed/docket_provisions_entry{1,2}.csv`.

## Component reliability data (source rank 4)

Industry-average failure distributions from INL/EXT-21-65055 (2020 update of
NUREG/CR-6928), transcribed in `data/transcribed/nureg_component_rates_entry{1,2}.csv`
with table and page numbers. Transfer assumption: nuclear-plant instrumentation and
electrical equipment is at least as reliable as field instrumentation at an injection
site; the sensitivity analysis therefore includes a hypothetical "field rate multiplier"
between 1 and 20 applied to the transferred rates.

## Hypothetical parameters

Every value not listed above is hypothetical and is labelled so in
`configs/components.yaml`, `configs/oversight.yaml`, `configs/scenario_hypothetical_access.yaml`
and in the output tables (`hypothetical` column). This includes downhole-gauge lifetimes,
data-logger and telemetry failure rates, carrier outage statistics, grid outage
statistics, all site-visit logistics terms, all access scenarios, alarm handling,
review cadences, reporting compliance and SIS dangerous-undetected rates. The only
Alaska-specific oversight value used is the annual inspection cadence stated in the
Program Description (p. 21).

Frota and Destro (2006) is cited only for the existence of survival analyses of
permanent downhole gauges; the paper was not read in full and no value is taken from it.

## Empirical validity

No public record of Class VI monitoring-system outages or reporting timeliness was
compiled for this version; the model is a verified model of stated assumptions
(Section 1.F.3 of the project manual) and is not an empirical prediction for any
facility.
