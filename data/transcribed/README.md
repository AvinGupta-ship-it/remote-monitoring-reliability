Values transcribed from documents (Section 2.4). Each table is entered twice
(`*_entry1.csv`, `*_entry2.csv`); `tests/test_transcribed.py` reconciles the
two entries and the pipeline reads only the reconciled first entry.

* `nureg_component_rates_entry{1,2}.csv`: industry-average failure
  distributions from INL/EXT-21-65055 (2020 update of NUREG/CR-6928),
  Appendix A, with report page and table numbers. Units: per hour for rates
  (`lambda`), per demand for probabilities (`p`).
* `docket_provisions_entry{1,2}.csv`: section-by-section mapping of the
  federal provisions to their 20 AAC 25 Article 9 analogs, with the crosswalk
  row and page and the regulation-compilation page.
