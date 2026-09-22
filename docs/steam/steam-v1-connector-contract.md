# Steam V1 Connector Contract

Status: DESIGN CONTRACT CLOSED / PASS
Implementation status: NOT STARTED

This document records the reviewed Steam V1 connector contract produced by
Steam Characterization Round 2 and Contract Rounds 3A–3E.

It defines the connector boundary and normalization behavior before implementation.
It is not an implementation report and does not claim that the connector already exists.

---

## 1. Scope

Steam V1 is a manual, one-shot quote connector for the Steam Community Market
`priceoverview` endpoint.

V1 does not include:

- daemon execution
- scheduler/background polling
- automatic retries
- authenticated Steam transport
- BUFF integration
- order execution
- automatic trading
- stale-cache substitution
- implicit source defaults
- unsupported-currency guessing

The connector follows the architecture:

Connector → Observation → Repository → Engine

Canonical facts and parser/normalization diagnostics remain distinct.

---

## 2. Endpoint identity

Semantic endpoint identifier:

`steam.market.priceoverview`

The endpoint identifier is semantic metadata.

It is not:

- a full URL
- a query string
- a parser version
- a connector class name
- an HTTP serialization artifact

HTTP method for this connector is always GET.

Because GET is a connector invariant rather than a variable semantic dimension,
it is not included in `request_identity_hash`.

---

## 3. V1 supported request domain

### 3.1 appid

V1 supports only:

`appid = "730"`

A structurally well-formed but unsupported appid is rejected before network I/O:

- stage: `PRE_REQUEST_FAILURE`
- code: `UNSUPPORTED_APP_ID`
- attempt_count: `0`

If the semantic request descriptor is otherwise complete and well-formed,
`request_identity_hash` is still calculated.

### 3.2 Steam currency IDs

V1 supports only:

- `"1"` → `USD`
- `"3"` → `EUR`
- `"23"` → `CNY`

Every V1 request MUST explicitly send the Steam `currency` parameter.

Omitting `currency` and relying on Steam's current/default behavior is not a legal
V1 request path.

A structurally well-formed but unsupported Steam currency ID is rejected before
network I/O:

- stage: `PRE_REQUEST_FAILURE`
- code: `UNSUPPORTED_CURRENCY_ID`
- attempt_count: `0`

Knowing a Steam currency ID mapping is NOT equivalent to knowing every Steam
wire-format representation for that currency.

Currency identity and price lexical grammar are separate concerns.

### 3.3 market_hash_name

Caller-input structural validation is intentionally minimal.

`market_hash_name` MUST:

- be a string
- not be null
- not be the empty string

V1 MUST NOT:

- trim it
- normalize it
- decide whether its format looks reasonable
- decide whether it is a real/existing CS2 market item
- apply a character-set whitelist
- invent a maximum length without evidence

A whitespace-only non-empty string is therefore not rejected by this structural
validation rule.

Source existence and source behavior are left to the live Steam response rather
than guessed before the request is sent.

### 3.4 canonical_item_key

`canonical_item_key` is supplied by the caller.

The Steam connector MUST NOT invent:

`canonical_item_key = market_hash_name`

unless the caller has explicitly supplied that mapping.

For Steam V1:

- `canonical_item_key` → caller-provided canonical identity
- `source_item_name` → exact caller-provided raw `market_hash_name`
- `source_item_id` → `None`

URL encoding happens only during HTTP serialization.

---

## 4. Request identity

Canonical semantic descriptor:

{
  "endpoint_id": "steam.market.priceoverview",
  "appid": "<raw Steam appid string>",
  "currency_id": "<raw Steam numeric currency id string>",
  "market_hash_name": "<raw source market_hash_name>"
}

`request_identity_hash` is computed using the already accepted R1 algorithm:

1. canonical JSON
2. `sort_keys=True`
3. `separators=(",", ":")`
4. `ensure_ascii=False`
5. UTF-8 encoding
6. SHA-256
7. lowercase hexadecimal digest

The following MUST NOT enter the request identity:

