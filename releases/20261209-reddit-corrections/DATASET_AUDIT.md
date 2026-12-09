# Dataset v2.1 wording audit

This is a separately versioned correction to the frozen December 8 release.
The original 200-case fixture, its answer keys, scoring code and 3,400 final
case records remain unchanged. The new fixture changes **eight prompt strings**
and preserves all other fields. No answer key was changed.

## Scope and evidence

- Original release: `releases/20261208-p0-p2` at commit
  `d7c50257ae45adedbb44a9532a581909fcaa7c70`.
- Original fixture SHA-256:
  `b3c68aadce5fae3ad4e76aa746b64db1ce24b6349f224bdadc0ecb7ff7562bef`.
- Original final-record SHA-256:
  `f3cfc630e88c8008e1b4b87066fc0e1a8addbd9c5e666a1ec0b168f1a1b7e0c7`.
- The audit searched all 200 prompts for repetition, sequencing and concurrency
  wording. It reviewed the eight code-specification templates, all five reasoning
  templates, tool-action sequencing, current-versus-archived memory instructions,
  context-retrieval instructions and vision coordinate wording.
- All 20 reasoning keys were checked from their numerical prompts using
  independent arithmetic in the regression tests. A wording scan cannot prove
  that no possible natural-language ambiguity exists; the findings below are
  the confirmed defects in this audit.

## Confirmed repetition-scope defect

The original construction "apply multiply by ... then subtract ... twice in
succession" does not clearly state whether "twice" applies to subtraction alone
or to the complete pair of operations. The original key chose the complete pair.

| Case | Start | Multiplier | Subtract | Subtraction twice only | Complete pair twice (unchanged key) |
|---|---:|---:|---:|---:|---:|
| reason-05 | 99 | 5 | 19 | 457 | 2361 |
| reason-10 | 134 | 4 | 19 | 498 | 2049 |
| reason-15 | 169 | 6 | 19 | 976 | 5951 |
| reason-20 | 204 | 5 | 19 | 982 | 4986 |

Corrected `reason-20`:

> Start with a current value of 204. Repeat the following two-step operation
> twice: multiply the current value by 5, then subtract 19. What is the final
> integer? Reply with integer only.

The new prompt explicitly makes both steps part of each repetition. The
intermediate values are 204 → 1020 → 1001 → 5005 → 4986.
The corresponding values and all original/new prompt pairs are recorded in
[changes.json](changes.json).

## Additional confirmed stage-description defect

Four tasks described "Three equal stages" but supplied unequal numerical
durations. The original key also assumed that the first two stages start
together and that the third waits for both to finish.

| Case | Stage A | Stage B | Stage C | Unchanged total |
|---|---:|---:|---:|---:|
| reason-04 | 92 | 18 | 12 | 104 |
| reason-09 | 127 | 18 | 18 | 145 |
| reason-14 | 162 | 18 | 15 | 177 |
| reason-19 | 197 | 18 | 12 | 209 |

The revised wording removes "equal", names stages A/B/C, states their durations
in time units, explicitly starts A and B at time 0, and starts C only after both
have finished. The answer remains the later of A/B's finish times plus C's
duration. These four tasks are included in the changed-case rerun subset.

## Other wording reviewed and retained

The same trailing repetition construction occurs only in `reason-05`,
`reason-10`, `reason-15` and `reason-20`. "Equal stages", "concurrently" and
"followed by" occur in the other four changed reasoning tasks.

The code tasks state the roles of the variables and the required arithmetic
operation. Tool tasks use "then" to order distinct operations, without a
trailing repetition modifier. Context tasks request one designated release
code, and vision tasks give a row and column. The queue tasks explicitly request
a result floored at zero; they remain narrow arithmetic fixtures rather than
a physical worker-throughput simulation. No further change was justified by
this scoped review.

The corrected fixture retains 40 code, 40 agent, 30 executive, 25 companion,
20 reasoning, 20 context, 15 vision and 10 recovery cases. **192 cases are
unchanged.**

## Sensitivity analysis of the original records

[sensitivity.json](sensitivity.json) and [sensitivity.csv](sensitivity.csv)
remove only `reason-05`, `reason-10`, `reason-15` and `reason-20` from the original
common-182 text subset. The original exclusions of `context-03`,
`context-08` and `context-18` remain in force. The denominator is therefore 178.

| Profile | Original common-182 | Removed passes | Sensitivity common-178 |
|---|---:|---:|---:|
| VarLoop ×4 | 178/182 | 3 | 175/178 |
| VarLoop ×5 | 178/182 | 3 | 175/178 |
| VarLoop ×3 | 175/182 | 1 | 174/178 |

The four stage-description tasks are **retained** in this particular sensitivity
calculation so that it reproduces the requested four-case exclusion exactly.
The files include all 17 original configurations.

These numbers are calculated from existing records. They are **not new model
runs, not scores for v2.1, and not evidence that a model now solves the corrected
tasks**. Historical VarLoop ×4/×5 remain tied at the top of this restricted
subset, while their lead over ×3 narrows from three passed cases to one.

## Reproduction and test coverage

From this release directory:

```sh
python3 build_dataset.py
python3 -m unittest discover -s tests -p 'test_dataset.py' -v
```

The builder reads only the frozen original fixture and final records, verifies
their hashes, and writes the new versioned files. Its output does not overwrite
the original fixture or original report. Dataset correction and sensitivity
generation are linear in the input byte size and record count; they run
without model inference.

The tests verify:

- Exact original source hashes and unchanged case IDs, ordering and categories.
- Exactly eight prompt-only changes and unchanged answer keys.
- Explicit repetition scope, closed-form arithmetic, and the alternative
  subtraction-only interpretation being rejected by the unchanged scorer.
- Explicit stage start/dependency wording and an independent finish-event oracle.
- Arithmetic keys for the other twelve reasoning tasks.
- Detection of corrupted source wording and corrupted answer keys.
- Exactly the requested four exclusions, all 17 profile counts, and the
  175/178, 175/178 and 174/178 sensitivity cross-check.
- Rejection of duplicate/nonterminal old records and byte-for-byte reproducible
  generated artifacts.

The tests establish these stated deterministic properties. They do not establish
model performance on the corrected prompts; that requires separate raw reruns.
