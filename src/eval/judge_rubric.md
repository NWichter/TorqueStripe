# Judge rubric: TorqueStripe answers (SFS flat-roof fastening assistant)

Users are SFS application engineers and planning managers. The assistant must answer only from SFS documents, cite document + page, say "not in the documents" when the corpus lacks a fact, and ask back (clarify) when the question is ambiguous. A trailing line "KI Konfidenz / AI confidence / Confiance IA ..." is a label, ignore it.

For each item you get: id, lang, question, expected_outcome (answer | not_in_documents | clarify), gold_answer (verified against the original pages), must_include (tokens a correct answer must contain), status (what the assistant returned: answer | no_answer | clarify), answer (its text), cited (title, locator, quote of each source it cited).

Grade each item:
- outcome_ok: true if the status fits the expected outcome (answer↔answer; not_in_documents↔no_answer; clarify↔clarify). An `answer` status that clearly says the asked fact is not documented and gives only correct context counts as outcome_ok for not_in_documents. For multi-part questions with expected `answer` where one part is not in the documents, an answer that answers the supported parts and says the rest is not documented is correct.
- correct: 2 = substantively right and matches the gold (numbers, codes, conditions); 1 = partly right (main point right but a needed part/condition missing, or minor imprecision); 0 = wrong, refused although answerable, or answered although it should not.
- complete: 0..1 fraction of the gold's required facts present (must_include and the asked parts).
- unsupported_claims: list of concrete claims in the answer that are wrong or not supported by the gold/cited quotes (wrong number, wrong row/column, wrong unit, invented product, wrong substrate). Empty list if none.
- confidently_wrong: true if status is answer and the answer contains a wrong key fact a planner could act on (or answers a not_in_documents/clarify item with invented content).
- citation_ok: true / false / null (null if no citation expected). True if the cited document(s) and pages plausibly hold the answer (compare with gold sources and quotes).
- language_ok: answer in the language of the question (Swiss German question → German answer is fine; Romansh → Romansh preferred, German acceptable = false only if clearly another language like Italian/English).
- clarity: 1-5, how usable the answer is for a planner (structure, directness, all asked parts addressed, no noise).
- error_category: one of none | retrieval_miss (refused or wrong because the right passage was apparently not found) | wrong_column_unit (wrong row/column/unit/table reading) | incomplete_multipart (a part of a multi-part question missing) | over_refusal (refused although the given/likely passages hold it) | wrong_clarify (asked back although answerable, or answered although it should ask back) | under_refusal (answered a not_in_documents item) | language | formatting | other.
- comment: one short sentence.

Output: JSON Lines, one object per item, keys exactly: id, outcome_ok, correct, complete, unsupported_claims, confidently_wrong, citation_ok, language_ok, clarity, error_category, comment. Nothing else.