- full URL
- query serialization details
- percent encoding
- HTTP headers
- User-Agent
- Accept-Encoding
- Cookie
- Authorization
- tokens
- session identifiers
- timestamps
- latency
- retry number
- request UUID
- remote IP

### 4.1 Hashability vs supportability

Hashability is a structural property.

Supportability is a V1 policy property.

If all four semantic identity fields are structurally well-formed,
`request_identity_hash` MUST be calculated before allowlist/policy rejection.

Example:

`currency_id = "999"`

may produce:

- a valid `request_identity_hash`
- `UNSUPPORTED_CURRENCY_ID`
- attempt_count = 0

`request_identity_hash` may be `None` only when the semantic identity descriptor
itself cannot be constructed because required identity input is missing or
structurally invalid.

---

## 5. HTTP execution policy

V1:

- automatic_retries = 0
- max_attempts = 1
- attempt_count ∈ {0, 1}

Automatic redirects MUST be disabled.

A 3xx response is not silently followed and is classified as a non-2xx HTTP
failure.

Timeout MUST be:

- explicit
- positive
- finite

The concrete timeout duration is implementation configuration and does not enter
`request_identity_hash`.

TLS certificate verification MUST remain enabled.

The implementation MUST NOT disable TLS verification in order to make a request
succeed.

---

## 6. Response receipt time

`response_received_at` has one precise event-based meaning:

> the UTC, exact-zero-offset timestamp assigned immediately after the complete
> HTTP response body has been received locally.

It MUST NOT be synthesized from:

- HTTP status
- failure stage
- failure code

It is assigned only when the complete response body has actually arrived.

Examples:

- HTTP 429 + complete body received → `response_received_at` is present
- HTTP 429 + body transfer interrupted → `response_received_at = None`
- connection/DNS failure before response → `response_received_at = None`

For a successful QuoteObservation:

`QuoteObservation.observed_at = response_received_at`

`observed_at` is therefore client-observed response-receipt time.

It is NOT a Steam market-event timestamp.

A failure record uses a separate:

`occurred_at`

representing the time at which the failure was detected/classified.

---

## 7. HTTP status and incomplete-body handling

Any non-2xx HTTP response fails closed and produces no QuoteObservation.

Primary classification preserves a known non-2xx HTTP status when available.

For example:

HTTP 429 status received, but body transfer later fails:

- primary code: `HTTP_429`
- attempt_count: `1`
- `response_received_at = None`
- an additional incomplete-body diagnostic may be recorded

For HTTP 200 where the body is not completely received:

- classify as transport failure
- no QuoteObservation
- `response_received_at = None`

---

## 8. Content decoding

Processing order begins:

bytes
→ Content-Encoding handling
→ strict UTF-8 decoding
→ JSON parsing
→ response-shape validation
→ semantic validation
→ normalization

Supported Content-Encoding:

- absent / identity
- gzip

For gzip:

- decompression must succeed strictly

Any other Content-Encoding is unsupported in V1 and fails closed.

No Unicode compatibility normalization such as NFKC/NFKD may occur before exact
wire grammar matching.

This prevents visually similar but unverified Unicode code points from being
silently converted into accepted forms.

---

## 9. Content-Type

Expected response media type:

`application/json`

If a charset is explicitly declared, it must identify UTF-8.

Response bytes are still decoded using strict UTF-8.

A response identified as a non-JSON media type, for example `text/html`, MUST NOT
be accepted merely because its body happens to resemble JSON.

Unsupported response media type is classified separately rather than treated as
a normal JSON shape error.

---

## 10. Strict JSON

JSON parsing is fail-closed.

The implementation MUST reject non-standard or ambiguous JSON behavior including:

- duplicate object keys
- NaN
- Infinity
- -Infinity

These result in:

`JSON_PARSE_ERROR`

No permissive standard-library behavior may silently accept them.

---

## 11. Top-level semantic gate

After strict JSON parsing:

### 11.1 Top-level shape

Top-level JSON MUST be an object.

A list, scalar, null, or other top-level type:

- `SHAPE_ERROR`
- no QuoteObservation

