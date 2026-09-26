# Steam V1 Implementation Specification

Version: v0.2  
Status: CONTENT LOGIC CLOSED / PASS — DOCUMENTATION GATE 1 REVIEW REQUIRED  
Canonicalization status: NOT YET CANONICALIZED  
Connector implementation status: NOT STARTED  
Codex coding authorization: NO

This specification translates the already-accepted Steam V1 design contract
into an implementable, mechanically testable engineering specification.

It does not reopen the Steam characterization or contract decisions.

If this implementation specification conflicts with the accepted Steam V1
contract, the accepted contract wins and this specification must be corrected.

---

## 0. Specification role

The implementation authority chain is:

Accepted Steam V1 Contract
→ Steam V1 Implementation Specification
→ Source Code + Mechanical Tests

This document must not redefine the Steam V1 contract.

Its purpose is to specify how already-accepted behavior is to be implemented,
tested, reviewed, and evidenced.

---

## 1. Implementation-round scope

This implementation round includes:

caller request
→ structural validation
→ request identity construction
→ policy validation
→ one HTTP GET attempt
→ complete-response receipt handling
→ content decoding
→ strict JSON parsing
→ semantic response gate
→ field normalization
→ QuoteObservation or FailureResult
→ normalization diagnostics carried in the result envelope

This round does NOT implement:

- SQLite or Repository persistence
- AnalysisRun orchestration
- EV computation
- risk computation
- decision logic
- BUFF integration
- scheduler
- daemon
- background polling
- automatic retry
- authenticated Steam transport
- trade/order execution
- stale-cache fallback

After this round is accepted, the project may claim:

- Steam V1 connector implementation exists
- mechanical tests pass

It may NOT claim:

- durable Repository persistence exists
- a real canonical Steam one-shot has succeeded
- EV integration exists
- a canonical closed-loop run exists
- A1 Reconstruction Anchor has been triggered

---

## 2. Proposed module boundary

The following layout is an implementation organization proposal, not a new
contract rule:

src/pycson/connectors/steam/
    __init__.py
    priceoverview.py
    normalization.py
    result_types.py

Suggested responsibilities:

priceoverview.py
- request validation
- request identity construction
- HTTP orchestration
- response-level classification
- QuoteObservation construction

normalization.py
- shared wire-field classification
- currency-marker inspection
- exact price grammar
- exact volume grammar

result_types.py
- connector-specific success/failure/diagnostic shapes

Suggested test layout:

tests/connectors/steam/
    test_request_identity.py
    test_normalization.py
    test_response_classification.py
    test_transport_policy.py
    test_quote_construction.py

The exact file split is an implementation choice.

Codex may propose fewer or differently named files, but may not use file layout
changes to weaken contract boundaries or test coverage.

---

## 3. Reuse existing R1 canonical types

The connector must reuse the already-accepted R1 canonical types and utilities.

Required reused concepts include:

- Observation
- ItemIdentity
- QuoteObservation
- Provenance
- AuthMode
- compute_request_identity_hash

The Steam implementation must NOT create a second canonical fact model such as:

- SteamQuoteObservation
- SteamObservation
- SteamItemIdentity

for the purpose of bypassing the existing R1 contracts.

Steam-specific result envelopes and normalization diagnostic types may be added.

---

## 4. SteamPriceOverviewRequest

The connector-specific immutable request is conceptually:

