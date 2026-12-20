# Changelog

## [0.5.0](https://github.com/AaronLionsheep/pytest-indigo/compare/0.4.1...0.5.0) (2026-12-20)


### Features

* add --check and --update to the coverage audit, and run --check in CI ([#77](https://github.com/AaronLionsheep/pytest-indigo/issues/77)) ([de2b9c5](https://github.com/AaronLionsheep/pytest-indigo/commit/de2b9c5ccfb272cff01db958b95ad785f1ecc36c))
* add the API version map and check it in the coverage audit ([#81](https://github.com/AaronLionsheep/pytest-indigo/issues/81)) ([674a1dd](https://github.com/AaronLionsheep/pytest-indigo/commit/674a1ddeb2879d67073fd11b799ffb68b300be34))
* count members inherited from outside the mock's package as missing in the coverage audit ([#79](https://github.com/AaronLionsheep/pytest-indigo/issues/79)) ([4e0c5a1](https://github.com/AaronLionsheep/pytest-indigo/commit/4e0c5a1923003caa768d2a06837ac72c97c5c8c6))
* gate parameters with [@min](https://github.com/min)_api_version(params=) ([#80](https://github.com/AaronLionsheep/pytest-indigo/issues/80)) ([a401566](https://github.com/AaronLionsheep/pytest-indigo/commit/a401566745eaddfad682546fbf707fb9d9e0bee2))
* implement element collection lookups and device filters for indigo.devices ([#82](https://github.com/AaronLionsheep/pytest-indigo/issues/82)) ([b9f4984](https://github.com/AaronLionsheep/pytest-indigo/commit/b9f498470746d69fce222397ce50ab474681ba2c))
* match PluginBase to Indigo's plugin_base.py ([#73](https://github.com/AaronLionsheep/pytest-indigo/issues/73)) ([c2e1eb8](https://github.com/AaronLionsheep/pytest-indigo/commit/c2e1eb8b56a6269a93ccfdd2f108d629212452d0))


### Miscellaneous Chores

* **deps:** update googleapis/release-please-action digest to 27f1e90 ([#86](https://github.com/AaronLionsheep/pytest-indigo/issues/86)) ([2d3285c](https://github.com/AaronLionsheep/pytest-indigo/commit/2d3285cd7adecc6c7c0a971bf97869688ed52c6f))
* **deps:** update googleapis/release-please-action digest to 551209b ([#84](https://github.com/AaronLionsheep/pytest-indigo/issues/84)) ([bc69820](https://github.com/AaronLionsheep/pytest-indigo/commit/bc698205905077c87c332693cb1f7558c456d5b1))
* **deps:** update marocchino/sticky-pull-request-comment action to v4.0.2 ([#85](https://github.com/AaronLionsheep/pytest-indigo/issues/85)) ([f8aea62](https://github.com/AaronLionsheep/pytest-indigo/commit/f8aea62fca06c983febfdde9f16ae153e5ebbf09))

## [0.4.1](https://github.com/AaronLionsheep/pytest-indigo/compare/0.4.0...0.4.1) (2026-12-13)


### Bug Fixes

* stop indigo.server.log and getPlugin raising NotImplementedException ([#72](https://github.com/AaronLionsheep/pytest-indigo/issues/72)) ([8b47ef8](https://github.com/AaronLionsheep/pytest-indigo/commit/8b47ef84c4084670f4393aa96968573d2838795e))

## [0.4.0](https://github.com/AaronLionsheep/pytest-indigo/compare/0.3.0...0.4.0) (2026-12-13)


### ⚠ BREAKING CHANGES

* scaffold the mock's empty members with --scaffold ([#66](https://github.com/AaronLionsheep/pytest-indigo/issues/66))

### Features

* add a coverage audit for the Indigo mock ([#59](https://github.com/AaronLionsheep/pytest-indigo/issues/59)) ([6ad0e06](https://github.com/AaronLionsheep/pytest-indigo/commit/6ad0e06890db96228463aac647c002fcbbeb685a))
* rank the Indigo APIs plugins use with --usage ([#63](https://github.com/AaronLionsheep/pytest-indigo/issues/63)) ([6246129](https://github.com/AaronLionsheep/pytest-indigo/commit/62461297605ff61e24fb3e6c416cb79fd3cc205f))
* report signature drift between the Indigo stubs and the mock ([#60](https://github.com/AaronLionsheep/pytest-indigo/issues/60)) ([fa28b34](https://github.com/AaronLionsheep/pytest-indigo/commit/fa28b3472dbfe312ae9cee34d1e87a9ddf6375f5))
* scaffold the classes, constants and indigo.utils the mock was missing ([#71](https://github.com/AaronLionsheep/pytest-indigo/issues/71)) ([036f682](https://github.com/AaronLionsheep/pytest-indigo/commit/036f682a27b4a13d02a2943c0409a8c22053b114))
* scaffold the mock's empty members with --scaffold ([#66](https://github.com/AaronLionsheep/pytest-indigo/issues/66)) ([a779ab8](https://github.com/AaronLionsheep/pytest-indigo/commit/a779ab8a9a64ecb05743d492951d2bd16966a580))


### Miscellaneous Chores

* always use semantic commits for Renovate PRs ([#27](https://github.com/AaronLionsheep/pytest-indigo/issues/27)) ([4587607](https://github.com/AaronLionsheep/pytest-indigo/commit/4587607b11cbd4d4d0868603e11db84bfa03cdf6))
* **deps:** update dependency python to 3.15 ([#26](https://github.com/AaronLionsheep/pytest-indigo/issues/26)) ([01c6446](https://github.com/AaronLionsheep/pytest-indigo/commit/01c644627e3a3c2e22f91008e2bd35eea3aadd08))
* **deps:** update googleapis/release-please-action digest to 668c1de ([#67](https://github.com/AaronLionsheep/pytest-indigo/issues/67)) ([58111dc](https://github.com/AaronLionsheep/pytest-indigo/commit/58111dc2b475611576971af3d720a6d94152c996))
* **deps:** update marocchino/sticky-pull-request-comment action to v4 ([#68](https://github.com/AaronLionsheep/pytest-indigo/issues/68)) ([42c0c58](https://github.com/AaronLionsheep/pytest-indigo/commit/42c0c58f9c8d237e520e6f189da246c78fad92b1))
* keep breaking changes on 0.x until 1.0 ([#70](https://github.com/AaronLionsheep/pytest-indigo/issues/70)) ([7409f8e](https://github.com/AaronLionsheep/pytest-indigo/commit/7409f8e08eae4caae29d0c07981d44325758d5ce))
* run tests on Linux, add diff coverage and release-please ([#24](https://github.com/AaronLionsheep/pytest-indigo/issues/24)) ([9b0bf3b](https://github.com/AaronLionsheep/pytest-indigo/commit/9b0bf3ba2ba705350e65e9c92df6f3ff612bbe8e))


### Docs

* add roadmap to 1.0 ([#45](https://github.com/AaronLionsheep/pytest-indigo/issues/45)) ([b30f0ea](https://github.com/AaronLionsheep/pytest-indigo/commit/b30f0ead1b1360e5e9cb7f346b772265b76b8592))
* plan running the suite against several API versions ([#61](https://github.com/AaronLionsheep/pytest-indigo/issues/61)) ([22bf7a7](https://github.com/AaronLionsheep/pytest-indigo/commit/22bf7a7a126a82a41421c10816bb0ae2db39e4ed))