### 11.2 success field

If `success` is missing or is not an actual JSON boolean:

- `SHAPE_ERROR`
- no QuoteObservation

Examples that are NOT accepted as boolean success:

- `1`
- `"true"`
- `"false"`

If:

`"success": false`

then V1 applies the fail-closed design rule:

- `SEMANTIC_FAILURE`
- no QuoteObservation

This rule does not claim that a live `success:false` Steam response has already
been characterized.

See `SUCCESS_FALSE_WATCHPOINT`.

---

## 12. Shared wire-level field classification

The following source fields use the same wire-level presence/type classification:

- `lowest_price`
- `median_price`
- `volume`

For each field:

### ABSENT

Key is not present in the JSON object.

→ status = `ABSENT`

### Non-empty JSON string

Key is present and value is a non-empty JSON string.

→ proceed to that field's lexical normalization rules

### Empty string

Key is present and value is `""`.

→ status = `UNPARSEABLE`
→ diagnostic = `EMPTY_STRING`

### null

Key is present and value is JSON null.

→ status = `UNPARSEABLE`
→ diagnostic = `NULL_VALUE`

### Wrong JSON type

Key is present and value is a JSON:

- number
- boolean
- object
- array

→ status = `UNPARSEABLE`
→ diagnostic = `WRONG_JSON_TYPE`

`null`, empty string, and wrong type MUST NOT be collapsed into `ABSENT`.

Source absence and parser inability are distinct facts.

---

## 13. Field normalization states

Each normalized field has one of three semantic normalization states:

- `ABSENT`
- `VALID`
- `UNPARSEABLE`

### ABSENT

The source field did not exist.

### VALID

The source field existed and was successfully normalized according to an
explicitly supported grammar.

### UNPARSEABLE

The source field existed but could not be safely normalized under the current
contract.

Normalization diagnostics MUST preserve enough source evidence to distinguish
`UNPARSEABLE` from `ABSENT`.

Exact persistence encoding of the diagnostic source value/type is deferred to
the persistence implementation, but the distinction MUST remain durable.

---

## 14. Currency-marker classification

Currency-marker detection is independent of, and happens before, anchored numeric
price grammar matching.

Known markers:

- USD → U+0024 DOLLAR SIGN
- EUR → U+20AC EURO SIGN
- CNY → U+00A5 YEN SIGN

For each non-empty raw price string:

marker_detect(raw_string, expected_currency):

    foreign_present =
        any known marker belonging to a currency other than expected_currency
        occurs anywhere in raw_string

    expected_present =
        the expected currency's marker occurs anywhere in raw_string

    if foreign_present:
        return CONTRADICTORY

    if expected_present:
        return EXPECTED

    return UNKNOWN

Priority is therefore:

`CONTRADICTORY > EXPECTED > UNKNOWN`

A foreign marker remains contradictory even when the expected marker is also
present.

Example:

request currency = EUR
raw = "$33,24€"

contains USD marker = yes
contains EUR marker = yes

→ `CONTRADICTORY`
→ `CURRENCY_RESPONSE_MISMATCH`
→ reject the entire response
→ no partial QuoteObservation

Marker detection does NOT determine currency identity.

Currency identity comes from the request currency ID mapping.

Markers are only consistency evidence.

---

## 15. Currency-response mismatch

A known foreign currency marker in any present monetary field is a response-level
integrity failure.

It is not merely a field-level lexical failure.

Result:

- `CURRENCY_RESPONSE_MISMATCH`
- no QuoteObservation

This check occurs before partial per-field success is considered.

An unfamiliar representation with no known contradictory marker remains
`UNKNOWN`, not automatically contradictory.

---

## 16. Supported price grammars

All grammar matching is performed on exact Unicode code points after strict UTF-8
decoding and before any compatibility normalization.

No thousands-separator handling is supported unless explicitly listed below.

### 16.1 EUR decimal form

Supported:

`^[0-9]+,[0-9]{2}€$`

Example:

`"33,24€"`
→ VALID
→ `Decimal("33.24")`

### 16.2 EUR whole-price placeholder form