```python
@dataclass(frozen=True)
class SteamPriceOverviewRequest:
    canonical_item_key: str
    market_hash_name: str
    appid: str
    currency_id: str
````

All four fields are required.

There is NO implicit default for:

* appid
* currency_id

The caller must explicitly provide both.

### canonical_item_key

* supplied by caller
* must not be invented by the connector
* connector must not assume canonical_item_key == market_hash_name

### market_hash_name

Structural validation:

* must be a string
* must not be null
* must not be empty

The connector must NOT:

* trim it
* normalize it
* apply Unicode compatibility normalization
* decide whether it looks like a valid Steam item
* pre-check Steam item existence
* apply a character-set whitelist
* invent a maximum length without evidence

A whitespace-only non-empty string passes structural validation.

### appid

Implementation-level structural validation:

* must be a string
* must be non-empty
* no trim
* no normalization

Policy validation occurs later.

### currency_id

Implementation-level structural validation:

* must be a string
* must be non-empty
* no trim
* no normalization

Policy validation occurs later.

Removing defaults does not alter the accepted distinction:

hashability is structural;
supportability is policy.

For example:

appid = "570"
currency_id = "999"

may still be structurally hashable and receive a request_identity_hash before
being rejected by the V1 allowlist.

---

## 5. Request identity

The semantic endpoint identifier is:

steam.market.priceoverview

The semantic descriptor is exactly conceptually:

```python
{
    "endpoint_id": "steam.market.priceoverview",
    "appid": request.appid,
    "currency_id": request.currency_id,
    "market_hash_name": request.market_hash_name,
}
```

The connector must use the existing R1:

compute_request_identity_hash(...)

It must not implement a separate hashing algorithm.

Required ordering:

structural validation
→ semantic descriptor constructible?
→ if yes, compute request_identity_hash
→ policy allowlist validation

Therefore:

appid = "570"

may produce:

* valid request_identity_hash
* UNSUPPORTED_APP_ID
* attempt_count = 0

and:

currency_id = "999"

may produce:

* valid request_identity_hash
* UNSUPPORTED_CURRENCY_ID
* attempt_count = 0

request_identity_hash is None only when the semantic identity descriptor itself
cannot be constructed because required identity input is missing or structurally
invalid.

The following must NOT enter the request identity:

* HTTP GET method
* full URL
* query serialization
* percent encoding
* headers
* User-Agent
* Accept-Encoding
* Cookie
* Authorization
* tokens
* session identifiers
* timeout
* retry count
* timestamp
* request UUID
* latency
* remote IP

---

## 6. Currency mapping

The only supported V1 mappings are:

```python
{
    "1": "USD",
    "3": "EUR",
    "23": "CNY",
}
```

Unsupported currency ID:

* stage = PRE_REQUEST_FAILURE
* code = UNSUPPORTED_CURRENCY_ID
* attempt_count = 0

Canonical currency identity is determined from the request currency_id mapping.

It must NOT be inferred from a response marker.

Forbidden behavior includes:

"$" seen → infer USD

or:

"€" seen → infer EUR

Currency markers are only response-consistency evidence.

---

## 7. Transport implementation

Accepted implementation choice for V1:

Python standard library:

* http.client
* ssl.create_default_context()

This is an implementation choice, not a Steam contract requirement.

The choice is intended to provide explicit control over:

* redirect behavior
* TLS verification
* complete body reading
* HTTP status handling
* Content-Encoding handling

The implementation must not depend on a higher-level library silently:

* following redirects
* retrying
* decompressing unsupported formats
* mutating response bytes before contract checks

A different transport implementation would require review proving that all
accepted invariants remain mechanically testable.

---

## 8. HTTP request

V1 uses:

GET [https://steamcommunity.com/market/priceoverview/](https://steamcommunity.com/market/priceoverview/)

Semantic query inputs:

* appid
* currency
* market_hash_name

The currency query parameter must always be explicitly sent.

The connector must not rely on Steam's implicit/default currency behavior.

V1 must not send or require:

* Cookie
* Authorization
* session credential
* authenticated browser state

V1 transport policy:

* max_attempts = 1
* automatic_retries = 0

3xx responses must not be automatically followed.

A 3xx response is handled as a non-2xx HTTP failure.

---

## 9. Timeout

The contract requires timeout behavior to be:

* explicit
* positive
* finite
* excluded from request_identity_hash

Accepted V1 implementation default:

```python
timeout_seconds = 10.0
```

10.0 seconds is implementation configuration.

It is NOT a Steam semantic contract value.

Changing the timeout configuration does not change request identity.

The implementation must reject invalid timeout configuration such as:

* zero
* negative
* NaN
* infinity

before attempting the request.

---

## 10. TLS

TLS certificate verification must remain enabled.

The implementation must not use behavior equivalent to:

```python
ssl._create_unverified_context()
verify=False
CERT_NONE
```

TLS or certificate failure is:

* stage = TRANSPORT_HTTP_FAILURE
* code = TRANSPORT_ERROR
* attempt_count = 1
* response_received_at = None

---

## 11. response_received_at

response_received_at has one event-based meaning:

the UTC, exact-zero-offset timestamp assigned immediately after the complete HTTP
response body has been successfully received locally.

Conceptually:

```python
body = response.read()
response_received_at = clock()
```

The timestamp must not be assigned before the complete body read succeeds.

If body reading fails, including cases such as:

* IncompleteRead
* timeout during body transfer
* connection failure during body transfer

then:

response_received_at = None

For a successful QuoteObservation:

observation.observed_at == response_received_at

observed_at is client response-receipt time.

It is NOT a Steam source market-event time.

Failures use a separate:

occurred_at

representing failure detection/classification time.

occurred_at must not be reused as response_received_at.

---

## 12. Clock testability

Accepted implementation technique:

inject a clock abstraction, conceptually:

```python
clock: Callable[[], datetime]
```

Production default:

```python
datetime.now(timezone.utc)
```

Mechanical tests may provide a deterministic fixed clock.

This exists so tests can prove:

* response_received_at is assigned only after complete body receipt
* observed_at == response_received_at
* occurred_at is a separate failure timestamp

Clock injection is an implementation technique.

It does not enter request identity.

---

## 13. HTTP status classification

Any non-2xx response produces no QuoteObservation.

Classification:

429
→ HTTP_429

400–499 except separately handled 429
→ HTTP_4XX

500–599
→ HTTP_5XX

other non-2xx
→ HTTP_OTHER_NON_2XX

When a network attempt occurred:

attempt_count = 1

### Known non-2xx status + body read failure

If an HTTP status is already known, for example 429, but body transfer later
fails:

* primary code remains HTTP_429
* attempt_count = 1
* response_received_at = None
* an additional safe incomplete-body diagnostic may be retained

The known primary HTTP status must not be discarded and replaced with a generic
TRANSPORT_ERROR.

### HTTP 200 + incomplete body

If status is 200 but the body is not completely received:

* stage = TRANSPORT_HTTP_FAILURE
* code = TRANSPORT_ERROR
* attempt_count = 1
* response_received_at = None
* no QuoteObservation

---

## 14. Content-Encoding

Supported Content-Encoding values:

* header absent
* identity
* gzip

HTTP encoding token comparison may use normal case-insensitive HTTP token
semantics.

Unsupported examples include:

* br
* deflate
* gzip, br
* any other undeclared encoding

Unsupported encoding produces:

* stage = RESPONSE_NORMALIZATION_FAILURE
* code = UNSUPPORTED_CONTENT_ENCODING

For gzip:

* decompression must succeed strictly

Corrupt gzip is classified as:

* stage = RESPONSE_NORMALIZATION_FAILURE
* code = DECODE_ERROR

No separate GZIP_CORRUPT failure code is introduced in V1.

---

## 15. UTF-8 decoding

After Content-Encoding handling, response bytes are decoded using strict UTF-8:

```python
decoded = body.decode("utf-8", errors="strict")
```

Forbidden:

```python
errors="ignore"
errors="replace"
```

Invalid UTF-8:

* stage = RESPONSE_NORMALIZATION_FAILURE
* code = DECODE_ERROR

No Unicode compatibility normalization may occur before exact wire grammar
matching.

Forbidden before grammar matching:

* NFKC
* NFKD
* equivalent compatibility folding

---

## 16. Content-Type

Expected response media type:

application/json

Parameters may be present, for example:

application/json; charset=utf-8

If charset is explicitly declared, it must identify UTF-8.

Media type and charset token comparison may follow case-insensitive HTTP token
semantics.

A response identified as a non-JSON media type, such as:

text/html

must not be accepted merely because its body resembles JSON.

Unsupported response media type:

* stage = RESPONSE_NORMALIZATION_FAILURE
* code = UNSUPPORTED_CONTENT_TYPE

An explicit non-UTF-8 charset is also rejected under the response content-type
policy.

---

## 17. Strict JSON parser

JSON parsing must fail closed.

The implementation may use json.loads only if Python's permissive defaults are
overridden where required.

### Duplicate object keys

Duplicate keys at any object level:

→ JSON_PARSE_ERROR

Suggested implementation technique:

object_pairs_hook

### Non-finite numeric constants

The parser must reject:

* NaN
* Infinity
* -Infinity

Suggested implementation technique:

parse_constant = reject

### Syntax errors

Invalid JSON syntax:

→ JSON_PARSE_ERROR

No permissive parsing mode may silently accept ambiguous/non-standard JSON that
the contract requires to reject.

---

## 18. Top-level semantic shape

After strict JSON parsing:

Top-level result must satisfy:

```python
type(payload) is dict
```

A top-level:

* list
* scalar
* null
* other type

produces:

SHAPE_ERROR

### success field

success must exist and its value must satisfy:

```python
type(payload["success"]) is bool
```

This exact type requirement matters because Python bool is a subclass of int.

The connector must not accept:

* 1
* 0
* "true"
* "false"

as JSON boolean success values.

Missing success or wrong type:

→ SHAPE_ERROR

Literal JSON:

```json
{"success": false}
```

produces:

→ SEMANTIC_FAILURE

Tests and code comments must clearly state:

success:false handling is a fail-closed design rule.

It is NOT evidence that a live success:false Steam response has already been
characterized.

---

## 19. Shared field classification

The source fields:

* lowest_price
* median_price
* volume

must use the same wire-level presence/type classification rules.

A shared classification function is recommended conceptually, for example:

```python
classify_wire_field(payload, field_name)
```

Exact rules:

key absent
→ ABSENT

key present + non-empty JSON string
→ proceed to lexical normalization

key present + ""
→ UNPARSEABLE / EMPTY_STRING

key present + null
→ UNPARSEABLE / NULL_VALUE

key present + JSON number
→ UNPARSEABLE / WRONG_JSON_TYPE

key present + JSON boolean
→ UNPARSEABLE / WRONG_JSON_TYPE

key present + JSON object
→ UNPARSEABLE / WRONG_JSON_TYPE

key present + JSON array
→ UNPARSEABLE / WRONG_JSON_TYPE

The implementation must NOT collapse:

null → ABSENT

or:

"" → ABSENT

It must not coerce:

82 → "82"

or:

0 → "0"

---

## 20. Normalization diagnostic representation

Exact Python names are implementation choices.

Accepted conceptual state enum:

```python
class NormalizationState(Enum):
    ABSENT = "ABSENT"
    VALID = "VALID"
    UNPARSEABLE = "UNPARSEABLE"
