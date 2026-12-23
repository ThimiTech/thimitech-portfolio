# Design System: Thimi Tech

<!-- impeccable:design-map -->
Full text: .impeccable/design-full.md. Tokens: frontend/src/assets/Tailwind.css (app), site.css (public).

## Colors
Use tokens, never hex: ink #0e1a33, paper #f4f7fc, sheet #ffffff, panel #e7edf7, flag #1d4fd7 (action, selection),
river #36508a, moss good, contour waiting, rust bad, sky info. Public space #0a1440; crimson there means Nepal only.

## Typography
Anek Latin: public headlines. Hanken Grotesk: everything else. IBM Plex Mono: code and logs. Labels in sentence case.

## Components
.panel, .btn-primary (one per view), .btn-ghost, .btn-danger, .stat-strip (figures), .segmented; PageHeader, TabBar,
StatusPill, EmptyState, Modal, DataTable in components/app/ui/.

## Do's and Don'ts
- Do write plain labels and honour reduced motion. Do give responsive grids a base grid-cols-1.
- Don't add labels above headings, 01/02 numbering, uppercase mono text, side stripes or arrows after links.