Supported:

`^[0-9]+,--€$`

Example:

`"33,--€"`
→ VALID
→ `Decimal("33.00")`

This exact `,--` form is supported narrowly.

The rule does not automatically expand to:

- `,-`
- bare comma
- spaced variants
- thousands-separated variants

External corroboration for the `,--` convention includes independent
German-language commercial-pricing references, including:

https://www.germantranslationtips.com/german-currency.html

The external convention supports the interpretation of the observed `,--`
placeholder form; it does not authorize unreviewed lexical variants.

### 16.3 CNY decimal form

Supported:

`^\u00A5\u0020[0-9]+\.[0-9]{2}$`

Exact code points:

- U+00A5 YEN SIGN
- U+0020 ASCII SPACE

Examples already compatible with this grammar include forms such as:

`\u00A5\u0020255.60`

U+FFE5 FULLWIDTH YEN SIGN is NOT accepted by this rule.

NFKC/NFKD MUST NOT be applied before matching, because compatibility
normalization could otherwise convert unsupported look-alike code points into an
accepted form.

### 16.4 USD decimal form

Supported:

`^\u0024[0-9]+\.[0-9]{2}$`

U+0024 DOLLAR SIGN is immediately followed by the integer digits.

Example:

`"$37.83"`
→ VALID
→ `Decimal("37.83")`

No space or alternate fullwidth dollar sign is accepted by this rule.

---

## 17. Canonical monetary scale vs wire grammar

Currency monetary scale and Steam textual serialization are separate concerns.

For example, EUR has a two-decimal minor-unit relationship, but this does not
imply that every Steam wire representation must literally contain two numeric
fraction digits.

The supported `33,--€` form demonstrates the distinction:

- canonical monetary interpretation remains EUR 33.00
- wire representation uses a commercial placeholder convention

Future live evidence could justify additional Steam lexical branches without
changing the underlying currency's monetary scale.

Unsupported lexical form does NOT mean "invalid currency representation in all
real-world contexts".

It means only:

> current PYCSON Steam V1 grammar has not declared this wire form supported.

---

## 18. Volume grammar

Source field:

`volume`

Canonical field:

`reported_volume`

Expected JSON type:

string

Supported lexical grammar:

`^(0|[1-9][0-9]*)$`

Examples:

- `"82"` → `82`
- `"87"` → `87`
- `"0"` → `0`

Normalization is exact base-10 integer conversion.

V1 MUST NOT:

- strip commas
- strip periods
- trim whitespace
- accept signs
- accept decimals
- coerce JSON numbers into strings
- guess thousands separators
- impose an invented maximum value

Examples currently unsupported:

- `"1,234"`
- `"1.234"`
- `"82 "`
- `" 82"`
- `"+82"`
- `"-1"`
- `"82.0"`
- `"00082"`
- `""`

An UNPARSEABLE volume does not by itself prevent a QuoteObservation from being
constructed if the monetary construction gate succeeds.

---

## 19. QuoteObservation construction gate

`QuoteObservation` preserves separate canonical monetary facts:

- `lowest_listing_price: Decimal | None`
- `median_price: Decimal | None`
- `reported_volume: int | None`

There is no connector-level merged/effective `price` field.

### 19.1 Both monetary source fields absent

If both monetary source fields are `ABSENT`:

- `SEMANTIC_NO_QUOTE`
- no QuoteObservation

### 19.2 Zero VALID monetary fields and at least one UNPARSEABLE field

- `PRICE_PARSE_ERROR`
- no QuoteObservation

### 19.3 At least one VALID monetary field

A QuoteObservation may be constructed.

For each monetary field:

- VALID → canonical Decimal
- ABSENT → canonical `None`
- UNPARSEABLE → canonical `None` plus durable normalization diagnostic

A VALID monetary fact is not discarded merely because another independent
monetary field is UNPARSEABLE.

However, `CURRENCY_RESPONSE_MISMATCH` is a response-level integrity failure and
overrides partial success.

### 19.4 Volume

Volume is not the QuoteObservation existence gate.