```

Accepted conceptual immutable diagnostic shape:

```python
@dataclass(frozen=True)
class FieldNormalizationDiagnostic:
    field_name: str
    state: NormalizationState
    code: str | None
    raw_text: str | None
    raw_json_type: str | None
```

The essential invariant is:

ABSENT != UNPARSEABLE

UNPARSEABLE must retain enough safe source evidence for later audit.

Examples:

lowest_price = null

may produce conceptually:

state = UNPARSEABLE
code = NULL_VALUE
raw_json_type = "null"

and:

lowest_price = "1.234,56€"

may produce conceptually:

state = UNPARSEABLE
code = UNSUPPORTED_PRICE_FORMAT
raw_text = "1.234,56€"

The exact persistence encoding is not implemented in this round.

---

## 21. Currency marker algorithm

Currency-marker detection must happen before anchored price grammar matching.

Known markers:

USD = U+0024 DOLLAR SIGN
EUR = U+20AC EURO SIGN
CNY = U+00A5 YEN SIGN

For each non-empty monetary source string:

```python
foreign_present = any(
    known_marker_for_other_currency in raw
)

expected_present = expected_marker in raw

if foreign_present:
    marker_state = CONTRADICTORY
elif expected_present:
    marker_state = EXPECTED
else:
    marker_state = UNKNOWN
