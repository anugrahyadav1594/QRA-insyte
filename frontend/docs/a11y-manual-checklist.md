# Accessibility & Mobile Manual Verification Checklist

Automated checks (Vitest, `@axe-core/playwright`, and Playwright viewport/keyboard/reduced-motion tests) cover structural rules, WCAG 2.1 AA contrast on DOM elements, `>= 44x44` CSS px hit targets, `200%` text zoom, and zero horizontal overflow on currently built screens (`/`, `/tutorial`, `/tutorial/complete`, `/dev-chart-spike`).

The following checks **cannot be verified by automation** and remain **UNVERIFIED** until tested on physical hardware and assistive technologies:

## Real Phone Touch & Gestures
- [ ] **UNVERIFIED:** Physical iOS Safari and Android Chrome touch drag on `zone-handle-high` and `zone-handle-low` without triggering browser edge back-swipe or accidental page scroll.
- [ ] **UNVERIFIED:** Physical phone `Pan` (one-finger drag) → `Zoom` (two-finger pinch) → `Draw` mode switching and `Exit Draw Mode` ergonomics.
- [ ] **UNVERIFIED:** Safe-area inset clearance on notched/Dynamic Island/home-indicator devices in portrait and landscape orientations.

## Screen Readers
- [ ] **UNVERIFIED:** VoiceOver (macOS & iOS) walkthrough of `/`, `/tutorial`, `/tutorial/complete`, and chart live announcements (`chart-live-readout`, `ReconnectBanner` assertive live region, `aria-expanded` panel toggles).
- [ ] **UNVERIFIED:** TalkBack (Android) walkthrough of `/`, `/tutorial`, `/tutorial/complete`, and chart zone slider (`role="slider"`, `aria-valuetext`).

## Visual Contrast on Device
- [ ] **UNVERIFIED:** Physical device check of canvas candlestick colors, grid lines, and zone overlay translucency under bright ambient light and True Tone / Night Shift modes.

## Keyboard-Only Walkthrough
- [ ] **UNVERIFIED:** End-to-end human keyboard-only walkthrough across all routes verifying logical tab order, focus visibility against every background, and zero focus traps.

## Unbuilt Screens (Deferred / Not Audited in Step 6)
- [ ] **UNVERIFIED (not yet built):** Assessment entry, Assessment case, Assessment result, Profile, Codex, and Stage 5 risk-planning form.