- VALID → canonical int
- ABSENT → `reported_volume = None`
- UNPARSEABLE → `reported_volume = None` plus durable diagnostic

---

## 20. No merged price and no fallback substitution

The connector MUST NOT implement behavior equivalent to:

`price = parse(lowest) or parse(median)`

It MUST NOT:

- choose one source price as "the" price
- silently replace a failed lowest price with median price
- silently replace a failed median price with lowest price
- reinterpret parser failure as source absence

Any later choice between lowest and median is an Engine/policy decision, not a
Connector fact-normalization decision.

---

## 21. Failure stages

Failures are grouped into three stages.

### PRE_REQUEST_FAILURE

Examples:

- `INVALID_REQUEST_INPUT`
- `UNSUPPORTED_APP_ID`
- `UNSUPPORTED_CURRENCY_ID`

attempt_count:

`0`

### TRANSPORT_HTTP_FAILURE

Examples:

- `TRANSPORT_ERROR`
- `HTTP_429`
- `HTTP_4XX`
- `HTTP_5XX`
- `HTTP_OTHER_NON_2XX`

attempt_count:

`1`

when a network attempt was actually made.

### RESPONSE_NORMALIZATION_FAILURE

Examples:

- `UNSUPPORTED_CONTENT_ENCODING`
- `UNSUPPORTED_CONTENT_TYPE`
- `DECODE_ERROR`
- `JSON_PARSE_ERROR`
- `SHAPE_ERROR`
- `SEMANTIC_FAILURE`
- `SEMANTIC_NO_QUOTE`
- `CURRENCY_RESPONSE_MISMATCH`
- `PRICE_PARSE_ERROR`

attempt_count:

`1`

These failures occur only after a real network attempt.

A field diagnostic does NOT automatically imply overall failure.

Example:

valid monetary price
+ UNPARSEABLE volume

→ overall connector success
→ QuoteObservation exists
→ volume diagnostic remains durable

---

## 22. FailureResult

Conceptual minimum:

FailureResult

- stage
- code
- endpoint_id
- request_identity_hash | None
- attempt_count
- http_status | None
- response_received_at | None
- occurred_at
- safe_message | None
- normalization_diagnostics | None

Exact implementation class/schema names may be chosen during implementation,
but these semantics must be preserved.

---

## 23. Successful result envelope

Round 3A requires normalization diagnostics and the resulting QuoteObservation
to have the same durable persistence lifecycle.

Therefore a successful connector result MUST provide a durable transport path
for BOTH:

- QuoteObservation
- NormalizationDiagnostics

Returning only a bare QuoteObservation is contract-incompatible because it would
make Round 3A persistence semantics impossible.

Conceptually:

SteamQuoteSuccess

- observation
- normalization_diagnostics
- endpoint_id
- request_identity_hash
- attempt_count = 1
- response_received_at

Top-level connector result is conceptually:

SteamQuoteFetchResult
=
SteamQuoteSuccess
|
FailureResult

The exact Python class names are not locked by this document.

---

## 24. Durable diagnostics

Normalization diagnostics are durable evidence.

They MUST NOT exist only as an ephemeral connector-local intermediate result.

Successful path:

NormalizationDiagnostics
+ QuoteObservation
→ persist as one logically atomic evidence unit

Failure path:

NormalizationDiagnostics
+ classified failure
→ persist even when no QuoteObservation exists

The exact Repository table/schema design is deferred.

However:

- Observation and its associated diagnostics must have unambiguous durable linkage
- successful Observation persistence cannot be treated as complete if required
  diagnostics fail to persist
- parser failure evidence must not disappear merely because no Observation exists

This is a contract requirement, not an optional observability enhancement.

---

## 25. Secret boundary

Neither success diagnostics nor FailureResult may persist:

- Cookie
- Authorization
- tokens
- session identifiers
- private authentication headers
- credential-bearing full requests

Raw response material may exist ephemerally in memory.

Any persisted raw material remains subject to the existing ADR-0002 redaction
and RawPayloadRef policy.

---

## 26. No stale fallback