```

Priority:

CONTRADICTORY > EXPECTED > UNKNOWN

If both a foreign and expected marker occur, the result is CONTRADICTORY.

Example:

expected currency = EUR
raw = "$33,24€"

must produce:

* CURRENCY_RESPONSE_MISMATCH
* whole-response failure
* no QuoteObservation

It must not be accepted merely because the EUR grammar could otherwise find a
matching component.

Marker detection does not determine currency identity.

Currency identity remains derived from the request mapping.

---

## 22. Exact price grammars

Matching must use anchored/full-match semantics.

### EUR decimal

```regex
^[0-9]+,[0-9]{2}€$
```

Example:

"33,24€"
→ Decimal("33.24")

### EUR whole-price placeholder

```regex
^[0-9]+,--€$
```

Example:

"33,--€"
→ Decimal("33.00")

The grammar does not expand to:

* ",-"
* bare comma
* spaced variants
* thousands-separated variants

### CNY

```regex
^\u00A5\u0020[0-9]+\.[0-9]{2}$
```

Exact required prefix code points:

* U+00A5 YEN SIGN
* U+0020 ASCII SPACE

U+FFE5 FULLWIDTH YEN SIGN is unsupported.

### USD

```regex
^\u0024[0-9]+\.[0-9]{2}$
```

U+0024 DOLLAR SIGN is immediately followed by digits.

No spaces or fullwidth look-alike dollar sign are accepted.

### Decimal conversion

Canonical price values must be Decimal.

The implementation must not route through float.

Forbidden:

```python
Decimal(float(...))
```

---

## 23. Zero price watchpoint

Lexically valid zero values remain valid monetary facts.

Examples:

"$0.00"
"0,00€"
"¥ 0.00"

when they match their accepted currency grammar:

→ VALID
→ Decimal("0.00")

The implementation must not convert zero into:

* None
* ABSENT
* parser failure

The live business meaning of a zero Steam price remains UNKNOWN.

The connector does not interpret that business meaning.

---

## 24. Volume grammar

Source:

volume

Canonical field:

reported_volume

Expected source JSON type:

string

Exact grammar:

```regex
^(0|[1-9][0-9]*)$
```

Valid examples:

"0"
"1"
"82"

Invalid/unsupported examples:

"00"
"082"
" 82"
"82 "
"+82"
"-1"
"82.0"
"1,234"

JSON number:

82

is also invalid for the wire-type contract and is classified as
WRONG_JSON_TYPE before lexical grammar.

Conversion:

```python
int(raw, 10)
```

The implementation must not impose an invented maximum volume value.

---

## 25. Currency contradiction ordering

Response-level currency contradiction must be evaluated before the monetary
partial-success construction gate.

Example for an EUR request:

lowest_price = "$1.00"
median_price = "1,00€"

Even if median_price would otherwise be valid, the foreign USD marker means:

CURRENCY_RESPONSE_MISMATCH
→ no QuoteObservation

The implementation must not return partial success after a response-level
currency consistency failure.

---

## 26. QuoteObservation construction gate

Let the monetary normalization results be:

* lowest
* median

### Case A: both monetary fields ABSENT

lowest = ABSENT
median = ABSENT

→ SEMANTIC_NO_QUOTE
→ no QuoteObservation

### Case B: zero VALID monetary fields and at least one UNPARSEABLE monetary field

→ PRICE_PARSE_ERROR
→ no QuoteObservation

### Case C: at least one monetary field VALID

QuoteObservation may be constructed.

Per monetary field:

VALID
→ Decimal canonical value

ABSENT
→ None

UNPARSEABLE
→ None + normalization diagnostic

A valid monetary fact is not discarded merely because the sibling monetary
field is UNPARSEABLE.

CURRENCY_RESPONSE_MISMATCH remains a response-level failure and overrides this
partial-success rule.

### Volume

Volume is not the QuoteObservation existence gate.

VALID
→ int

ABSENT
→ reported_volume = None

UNPARSEABLE
→ reported_volume = None + normalization diagnostic

An UNPARSEABLE volume must not block Case C.

---

## 27. No merged price

The connector must not implement an effective/merged price.

Forbidden behavior includes:

```python
effective_price = lowest or median
price = parse(lowest) or parse(median)
```

The canonical connector output preserves:

* lowest_listing_price
* median_price

as separate source facts.

Any later choice between those values belongs to a future Engine/policy layer.

---

## 28. ItemIdentity construction

Steam V1 ItemIdentity must use:

canonical_item_key
= exact caller-provided canonical_item_key

source_item_name
= exact raw caller-provided market_hash_name

source_item_id
= None

The connector must not invent:

canonical_item_key = market_hash_name

unless the caller itself explicitly supplied the same value.

URL encoding is transport serialization only and must not replace the raw
source_item_name fact.

---

## 29. Provenance

Provenance is reused from the already-accepted R1 schema.

This Steam implementation specification does NOT introduce a new Provenance
schema.

The following concepts are treated as already-existing R1 Provenance fields and
are to be populated rather than redefined:

* connector_name
* connector_version
* endpoint_id
* parser_version
* normalizer_version
* auth_mode
* request_identity_hash
* raw_payload_ref

Steam V1 should populate them conceptually as:

connector_name = "steam"

endpoint_id = "steam.market.priceoverview"

auth_mode = ANONYMOUS

request_identity_hash = the calculated R1 request identity hash

raw_payload_ref = None
for this connector-only implementation round

Accepted initial implementation metadata constants:

connector_version = "1"
parser_version = "1"
normalizer_version = "1"

These three version values are implementation metadata.

They do not enter request_identity_hash.

They do not authorize a modification of the R1 Provenance schema.

If the implementation cannot populate the existing Provenance model without
modifying the accepted R1 layer, implementation must STOP and return to
GPT × Claude review rather than changing R1.

---

## 30. Observation ID

R1 Observation requires an observation identifier.

Accepted implementation technique:

production:
→ uuid4-generated identifier

mechanical tests:
→ injected deterministic id_factory

Observation ID:

* does not enter request_identity_hash
* does not determine source identity
* does not alter normalization results

ID generation is implementation technique, not Steam wire semantics.

---

## 31. Successful result envelope

The connector must not return only:

QuoteObservation

on success.

A successful connector result must conceptually carry:

```python
SteamQuoteSuccess(
    observation=...,
    normalization_diagnostics=...,
    endpoint_id=...,
    request_identity_hash=...,
    attempt_count=1,
    response_received_at=...,
)
```

Exact class names may differ.

The mandatory invariant is:

success result carries the QuoteObservation and its normalization diagnostics
together.

This preserves the Round 3A requirement that a future Repository can persist the
canonical observation and associated diagnostics as one logically atomic
evidence unit.

---

## 32. FailureResult

FailureResult must conceptually contain at least:

* stage
* code
* endpoint_id
* request_identity_hash | None
* attempt_count
* http_status | None
* response_received_at | None
* occurred_at
* safe_message | None
* normalization_diagnostics | None

An immutable dataclass is recommended.

safe_message must not contain:

* full credential-bearing request
* Cookie
* Authorization
* token
* session identifier
* private authentication header
* secret material

A field-level diagnostic does not automatically imply an overall connector
failure.

---

## 33. No raw persistence in this round

The raw HTTP response may exist ephemerally in process memory.

This implementation round must not create:

* raw-payload database
* raw-response disk cache
* debug response dump directory
* durable raw-response log

Future durable raw persistence belongs to the Repository phase and remains
subject to ADR-0002 redaction and RawPayloadRef governance.

---

## 34. No stale fallback

The connector must not implement behavior equivalent to:

```python
except Exception:
    return cached_old_quote
