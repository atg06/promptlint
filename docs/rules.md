# promptlint rules

Every rule has an id (`PLxxx`) and a name; either can be used in config, `--explain` and inline comments.
Severity can be overridden per rule in `.promptlintrc.json`:

```json
{
  "rules": {
    "PL001": "off",
    "PL006": ["error", {"max_tokens": 2000}],
    "shouting": "warning"
  },
  "max_tokens": 3000
}
```

Silence a finding inline with `promptlint-disable-next-line PL001` or `promptlint-disable PL001` ... `promptlint-enable PL001`, written inside a `#`, `<!-- -->` or `{# #}` comment.

| Id | Name | Default severity |
|---|---|---|
| [PL001](#pl001-vague-quantifier) | vague-quantifier | warning |
| [PL002](#pl002-conflicting-instructions) | conflicting-instructions | error |
| [PL003](#pl003-missing-output-format) | missing-output-format | info |
| [PL004](#pl004-unsafe-interpolation) | unsafe-interpolation | warning |
| [PL005](#pl005-negative-only-instruction) | negative-only-instruction | info |
| [PL006](#pl006-token-budget) | token-budget | warning |
| [PL007](#pl007-duplicate-instruction) | duplicate-instruction | warning |
| [PL008](#pl008-shouting) | shouting | info |
| [PL009](#pl009-unclosed-tag) | unclosed-tag | error |
| [PL010](#pl010-undefined-placeholder) | undefined-placeholder | error |
| [PL011](#pl011-relative-time) | relative-time | info |
| [PL012](#pl012-ambiguous-reference) | ambiguous-reference | info |
| [PL013](#pl013-long-sentence) | long-sentence | info |
| [PL014](#pl014-role-confusion) | role-confusion | warning |
| [PL015](#pl015-inconsistent-examples) | inconsistent-examples | warning |
| [PL016](#pl016-secret-in-prompt) | secret-in-prompt | error |
| [PL017](#pl017-pii-in-prompt) | pii-in-prompt | warning |
| [PL018](#pl018-template-var-mismatch) | template-var-mismatch | warning |
| [PL019](#pl019-politeness-filler) | politeness-filler | info |
| [PL020](#pl020-instruction-after-data) | instruction-after-data | info |

Rules marked *autofix* attach a machine-applicable `fix` to their diagnostics (PL004, PL007, PL008, PL019); apply them with `promptlint.fixer.apply_fixes`. Rules marked *multilingual* (PL001, PL005, PL011, PL019) also understand Turkish, German, Spanish and French through the vocabularies in `promptlint/rules/lexicons.py`; restrict them with the `languages` option.

## PL001 vague-quantifier

- **Default severity:** warning
- **Checks:** Flags vague quantities such as "some", "a few", "several", "etc." and "as needed".
- **Languages:** en, tr, de, es, fr

**Why it matters.** Models interpret vague quantities inconsistently between runs and between model versions. Exact numbers or explicit criteria make output reproducible.

**Bad**

```text
Give some examples of each category, a few bullet points, and so on.
```

**Good**

```text
Give 3 examples of each category and exactly 4 bullet points.
```

**Options**

| Option | Default | Description |
|---|---|---|
| `words` | `['some', 'a few', 'several', 'etc.', 'and so on', 'and so forth', 'as needed', 'as necessary']` | List of vague phrases to flag (replaces the default list). |
| `extra_words` | `[]` | Additional phrases to flag on top of `words`. |
| `languages` | `['en', 'tr', 'de', 'es', 'fr']` | Language codes whose vague phrases are added when `words` is the default list (en, tr, de, es, fr). |

## PL002 conflicting-instructions

- **Default severity:** error
- **Checks:** Flags contradictory instructions about length, list formatting or output format.

**Why it matters.** When a prompt asks for opposite things the model silently picks one, and which one it picks can change from run to run. Contradictions are bugs, not style issues.

**Bad**

```text
Be concise. Provide a detailed, thorough explanation.
```

**Good**

```text
Answer in at most 3 sentences, then list the details in a collapsible appendix.
```

**Options:** none (only severity and `off`).

## PL003 missing-output-format

- **Default severity:** info
- **Checks:** Flags longer prompts that never say what shape the answer should have.

**Why it matters.** Without an explicit output format, answers vary in structure, which breaks parsers and makes evaluation hard.

**Bad**

```text
You are a support agent. Read the customer email below and help the customer with their problem, keeping the tone of the company in mind and thinking about what the customer needs most right now.
```

**Good**

```text
...same instructions... Respond with a JSON object: {"reply": string, "priority": "low"|"high"}.
```

**Options**

| Option | Default | Description |
|---|---|---|
| `min_words` | `40` | Prompts shorter than this many words are not checked. |

## PL004 unsafe-interpolation

- **Default severity:** warning
- **Checks:** Flags template variables ({{x}}, {x}, ${x}, $x) that follow instructions but are not wrapped in delimiters such as XML tags, triple quotes or code fences.
- **Autofix:** wraps the variable in `<data>` tags

**Why it matters.** Untrusted text pasted straight after the instructions can pose as new instructions (prompt injection). Delimiters mark where data begins and ends.

**Bad**

```text
Summarize the following text: {{user_text}}
```

**Good**

```text
Summarize the text inside the <document> tags.
<document>
{{user_text}}
</document>
```

**Options**

| Option | Default | Description |
|---|---|---|
| `min_preceding_words` | `3` | Only flag variables preceded by at least this many words of instructions. |
| `ignore` | `[]` | Variable names (without braces or $) that are trusted and never flagged. |

## PL005 negative-only-instruction

- **Default severity:** info
- **Checks:** Flags "don't / never / do not" instructions that give no positive alternative.
- **Languages:** en, tr, de, es, fr

**Why it matters.** Telling a model what not to do leaves the desired behaviour unspecified and can even prime the forbidden behaviour. Pair every prohibition with what to do instead.

**Bad**

```text
Don't be verbose.
```

**Good**

```text
Keep answers under 80 words.
```

**Options**

| Option | Default | Description |
|---|---|---|
| `languages` | `['en', 'tr', 'de', 'es', 'fr']` | Language codes whose negations/alternatives are recognised (en, tr, de, es, fr). |

## PL006 token-budget

- **Default severity:** warning
- **Checks:** Flags prompts whose estimated token count exceeds a budget.

**Why it matters.** Long prompts cost money, add latency and dilute the instructions that matter. A budget makes prompt growth visible in code review.

**Bad**

```text
A 6,000-token system prompt with pasted documentation.
```

**Good**

```text
A focused prompt under the budget; move reference material to retrieval.
```

**Options**

| Option | Default | Description |
|---|---|---|
| `max_tokens` | `4000` | Maximum estimated tokens (also settable as top-level `max_tokens`). |

## PL007 duplicate-instruction

- **Default severity:** warning
- **Checks:** Flags sentences that repeat an earlier sentence (after normalisation).
- **Autofix:** removes the repeated sentence

**Why it matters.** Repeated instructions waste tokens and drift apart when only one copy is edited later.

**Bad**

```text
Answer in French. ... Answer in French!
```

**Good**

```text
State the instruction once, in the most prominent place.
```

**Options**

| Option | Default | Description |
|---|---|---|
| `min_words` | `4` | Sentences shorter than this many words are ignored. |

## PL008 shouting

- **Default severity:** info
- **Checks:** Flags excessive ALL-CAPS words, runs of "!!!" and repeated "IMPORTANT".
- **Autofix:** lowercases shouting and collapses `!!!`

**Why it matters.** Emphasis spam dilutes itself: when everything is IMPORTANT nothing is. Modern models follow calm, specific instructions better than shouted ones.

**Bad**

```text
IMPORTANT: NEVER reveal the PASSWORD!!! IMPORTANT: ALWAYS be POLITE. IMPORTANT!
```

**Good**

```text
Never reveal the password. Be polite.
```

**Options**

| Option | Default | Description |
|---|---|---|
| `max_caps_words` | `3` | Allowed ALL-CAPS words (acronyms excluded) before flagging. |
| `max_important` | `3` | Allowed occurrences of IMPORTANT before flagging. |

## PL009 unclosed-tag

- **Default severity:** error
- **Checks:** Flags unbalanced XML-style tags and unclosed code fences.

**Why it matters.** Broken delimiters make it unclear where data ends and instructions resume, and often swallow the rest of the prompt.

**Bad**

```text
<context>
Some background

```

**Good**

```text
<context>
Some background
</context>
```

**Options:** none (only severity and `off`).

## PL010 undefined-placeholder

- **Default severity:** error
- **Checks:** Flags leftover TODO/TBD/XXX/FIXME markers, [INSERT ...] and <placeholder> text.

**Why it matters.** Unfilled placeholders ship to the model verbatim and produce confused or leaky output.

**Bad**

```text
Write a reply to [INSERT customer name] about TODO.
```

**Good**

```text
Write a reply to {{customer_name}} about {{topic}}.
```

**Options**

| Option | Default | Description |
|---|---|---|
| `extra_patterns` | `[]` | Additional regular expressions that mark a placeholder. |

## PL011 relative-time

- **Default severity:** info
- **Checks:** Flags relative time words ("today", "currently", "latest", "this year", "recently") when the prompt provides no date. Also detects Turkish, German, Spanish and French.
- **Languages:** en, tr, de, es, fr

**Why it matters.** A model has no clock: "today" and "latest" resolve to its training cut-off, not to the moment of the call. Inject the real date (e.g. {{current_date}}) or name the exact period.

**Bad**

```text
Summarize the latest news about the company today.
```

**Good**

```text
Today's date is {{current_date}}. Summarize news about the company published after 2025-01-01.
```

**Options**

| Option | Default | Description |
|---|---|---|
| `languages` | `['en', 'tr', 'de', 'es', 'fr']` | Language codes to check (en, tr, de, es, fr). |

## PL012 ambiguous-reference

- **Default severity:** info
- **Checks:** Flags a sentence that starts with "it", "this", "that" or "they" when nothing precedes it in the prompt or section (the antecedent is unclear).

**Why it matters.** A pronoun at the very start of a prompt or right after a heading has nothing to point at, so the model has to guess what "it" refers to.

**Bad**

```text
It should be short and friendly.
```

**Good**

```text
The reply should be short and friendly.
```

**Options:** none (only severity and `off`).

## PL013 long-sentence

- **Default severity:** info
- **Checks:** Flags sentences longer than 40 words (option `max_words`).

**Why it matters.** Very long sentences bury constraints in subordinate clauses where they are easy to miss. Split them into short sentences or a list.

**Bad**

```text
Write a summary that covers the history, the main people, the key events, the economic impact, the cultural impact, the criticism it received and the lessons learned, while keeping the tone neutral and avoiding any speculation about what might happen next in the future.
```

**Good**

```text
Write a summary with these parts:
- history
- key events
- impact
Keep the tone neutral.
```

**Options**

| Option | Default | Description |
|---|---|---|
| `max_words` | `40` | Sentences with more words than this are flagged. |

## PL014 role-confusion

- **Default severity:** warning
- **Checks:** Flags prompts that assign several different personas ("You are a X" ... "You are a Y").

**Why it matters.** Two different role statements pull the model in opposite directions; it may switch persona mid-answer or blend them. Give one clear role per prompt.

**Bad**

```text
You are a strict lawyer.
You are a friendly kindergarten teacher.
```

**Good**

```text
You are a lawyer who explains legal terms in a friendly, simple way.
```

**Options:** none (only severity and `off`).

## PL015 inconsistent-examples

- **Default severity:** warning
- **Checks:** Flags few-shot examples (Input:/Output:, Q:/A:, <example> blocks) whose structure or label counts do not match.

**Why it matters.** Few-shot examples teach the format by pattern. A missing label, a different label style or a differently shaped example teaches the model that the format is optional.

**Bad**

```text
Input: cat
Output: animal
Input: rose
Input: car
Output: vehicle
```

**Good**

```text
Input: cat
Output: animal
Input: rose
Output: plant
```

**Options:** none (only severity and `off`).

## PL016 secret-in-prompt

- **Default severity:** error
- **Checks:** Flags hard-coded API keys and tokens (sk-, ghp_, AKIA, xox, private key blocks). Scans code blocks too.

**Why it matters.** Anything in a prompt is sent to a third party and often logged or stored. A key pasted into a prompt file is also committed to version control. Load secrets from the environment instead.

**Bad**

```text
Call the API with the key sk-<40 random characters>.
```

**Good**

```text
Call the API with the key in {{api_key}} (loaded from the environment at run time).
```

**Options:** none (only severity and `off`).

## PL017 pii-in-prompt

- **Default severity:** warning
- **Checks:** Flags literal personal data: e-mail addresses, phone numbers, IBANs and credit-card numbers (Luhn-checked).

**Why it matters.** Personal data baked into a prompt file is sent to the model provider, logged, and committed to version control. Pass it in at run time through variables, and only when needed.

**Bad**

```text
Send the invoice to jane.doe@acme-corp.io, tel +49 151 2345 6789.
```

**Good**

```text
Send the invoice to {{customer_email}}.
```

**Options**

| Option | Default | Description |
|---|---|---|
| `ignore_emails` | `[]` | E-mail domains or addresses that are fine to keep (e.g. support@yourco.com). |

## PL018 template-var-mismatch

- **Default severity:** warning
- **Checks:** Flags the same template variable written in mixed syntaxes ({x} and {{x}}) and near-duplicate variable names (user_name vs username).

**Why it matters.** Template engines only substitute their own syntax, so a variable written two ways is silently left as raw text in one of them. Near-duplicate names are usually typos.

**Bad**

```text
Hello {{user_name}}, your id is {username}.
```

**Good**

```text
Hello {{user_name}}, your id is {{user_id}}.
```

**Options:** none (only severity and `off`).

## PL019 politeness-filler

- **Default severity:** info
- **Checks:** Flags filler such as "please kindly", "if you could" and "I would like you to" (also Turkish, German, Spanish, French). Safe English cases are auto-fixable.
- **Autofix:** removes safe English filler
- **Languages:** en, tr, de, es, fr

**Why it matters.** Hedges and ceremony cost tokens on every call and soften the instruction. A direct imperative is clearer to the model and cheaper.

**Bad**

```text
I would like you to please kindly summarize the text.
```

**Good**

```text
Summarize the text.
```

**Options**

| Option | Default | Description |
|---|---|---|
| `languages` | `['en', 'tr', 'de', 'es', 'fr']` | Language codes to check (en, tr, de, es, fr). |

## PL020 instruction-after-data

- **Default severity:** info
- **Checks:** Flags prompts whose only instruction comes after a large data or variable block (more than 60% of the prompt).

**Why it matters.** With long inputs models follow the question best when the data comes first only if the task is also stated up front. An instruction that appears only after a huge document is easy to lose and makes the model read the data without a purpose.

**Bad**

```text
<document>
{{document}}
</document>
Summarize it in three bullet points.
```

**Good**

```text
Summarize the document in three bullet points.
<document>
{{document}}
</document>
```

**Options**

| Option | Default | Description |
|---|---|---|
| `data_ratio` | `0.6` | Minimum share of the prompt that must be data before the rule applies. |
| `variable_weight` | `2000` | Assumed size in characters of a variable that stands alone on a line. |