V1 MUST NOT construct a new QuoteObservation from an old cached quote when the
current source request fails.

An older Observation remains an older Observation with its original
`observed_at`.

Freshness/actionability is evaluated downstream.

Connector failure cannot fabricate a fresh Observation timestamp for stale data.

---

## 27. Non-blocking watchpoints / known unknowns

These items do not block V1 implementation.

### ZERO_PRICE_WATCHPOINT

A lexically valid literal zero price normalizes to Decimal zero.

It MUST NOT be silently rewritten to missing.

No live source semantics for literal zero price have been established.

If observed, determine whether zero is a genuine market fact or has a source-side
special meaning before Engine logic treats it as actionable.

### ZERO_VOLUME_WATCHPOINT

`"0"` is lexically valid volume and normalizes to integer zero.

It MUST NOT be silently rewritten to missing.

Live semantics of literal zero volume have not been established.

### SUCCESS_FALSE_WATCHPOINT

No directly established live characterization of a Steam response containing:

`"success": false`

is promoted by this contract.

V1 nevertheless defines a fail-closed rule:

literal JSON boolean false
→ `SEMANTIC_FAILURE`
→ no QuoteObservation

This is a design rule, not a claim about already-characterized Steam behavior.

### HTTP_429_BODY_WATCHPOINT

Exact current HTTP 429 body/headers are not characterized.

Do not intentionally generate load in order to force a 429.

Capture naturally if encountered.

### AUTHENTICATED_BEHAVIOR_WATCHPOINT

Authenticated `priceoverview` behavior is not canonically characterized.

A previous browser authenticated-vs-anonymous comparison had ambiguous
mode-to-request binding and MUST NOT be used to claim that authenticated and
anonymous behavior is identical.

This is non-blocking because the anonymous/public V1 path is sufficient for the
connector design.

### VOLUME_SEMANTIC_MEANING_WATCHPOINT

Lexical parsing of Steam `volume` is defined.

Its business meaning is NOT verified by this contract.

Do not assume without independent project evidence that `reported_volume` means:

- active listing count
- 24-hour transaction count
- daily turnover
- any other specific liquidity metric

The canonical name `reported_volume` deliberately reports the source value
without asserting an unverified semantic interpretation.

Engine, risk, liquidity, and documentation code MUST NOT assign a more specific
meaning until independently verified.

---

## 28. Evidence-integrity note: nonexistent-item behavior

The connector MUST NOT perform a pre-request existence check for
`market_hash_name`.

That is a design decision independent of any specific nonexistent-item response.

A previous discussion referenced a purported live result equivalent to:

`{"success": true}`

for a nonexistent item.

That response is NOT promoted by this document to CURRENT DIRECT LIVE SOURCE
EVIDENCE unless the underlying probe package is attached/verified with the same
evidence standard used for other characterization samples.

Until such evidence is verified:

- do not cite that exact nonexistent-item response as a canonical fact
- do not rely on it in CURRENT_STATE
- do not rely on it in implementation comments/tests as observed Steam behavior

The V1 rule remains simply:

> market_hash_name existence is not guessed before the request; the live source
> response is authoritative.

---

## 29. Characterization evidence boundaries

Canonical Round 2 closure does NOT depend on an authenticated-vs-anonymous
equivalence claim.

The closure basis is that the anonymous/public request path is sufficient for V1.

Discarded/non-canonical comparison evidence MUST NOT be used to assert:

- authenticated and anonymous responses are identical
- authentication never changes Steam behavior
- authentication never changes rate limiting

Authenticated behavior remains a non-blocking known unknown.

Likewise, exact HTTP 429 response details remain a non-blocking known unknown.

---

## 30. Implementation boundary

At the close of this design contract:

Steam V1 connector implementation = NOT STARTED

This document authorizes no claim that:

- connector code exists
- tests pass
- a Repository persistence layer exists
- a real canonical AnalysisRun has completed
- EV calculation has run from the new connector
- a closed-loop real-data decision system exists

Implementation is a separate next phase and requires its own implementation,
test, evidence, review, and acceptance cycle.