```

A failed current request must not create a fresh Observation using old data.

A previous Observation remains a previous Observation with its original
observed_at.

This implementation round should not introduce a quote cache.

---

## 35. Watchpoints / known unknowns translation

The six accepted Steam V1 watchpoints are not implementation blockers.

They must remain observable and must not be silently reinterpreted as already
resolved facts.

### ZERO_PRICE_WATCHPOINT

Implementation:

lexically valid zero remains Decimal zero.

Mechanical test:

zero is preserved and is not None.

Do not assign business meaning.

### ZERO_VOLUME_WATCHPOINT

Implementation:

"0" → 0

Mechanical test:

integer zero is preserved.

Do not assign liquidity meaning.

### SUCCESS_FALSE_WATCHPOINT

Implementation:

literal JSON boolean false
→ SEMANTIC_FAILURE

Mechanical test/comment must state:

this is a fail-closed design rule, not a characterized live Steam response.

### HTTP_429_BODY_WATCHPOINT

Implementation:

classification is driven by HTTP status, not an assumed fixed 429 body shape.

Mechanical tests must use arbitrary body content and prove that 429
classification does not depend on a contractually assumed body.

Do not intentionally generate live traffic to force a 429.

### AUTHENTICATED_BEHAVIOR_WATCHPOINT

V1 implementation is anonymous only.

It must not add:

* Cookie argument
* Authorization-header argument
* authenticated session injection

It must not claim:

anonymous behavior == authenticated behavior

### VOLUME_SEMANTIC_MEANING_WATCHPOINT

Connector output remains:

reported_volume

It must not rename or reinterpret that field as:

* daily_volume
* 24h_sales
* active_listings
* liquidity_score
* another more specific business meaning

until independently verified.

---

## 36. Mechanical test matrix

The mechanical suite must cover at least the following categories.

### Request / identity

Required tests:

* supported appid/currency
* unsupported appid still receives request_identity_hash
* unsupported currency still receives request_identity_hash
* structurally invalid identity descriptor produces no usable request hash
* empty market_hash_name rejected
* whitespace-only market_hash_name is not structurally rejected
* canonical_item_key is not invented
* request identity descriptor contains only the accepted semantic fields
* required appid must be explicitly supplied
* required currency_id must be explicitly supplied
* appid is not trimmed or normalized
* currency_id is not trimmed or normalized

### Transport

Required tests:

* single attempt only
* no retry
* 3xx not followed
* HTTP 429
* generic 4xx
* 5xx
* other non-2xx
* transport exception
* HTTP 200 incomplete body
* known non-2xx status + incomplete body
* TLS verification is not disabled
* timeout is explicit, positive, and finite
* timeout configuration does not alter request identity

### Encoding / JSON

Required tests:

* Content-Encoding absent
* identity
* valid gzip
* corrupt gzip → DECODE_ERROR
* unsupported encoding
* strict UTF-8
* invalid UTF-8
* non-JSON content type
* explicit non-UTF-8 charset
* duplicate JSON keys
* NaN
* Infinity
* -Infinity
* invalid JSON syntax
* top-level list
* missing success
* success integer 1
* success string "true"
* success false

### Shared field tri-state

For EACH of:

* lowest_price
* median_price
* volume

cover:

* absent
* non-empty string
* empty string
* null
* number
* bool
* object
* array

Tests must not cover only one field and infer the rest solely because a shared
helper happens to exist.

### Currency markers

Cover:

* expected marker only
* foreign marker only
* expected + foreign markers
* no known marker

### Price grammar

For every accepted grammar include:

* positive fixture
* zero boundary fixture
* close-but-invalid fixture
* unsupported spacing
* unsupported Unicode look-alike where relevant
* unsupported thousands separator

### Volume grammar

Cover:

* "0"
* ordinary positive integer
* leading zero
* surrounding whitespace
* sign
* decimal form
* thousands separator
* JSON numeric type

### Partial success

Cover:

* lowest valid / median absent
* lowest absent / median valid
* lowest valid / median unparseable
* lowest unparseable / median valid
* both absent
* both unparseable
* valid price / volume unparseable
* currency contradiction overrides otherwise-valid sibling price

---

## 37. Test philosophy

A test does not pass merely because code does not crash.

Tests must assert the actual contract-relevant result fields as applicable,
including:

* stage
* code
* attempt_count
* request_identity_hash presence/value properties
* http_status
* response_received_at
* occurred_at relationship where relevant
* normalization state
* normalization diagnostic code
* Decimal price value
* reported_volume

Mechanical tests must not bypass the parser by supplying only already-normalized
Python dictionaries where the behavior under test starts at bytes/HTTP metadata.

Where practical, response fixtures should exercise:

bytes
→ HTTP metadata
→ decoding
→ JSON
→ semantic gate
→ normalization

The mechanical suite must test the locked behavior, not a wider/easier substitute.

---

## 38. No live network in mechanical tests

Mechanical tests must perform NO real Steam requests.

Use an injected/fake transport boundary.

The suite must be:

* repeatable
* deterministic
* independent of Steam uptime
* independent of rate limiting
* independent of external market changes

Mechanical test PASS is not equivalent to real-data run verification.

A real Steam one-shot is a separate later acceptance phase.

---

## 39. Transport injection

The transport seam must allow mechanical testing without network access while
preserving the accepted lifecycle semantics.

A simplistic completed-response shape might be conceptually:

```python
TransportResponse(
    status: int,
    headers: Mapping[str, str],
    body: bytes,
)
```

but the testing seam must still allow representation of:

* body read failure
* incomplete response
* known HTTP status + later body-read failure
* response_received_at only after complete body receipt

Therefore the implementation may instead use a transport abstraction where:

the transport performs request + complete-body read
and either:

* returns a completed response object

or:

* raises a structured transport/body-read failure carrying any already-known
  HTTP status

Exact implementation is an engineering choice.

The fake transport must not erase the real HTTP lifecycle semantics merely to
make tests easier.

---

## 40. Real Steam one-shot gate

A live Steam request is NOT part of this implementation-round acceptance.

Only after the connector implementation and mechanical tests are independently
reviewed and accepted may a later phase perform:

one manually triggered real Steam request

That separate phase will validate actual:

* request
* response
* QuoteObservation
* timestamps
* normalization diagnostics
* request identity hash

If the live source produces a wire format not supported by the accepted
contract:

FAIL CLOSED
→ capture evidence
→ review evidence
→ decide whether contract grammar should later expand

The implementation must not react to an unexpected live format by improvising:

* stripping unusual characters
* replacing punctuation
* falling back to float
* silently widening grammar

just to make the request succeed.

---

## 41. Codex implementation delivery requirements

After this implementation specification has itself completed documentation
canonicalization and the Human Gate authorizes coding, Codex may perform ONLY:

* Steam V1 connector implementation
* Steam V1 mechanical tests
* local mechanical test execution

Codex must NOT:

* commit
* push
* perform live Steam requests
* implement Repository persistence
* implement EV
* implement decision logic
* implement scheduler
* implement BUFF
* modify unrelated project areas
* silently modify accepted R1 contracts

Codex delivery must include literal evidence:

* git status --short
* complete changed-file list
* complete source for changed implementation files
* complete test source
* full git diff
* exact test command
* literal test execution output
* SHA256 of changed files

Natural-language statements such as:

"all tests passed"

are not execution evidence.

### R1 NO-TOUCH GATE

Codex implementation delivery MUST demonstrate, via literal git diff evidence
covering the ENTIRE changed-file list rather than one assumed file path, that
none of the following already-accepted R1 symbols have been modified, wherever
they are actually defined in the repository:

* Provenance
* Observation
* QuoteObservation
* ItemIdentity
* AuthMode
* compute_request_identity_hash

Before this gate is exercised, Codex must first state, with raw repository
evidence rather than narration, which file or files currently define each of
these symbols.

Acceptable raw evidence includes repository commands such as grep/search/file
listing output that directly identifies the current definitions.

The implementation diff must then be checked against the complete definition
file set discovered by that evidence.

No hardcoded assumption about a single R1 file path is sufficient.

If any change to a file defining one of these R1 symbols appears in the
implementation diff:

IMPLEMENTATION REVIEW = FAIL

Codex must not rationalize the modification as "needed by Steam".

Codex must not silently extend R1.

Codex must stop and return the issue to GPT × Claude review.

"Codex says R1 was not changed" is not evidence.

Literal repository evidence + git diff is evidence.

---

## 42. Implementation acceptance gate

The Steam V1 connector implementation round passes only if all of the following
are satisfied:

* implementation matches this canonical implementation specification
* implementation remains faithful to the accepted Steam V1 contract
* mechanical tests exercise the locked grammar
* mechanical tests exercise tri-state field semantics
* mechanical tests exercise failure taxonomy
* mechanical tests exercise request-identity ordering
* mechanical tests exercise transport policy
* literal test execution passes
* no live Steam network request occurred
* no secrets were introduced
* no unrelated repository modification occurred
* R1 NO-TOUCH GATE passes using raw repository evidence and full diff review
* no Repository persistence was implemented
* no EV or decision work was implemented
* no scheduler or BUFF work was implemented

Acceptance sequence:

GPT implementation review
+
Claude independent implementation review
+
Human Gate

Only after all three are satisfied may the accepted implementation be committed
and pushed.

After implementation commit/push, the next separate phase is:

REAL STEAM ONE-SHOT

Mechanical test success alone does not trigger A1.

A1 remains governed by the existing requirement for the first successful
canonical closed loop:

real Steam data
→ Observation
→ validation
→ EV
→ decision

with corresponding code, tests, and runtime evidence all present.

---

## 43. R1 ItemIdentity compatibility amendment

**Scope:** narrow compatibility clarification only

This amendment does **not** modify the accepted Steam V1 Contract.

It does **not** modify R1.

It does **not** change:

* Steam request structural-validation semantics;
* Steam request identity semantics;
* the accepted Steam semantic descriptor;
* the accepted distinction between structural hashability and policy supportability.

Its purpose is to resolve the discovered compatibility gap between otherwise
structurally accepted Steam V1 request values and the already-accepted R1
`ItemIdentity` representation requirements.

---

### 43.1 Request-object construction boundary

`SteamPriceOverviewRequest` retains four required fields:

```text
canonical_item_key
market_hash_name
appid
currency_id
```

The current connector public entrypoint accepts an already-constructed
`SteamPriceOverviewRequest`.

Failure to supply a required constructor argument means the request object
cannot be constructed and therefore does not enter the connector
`FailureResult` lifecycle.

This is distinct from passing an already-constructed but structurally invalid
request object to the connector.

No rule in this amendment authorizes the connector to invent a missing
`canonical_item_key`.

---

### 43.2 Invalid timeout classification

Invalid timeout configuration, including:

```text
non-accepted timeout type
zero
negative
NaN
infinity
```

produces:

```text
stage = PRE_REQUEST_FAILURE
code = INVALID_TIMEOUT
attempt_count = 0
```

Because timeout validation occurs after request identity construction:

```text
request_identity_hash = the hash computed earlier in the pre-request sequence
```

No network attempt occurs.

`timeout_seconds` remains excluded from request identity.

`INVALID_TIMEOUT` is a connector failure classification for invalid local
transport configuration. It does not imply any Steam-side rejection.

---

### 43.3 R1 ItemIdentity representability preflight

After:

```text
1. structural validation
2. request_identity_hash construction
3. appid allowlist validation
4. currency allowlist validation
5. timeout validation
```

and before any HTTP transport attempt, the connector must verify that the exact
caller-provided identity values required for future R1 `ItemIdentity`
construction can be represented by the accepted R1 model without mutation.

The checked mappings are:

```text
request.canonical_item_key
→ ItemIdentity.canonical_item_key
```

and:

```text
request.market_hash_name
→ ItemIdentity.source_item_name
```

Steam V1 uses:

```text
ItemIdentity.source_item_id = None
```

so no caller-input representability check is required for
`source_item_id` in V1.

The representability preflight must operate on the exact caller-provided values.

It must not make a value representable by:

```text
trimming
normalizing
Unicode compatibility normalization
replacement
substitution
other mutation
```

A value may therefore:

```text
pass Steam structural validation
→ participate in request identity hashing where applicable
→ pass Steam policy validation
→ still fail R1 ItemIdentity representability
```

A whitespace-only non-empty string is the known compatibility case motivating
this amendment:

```text
" "
```

remains structurally accepted under the existing Steam structural-validation
rule, while accepted R1 `ItemIdentity` rejects it as an empty-after-strip
identity string.

Such a failure produces:

```text
stage = PRE_REQUEST_FAILURE
code = UNREPRESENTABLE_ITEM_IDENTITY
attempt_count = 0
request_identity_hash = the hash computed in step 2 of the pre-request order
```

No HTTP request is attempted.

The connector must detect this incompatibility during the pre-request
representability gate rather than allowing it to surface later as an uncaught
`ItemIdentity` construction exception.

---

### 43.4 Meaning and boundaries of UNREPRESENTABLE_ITEM_IDENTITY

`UNREPRESENTABLE_ITEM_IDENTITY` must **not** be interpreted as evidence that
Steam rejected, or would reject, the supplied item identity.

It means only:

> The exact caller-provided identity value cannot be faithfully represented by
> the already-accepted R1 `ItemIdentity` model without mutation.

This is a local canonical-model compatibility classification.

It is not a Steam source-validity judgment.

#### 43.4.1 Existing Contract §3.4 rules restated here

The connector must not:

```text
- substitute market_hash_name for canonical_item_key
  (restated from Contract §3.4)

