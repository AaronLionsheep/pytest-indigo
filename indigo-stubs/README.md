# Indigo stubs

Type stubs for the `indigo` module, from the Indigo project. pytest-indigo's coverage audit (`python -m pytest_indigo.audit`) reads them as the definition of Indigo's API, and the mock's enumerations are numbered in their order.

## Source
- **From:** the Indigo project. Per the header of `__init__.pyi`, they are generated from Indigo's Boost.Python bindings, `indigo_base.py`, `plugin_base.py` and the server commands documentation.
- **Copied into this repo:** 2026-05-17, in commit `827d82d`.
- **Indigo release:** not recorded in the files. They include API 3.7's `event_data` on `indigo.actionGroup.execute`, but not API 3.9's tag APIs, nor API 3.2's `indigo.server.getReflectorStatus()`.

Don't edit these files by hand. Report gaps, such as APIs that plugins use but the stubs don't declare, to the Indigo team. When updating the copy, replace the files and update this section.
