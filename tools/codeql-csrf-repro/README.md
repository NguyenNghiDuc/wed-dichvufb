# Isolated CodeQL CSRF name-heuristic reproduction

This is a separate Maven/Spring Boot project used only by Issue #13. It is not a Maven module of GrowLab and is never included in the application JAR or Docker image.

## Scope

- Spring Boot 3.2.5 / Java 17.
- Read-only GET handlers named `loginPage`, `registerPage`, and `edit`.
- Negative control `viewLogin`.
- Diagnostic-only `editSelfEdgeProbe`: a syntactic self-call is guarded by `Boolean.FALSE.booleanValue()`, which is always false and never executes. It tests whether a Java call-graph self-edge changes serialization.
- A POST control protected by Spring Security's default CSRF filter.
- No database, external network integration, real account, credential, payment, or production data.

The fixture tests prove that the GET handlers return normally and that the unsafe POST rejects a missing CSRF token while accepting a test token. The GET handler names are heuristic candidates, not proof of an exploitable CSRF vulnerability.

## Local reproduction

From the repository root, with JDK 17 and Maven 3.8+:

```sh
mvn -B --no-transfer-progress -f tools/codeql-csrf-repro/pom.xml verify
```

## Workflow isolation and publication boundary

The CodeQL workflow deliberately uses separate databases:

1. `java-security` compiles only the GrowLab application.
2. `csrf-minimal-repro` compiles only this fixture in a separate CodeQL database. It runs only for the dedicated PR branch and uses `upload: never`.
3. The analysis job writes SARIF artifacts only after the path-graph log gate and SARIF metadata validation pass.
4. A separate artifact-only publisher is the only job with `security-events: write`. It does not checkout or compile repository source and runs only after successful analysis; fork PRs are excluded.

The analysis and fixture jobs are read-only with respect to Code Scanning. The fixture never publishes alerts. The official `java/csrf-unprotected-request-type` query remains enabled; it is not suppressed, renamed, or replaced.

Toolchain on the latest validated PR head: CodeQL Action v4.39.5, pinned at `915412ff23e8b7659517e607487dbeae018f2934`; CodeQL CLI bundle 2.27.6; Java 17.

## Exact-head evidence — 2026-11-29

- PR #62 head: `bc1b13dc4ae43b082cd26b806c93e6beaab318ed`.
- Main/base: `084f85dcaf1b39553298da18e021b7cbd688c990`.
- The validated executable/workflow change is `d30f79859ce9accc7188643036c0368b85754d01`; `bc1b13d` is the subsequent evidence-documentation commit.

### Java CI

