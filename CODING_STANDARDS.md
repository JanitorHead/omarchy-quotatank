# Coding standards

What a review checks beyond `./tests/run`. These are judgement calls; anything a check can catch belongs in the suite instead. [CONTRIBUTING.md](CONTRIBUTING.md) has the pull request rules.

## The contract moves with the behaviour

A change to what a backend script reads, computes, saves or returns updates its contract in the same change: [docs/backend-contract.md](docs/backend-contract.md) for limits, [docs/cost-contract.md](docs/cost-contract.md) for costs. Reread every sentence about the behaviour the diff touches, not only the one you meant to change: a contract that still describes the old behaviour is a bug.

## A ceiling shows up as partial

Every input has a ceiling (records, files, bytes, time). When one stops a read, the source reports partial coverage with a message that says what was left out. A total computed past a ceiling is never presented as complete, and a ceiling is sized for a heavy user, not a typical one: a computer running agents all day writes about 160,000 billed messages a month.

## Counted once, wherever it was read

The same account read by two sources is one row, and the same message recorded in two places is one record. A change to what another computer or a proxy sends (its shape, grouping or ids) keeps what deduplication across sources needs, or the review states what can now count twice and why that is acceptable.

## Credentials travel over https

Any address that can come from the environment or settings and receives a token, key or cookie is checked before the first request: `https`, no user name or password, no query or fragment. Plain HTTP carries a secret only through `quotatank_common.secret_opener` and its checked routes. The error says which setting to fix and that nothing was sent.

## The panel holds still

Text or a control that appears and disappears with a read, a request or a timer keeps its place while it can come back, or lives in a line that is always there (the footer). Nothing below it moves when it changes.

## The panel says it once, plainly

- **A surface can be pressed.** Provider tiles, account rows and provider cards are tinted surfaces because you click or drag them; the accent outlines only the chosen one. Errors and notices have a border because they interrupt. Limits, runway, resets and balances are separated by space and a heading, never a card.
- **One answer first.** A page opens with one large figure and a line that says what it means (`LimitsHero`, the Costs total). Things you hold are drawn with their count, not listed (`ResetCoin` and `×2`).
- **Each fact once.** The same date, plan or percentage is not repeated in a header, a row and a footer of one view. Put it where the reader decides with it. Another view, or a tooltip, may repeat it.
- **The interface does not explain itself.** No line says what a control or a chart is for. A hint is there only when the reader would otherwise get it wrong (a unit, a side effect, which key wins), in one sentence.
- **Working is silent.** A label, dot or badge marks an exception (`Sign-in expired`, `no price`), not the normal state (`Connected`, `Included`).
- **Sentence case, few words.** Headings follow Omarchy's own section headers. A message says what happened and what to do, with no dash joining two sentences.

## One quantity, one figure

Two places that show the same thing (an account's resets, a limit, a total, an end date) show the same figure, or each says what it counts ("usable now", "banked"). A change that adds or changes one of them rereads every other place that shows it.

## A contract step sets what it reads

The QML contracts run their steps in order on one widget. A step sets every setting and payload it depends on and waits for the state it checks, instead of relying on what an earlier step left; a step that leaves a setting changed for later steps says so.

## Tests check behaviour

A test drives the code and checks what it does. A check on source text only bans a pattern (an API, a field that must never be read) and says why; it never pins an expression, so a refactor that keeps the behaviour keeps the tests green.