- invent canonical_item_key
  (restated from Contract §3.4)
```

#### 43.4.2 Amendment-specific compatibility constraints

The connector must not:

```text
- trim or otherwise mutate the value merely to make it R1-representable;

- create a second Steam-specific canonical identity model in order to bypass
  the accepted R1 ItemIdentity model;

- modify R1 merely to make this Steam V1 input pass;

- defer a known representability incompatibility until QuoteObservation
  construction.
```

The representability check must therefore be fail-closed and pre-transport.

---

### 43.5 Pre-request precedence

The accepted Steam V1 pre-request order is:

```text
structural validation
→ request identity construction
→ appid allowlist validation
→ currency allowlist validation
→ timeout validation
→ R1 ItemIdentity representability preflight
→ HTTP transport
```

When multiple pre-request failures coexist, the first applicable failure in
this order is primary.

Therefore:

```text
unsupported appid
+ unrepresentable identity
→ UNSUPPORTED_APP_ID
```

```text
supported appid
+ unsupported currency_id
+ unrepresentable identity
→ UNSUPPORTED_CURRENCY_ID
```

```text
supported appid/currency
+ invalid timeout
+ unrepresentable identity
→ INVALID_TIMEOUT
```

```text
otherwise valid pre-request state
+ unrepresentable identity
→ UNREPRESENTABLE_ITEM_IDENTITY
```

This ordering preserves the already-established structural → identity-hash →
policy sequence and adds the new representability gate only after the existing
appid, currency, and timeout checks and before transport.

---

### 43.6 Required mechanical tests

The mechanical Steam V1 test suite must include explicit regression coverage
for the compatibility behavior introduced by this amendment.

No test in this section may perform a live Steam request.

An injected or fake transport must be used so that the suite can mechanically
prove whether transport was or was not reached.

#### 43.6.1 Whitespace-only market_hash_name

Given:

```text
market_hash_name = whitespace-only non-empty string
canonical_item_key = otherwise representable
appid = supported
currency_id = supported
timeout = valid
```

expected:

```text
stage = PRE_REQUEST_FAILURE
code = UNREPRESENTABLE_ITEM_IDENTITY
attempt_count = 0
HTTP transport calls = 0
```

---

#### 43.6.2 Whitespace-only canonical_item_key

Given:

```text
canonical_item_key = whitespace-only non-empty string
market_hash_name = otherwise representable
appid = supported
currency_id = supported
timeout = valid
```

expected:

```text
stage = PRE_REQUEST_FAILURE
code = UNREPRESENTABLE_ITEM_IDENTITY
attempt_count = 0
HTTP transport calls = 0
```

---

#### 43.6.3 Both identity values whitespace-only

Given:

```text
canonical_item_key = whitespace-only non-empty string
market_hash_name = whitespace-only non-empty string
```

with otherwise valid pre-request inputs, expected:

```text
one FailureResult
code = UNREPRESENTABLE_ITEM_IDENTITY
attempt_count = 0
HTTP transport calls = 0
```

The connector must not emit two independent primary failures for the two
unrepresentable fields.

---

#### 43.6.4 Appid precedence over representability

Given simultaneously:

```text
appid = unsupported
identity field(s) = whitespace-only
```

expected:

```text
code = UNSUPPORTED_APP_ID
attempt_count = 0
HTTP transport calls = 0
```

This proves the precedence defined in Section 43.5.

---

#### 43.6.5 Currency precedence over representability

Given:

```text
appid = supported
currency_id = unsupported
identity field(s) = whitespace-only
```

expected:

```text
code = UNSUPPORTED_CURRENCY_ID
attempt_count = 0
HTTP transport calls = 0
```

---

#### 43.6.6 Timeout precedence over representability

Given:

```text
appid = supported
currency_id = supported
timeout = invalid
identity field(s) = whitespace-only
```

expected:

```text
code = INVALID_TIMEOUT
attempt_count = 0
HTTP transport calls = 0
```

---

#### 43.6.7 request_identity_hash preservation

For an `UNREPRESENTABLE_ITEM_IDENTITY` failure, the returned
`request_identity_hash` must equal an independently computed R1
`compute_request_identity_hash(...)` result for the same accepted Steam semantic
descriptor:

```python
{
    "endpoint_id": "steam.market.priceoverview",
    "appid": request.appid,
    "currency_id": request.currency_id,
    "market_hash_name": request.market_hash_name,
}
```

The test must not obtain its expected value by calling the same connector helper
whose result is under test.

This guards against accidentally omitting or recomputing the request identity
after representability failure.

---

#### 43.6.8 No silent identity mutation

For non-whitespace, representable caller values, mechanical tests must prove
that the representability preflight does not:

```text
trim
normalize
replace
rewrite
substitute
```

either:

```text
canonical_item_key
```

or:

```text
market_hash_name
```

The exact caller-provided values must remain the values later supplied to:

```text
ItemIdentity.canonical_item_key
ItemIdentity.source_item_name
```

respectively.

This is a regression guard against solving representability failures through
silent mutation.

---

### 43.7 Amendment non-goals

This amendment does not authorize:

```text
R1 modification
Steam Contract modification
new Steam source assumptions
live characterization
Repository implementation
EV implementation
decision logic
scheduler work
BUFF integration
commit
push
live Steam requests
```

It also does not resolve the separate non-blocking R1 documentation issue
concerning the historical statement that equality between
`canonical_item_key` and `source_item_name` is a Steam V1 convention.

That documentation issue remains outside this amendment.

---