[Run 46226502402](https://github.com/NguyenNghiDuc/wed-dichvufb/actions/runs/46226502402), job `141232655774`: **PASS**.

- Temurin Java 17.0.21.1 and PostgreSQL 16.16.
- Flyway collision/version guards passed; 16 versioned migrations were checked, and the upgrade fixture validated 17 migrations while migrating the existing schema through V16.
- Maven: 173 tests, 0 failures, 0 errors, 0 skipped; `BUILD SUCCESS`.
- Production-profile JAR health, landing-page, and register-CSRF smoke passed.
- Docker image build passed.
- Production-profile Docker runtime health smoke passed against the ephemeral PostgreSQL service; container health, actuator health, landing page, and register CSRF token checks passed.

### CodeQL

[Run 46226502393](https://github.com/NguyenNghiDuc/wed-dichvufb/actions/runs/46226502393): **FAIL CLOSED**.

| Job | Job ID | Result |
|---|---:|---|
| Analyze Java security | `141232656197` | FAIL — 3 missing-start-node errors |
| Isolated CSRF reproduction | `141232656457` | FAIL — 4 missing-start-node errors |
| Publish validated SARIF | `141233024742` | SKIPPED as required |

The combined application database reports missing path-graph start nodes `edit`, `registerPage`, and `loginPage`. The isolated fixture reports `editSelfEdgeProbe`, `edit`, `registerPage`, and `loginPage`. The CodeQL analyze steps complete, but the separate CLI re-interpretation gate fails. The SARIF metadata validators pass; staging and publication are skipped because the path-graph gate failed.

Artifacts downloaded from that run:

- Combined triage: [15295728154](https://github.com/NguyenNghiDuc/wed-dichvufb/actions/runs/46226502393/artifacts/15295728154).
- Isolated fixture: [15296148347](https://github.com/NguyenNghiDuc/wed-dichvufb/actions/runs/46226502393/artifacts/15296148347).

Direct ZIP inspection recorded SARIF 2.1.0 and `executionSuccessful: true` in both raw outputs. Combined SARIF has 11 results from other rules and 0 official CSRF results; the fixture has exactly 4 diagnostic self-edge results and 0 official CSRF results. The path-graph errors are present in CodeQL CLI logs, not as error-level SARIF invocation notifications. Therefore zero official CSRF results must **not** be interpreted as a clean or complete CSRF analysis.

## Source-level hypothesis for upstream review

At CodeQL tag `codeql-cli/v2.27.6`:

- `CsrfUnprotectedRequestTypeQuery.qll`, blob `80d100d3d9e11b538720bfb177639148d73074b6`.
- `CsrfUnprotectedRequestType.ql`, blob `cf5c0b385ccf2ac006ba7befb930c705d9e4480a`.

The QLL defines `unprotectedNameBasedStateChange` with `sinkMethod = sourceMethod`. The official path query exposes only `relevantEdge(pred, succ)`; that relation requires a CallGraph edge and reverse flow at both endpoints. The diagnostic query adds `pred = succ and unprotectedStateChange(pred, succ)` as an explicit self-edge and serializes four fixture results, while the official rule still produces zero CSRF results and the path-graph errors remain.

This is a reproducible source-level hypothesis for the missing-node export behavior, **not** maintainer acceptance, a confirmed upstream defect, or proof that the read-only fixture handlers are exploitable. Upstream [CodeQL PR #20083](https://github.com/github/codeql/pull/20083), merged 2025-07-18, introduced `relevantEdge` pruning to reduce path-graph output; it is relevant history, not an accepted fix for this repository's reproduction.

## Safety and acceptance

- Do not suppress `java/csrf-unprotected-request-type`, rename handlers to evade the heuristic, weaken CSRF, or publish diagnostic results as official alerts.
- Keep Issue #13 and PR #62 open/Draft until the official path graph is valid or a reviewed exception with alternative controls is accepted.
- Independent browser-session CSRF testing, webhook HMAC/replay/idempotency/concurrency review, published Code Scanning alert review, branch protection, and repository-owner/security review remain separate acceptance gates.
- No production deployment, real transaction, artificial engagement, secrets, or production data are used by this fixture.

## Exact-head evidence — 2026-12-02

- PR #62 head: 09d832ae4934122d661879e5305d7c9880c23ebc.
- Main/base: 084f85dcaf1b39553298da18e021b7cbd688c990.
- The path-log guard was hardened in b85d316fe13e9030a8312452b92d68110f464aac; 12 local unit tests and the exact-head CI test step passed. It now requires the official query interpretation and SARIF export markers, detects warning/note and multi-line path-graph failures, and de-duplicates GitHub runner annotation copies.
- 09d832ae4934122d661879e5305d7c9880c23ebc resolves the CLI from CODEQL_DIST first (with a RUNNER_TEMP fallback) and waits for artifact catalog visibility before downloading by immutable artifact ID.

### Java CI

[Run 46808620425](https://github.com/NguyenNghiDuc/wed-dichvufb/actions/runs/46808620425), job 143212861767: **PASS**.

- Temurin Java 17.0.21+2; application runtime Java 17.0.21.1.
- PostgreSQL 16.16; Flyway validated and applied 16 migrations through V16. The upgrade fixture migrated V11 to V16 after validating 17 migrations.
- Maven: 173 tests, 0 failures, 0 errors, 0 skipped; BUILD SUCCESS.
- Artifact round-trip, production-profile JAR smoke, Docker build, and production-profile Docker runtime health smoke: **PASS**.

### CodeQL

[Run 46808620465](https://github.com/NguyenNghiDuc/wed-dichvufb/actions/runs/46808620465): **FAIL CLOSED**.

- Combined job 143212862148: 3 distinct path-graph errors (edit, registerPage, loginPage).
- Isolated fixture job 143212861861: 4 distinct path-graph errors (editSelfEdgeProbe, edit, registerPage, loginPage).
- Publisher job 143213527077: **SKIPPED**.
- Combined artifact [15568798612](https://github.com/NguyenNghiDuc/wed-dichvufb/actions/runs/46808620465/artifacts/15568798612): 11 non-CSRF results and 0 official CSRF results; upload SARIF has 0 results.
- Fixture artifact [15569749493](https://github.com/NguyenNghiDuc/wed-dichvufb/actions/runs/46808620465/artifacts/15569749493): exactly 4 diagnostic self-edge results and 0 official CSRF results.
- Both re-interpreted SARIF files are 2.1.0, report successful execution, and have no error-level SARIF notifications. The CLI logs still contain the path-graph errors, so zero official findings is not a clean scan.

The previous intermediate run exposed two workflow issues: CLI lookup searched only RUNNER_TEMP, and artifact download raced the run catalog. Both are fixed in 09d832a and verified by the exact-head runs.

**Decision: keep PR #62 Draft.** Main remains 084f85dcaf1b39553298da18e021b7cbd688c990. The official CSRF path graph, upstream maintainer review, published-alert owner review, main branch protection, browser-session CSRF staging, webhook HMAC review, and W9 owner review remain blockers.
