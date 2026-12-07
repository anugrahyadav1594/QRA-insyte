# Accessibility & Mobile Manual Verification Checklist

Automated checks (Vitest, `@axe-core/playwright`, and Playwright viewport/keyboard/reduced-motion tests) cover structural rules, WCAG 2.1 AA contrast on DOM elements, `>= 44x44` CSS px hit targets, `200%` text zoom, and zero horizontal overflow on all built screens (`/`, `/tutorial`, `/tutorial/complete`, `/third-party-notices`, `/dev-chart-spike`, and `/dev-screens` covering Stage 5 form, Assessment entry/case/result, Profile, and Codex).

The following checks **cannot be verified by automation** and remain **UNVERIFIED** until tested on physical hardware and assistive technologies:

## Real Phone Touch & Gestures
- [ ] **UNVERIFIED:** Physical iOS Safari and Android Chrome touch drag on `zone-handle-high` and `zone-handle-low` without triggering browser edge back-swipe or accidental page scroll.
- [ ] **UNVERIFIED:** Physical phone `Pan` (one-finger drag) → `Zoom` (two-finger pinch) → `Draw` mode switching and `Exit Draw Mode` ergonomics.
- [ ] **UNVERIFIED:** Safe-area inset clearance on notched/Dynamic Island/home-indicator devices in portrait and landscape orientations (including sticky action bars on `/tutorial` and Assessment Case).

## Screen Readers
- [ ] **UNVERIFIED:** VoiceOver (macOS & iOS) walkthrough of `/`, `/tutorial`, `/tutorial/complete`, `/third-party-notices`, Stage 5 form (`aria-describedby` error announcements), Assessment entry/case/result, Profile, Codex, and chart live announcements (`chart-live-readout`, `ReconnectBanner` assertive live region, `aria-expanded` panel toggles).
- [ ] **UNVERIFIED:** TalkBack (Android) walkthrough of `/`, `/tutorial`, `/tutorial/complete`, Stage 5 form, Assessment entry/case/result, Profile, Codex, and chart zone slider (`role="slider"`, `aria-valuetext`).

## Visual & Canvas Contrast on Device
- [ ] **UNVERIFIED:** Canvas contrast check for rendered candlesticks (`#15803d` up / `#b91c1c` down), chart grid lines (`#e2e8f0` on `#ffffff`), and zone overlay fill (`rgba` sky-400/20 with `#075985` border) against WCAG 2.1 non-text contrast (3:1) on physical displays under bright ambient light and True Tone / Night Shift modes.

## Keyboard-Only Walkthrough
- [ ] **UNVERIFIED:** End-to-end human keyboard-only walkthrough across all built routes (Level 1 entry, Tutorial shell, Tutorial complete, Stage 5 form, Assessment entry/case/result, Profile, Codex, Third-party notices) verifying logical tab order, focus visibility against every background, and zero focus traps.
