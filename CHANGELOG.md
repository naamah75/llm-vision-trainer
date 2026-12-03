# Changelog

## 0.2.0 - 2026-12-03

- Add preview-and-confirm cleanup for courier retention, “Non corriere” examples and pending candidates.
- Include Trainer classified history and safely remove only unreferenced cache images.
- Improve cleanup reliability, rollback protection and structured error reporting.
- Redesign the Trainer card with compact responsive rows, carrier chips, slimmer navigation and a denser memory manager.

## 0.2.0-beta.4

- Redesign the Trainer card with compact responsive event rows, carrier chips and slimmer segmented navigation.
- Make the memory manager denser with compact cards, accessible mobile controls and a clear safe-cleanup toolbar with count previews.

## 0.2.0-beta.3

- Extend retention and “Non corriere” cleanup to the Trainer classified history.
- Quarantine only cache images that are no longer referenced by another record.
- Show separate preview counts for LLM Vision memory, classified history and cache files.
- Coordinate stale-preview checks and rollback across memory and Trainer history.

## 0.2.0-beta.2

- Fix cleanup confirmation on Python 3.14 by using `hmac.compare_digest`.
- Show structured backend errors instead of `[object Object]` in the card.

## 0.2.0-beta.1

- Add preview-and-confirm retention per courier with a configurable limit.
- Add safe cleanup for “Non corriere” memory examples.
- Add safe cleanup for pending candidates and their cached images.
- Back up state and quarantine files before every destructive cleanup.
- Reject stale cleanup previews and concurrent double submissions.

## 0.1.0 - 2026-11-29

- First stable release after the beta soak period.
- Verified end-to-end promotion of confirmed training examples into LLM Vision memory.
- Preserves transactional backup, rollback, and parallel memory-array consistency.


## 0.1.0-beta.2

- Promote confirmed classifications into LLM Vision memory with backup-before-write and rollback.
- Keep candidates queued when memory promotion fails.
- Make Lovelace custom-element registration idempotent.

All notable changes are documented here. This project follows Semantic Versioning.

## [0.1.0-beta.1] - Unreleased

### Added
- First HACS-installable beta custom integration.
- Bundled and automatically registered Lovelace card.
- Authenticated event classification and image endpoints.
- LLM Vision memory inspection, backup-before-write editing, rename, reorder and quarantine deletion.
- One-time import of legacy `ring_training.labels` classifications.

### Compatibility
- Initially tested against LLM Vision 1.7.1. Internal LLM Vision interfaces may change.
