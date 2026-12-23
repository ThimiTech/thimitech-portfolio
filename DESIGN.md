# Design System: Thimi Tech

Written from the code after the December 2026 redesign. The visual direction was chosen during that redesign, not taken
from a brand guide, so treat the mood as adjustable and the token names and rules as the working contract.

## Overview

**Orbit to daylight.** The public site starts in space above a turning globe and lands in Thimi in daylight. The workspace
is the daylight end of that trip: snow-white pages, ink text, one clear blue. The globe is the only showpiece; everything
else stays quiet.

## Colors

Tokens live in `frontend/src/assets/Tailwind.css` (`@theme`, with a dark palette and theme templates that override the same
names) and `frontend/src/assets/site.css` (public pages).

- `ink` #0e1a33 text, `paper` #f4f7fc page, `sheet` #ffffff panels, `panel` #e7edf7 tracks and quiet fills
- `flag` #1d4fd7 main action and current selection; `river` #36508a secondary bars and links
- `moss` good, `contour` waiting, `rust` bad, `sky` information
- Space #0a1440 on the public site. Crimson there marks Nepal and the pin only.

Colour never carries meaning alone: pair it with a word or letter. Never hard-code a hex in a component; themes and dark mode
would miss it.

## Typography

Anek Latin (`font-headline`) for public headlines only. Hanken Grotesk everywhere else. IBM Plex Mono only for code, logs and
terminal output. Labels are sentence case, 13px (`ledger-label`); nothing readable goes below 11px.

## Components

- `.panel` with `.panel-head`, `.panel-title`, `.panel-body`, `.panel-link`
- `.btn-primary` (one per view), `.btn-ghost`, `.btn-danger`, with `.btn-sm`
- `.stat-strip`: a `<dl>` of figures in one panel. Use it instead of a row of number cards.
- `.segmented` with `.is-on`, or `bg-flag/12 text-flag`, for a selected option
- `PageHeader`, `TabBar`, `StatusPill`, `EmptyState`, `Modal`, `DataTable` in `components/app/ui/`

## Layout

A responsive grid needs a base `grid-cols-1`, or a wide table stretches the page on phones. Wide tables scroll inside
`relative overflow-x-auto`.

## Do's and Don'ts

- Do write plain labels: "Check in", "Nothing on this day".
- Do keep motion for the globe, the descent and direct responses to a click; honour reduced motion.
- Don't add small labels above headings, 01/02 numbering, uppercase mono text, side stripes or arrows after link text.
