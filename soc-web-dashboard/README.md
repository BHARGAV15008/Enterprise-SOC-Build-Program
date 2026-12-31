# HSb SOC Operations Center — Web Dashboard

A production-quality **Next.js 16 (App Router)** dashboard that visualizes an
Enterprise SOC (Security Operations Center) build program with realistic mock
data. Built for large enterprises (5,000–25,000 endpoints) running a Wazuh +
Suricata + Zeek + Sigma stack.

> All data is mock — there is no backend. Charts and tables are driven entirely
> by static TypeScript arrays in `src/lib/mock-data.ts`.

## Tech stack

| Layer       | Choice                                                |
| ----------- | ----------------------------------------------------- |
| Framework   | Next.js 16 (App Router) + TypeScript 5                |
| Styling     | Tailwind CSS 4 + shadcn/ui (New York)                 |
| Charts      | Recharts                                              |
| Icons       | lucide-react                                          |
| Components  | Custom SOC components on top of shadcn/ui primitives  |

## Pages (single-route SPA)

The dashboard is implemented as a single-route SPA (`src/app/page.tsx`) with
client-side state switching between the six sections in the sidebar:

| #  | Section                | Code | Highlights                                                                                       |
| -- | ---------------------- | ---- | ------------------------------------------------------------------------------------------------ |
| 1  | Executive Overview     | D1   | 4 KPI cards (MTTD, MTTR, MITRE coverage, CMM), 7-day MTTD/MTTR trends, alert volume stacked area, top MITRE tactics pie, top incidents table |
| 2  | SOC Operations         | D2   | 24h alert queue depth, analyst utilization per shift (target band 60–75%), escalation rate trend, FP rate per rule family, top rules by volume |
| 3  | Alert Triage           | D3   | 15-row live alert queue (Sigma WZ-S001..WZ-S020), MITRE-tagged; right panel: MITRE pie, top source IPs, intel-enriched count |
| 4  | Threat Hunter          | D4   | MITRE ATT&CK coverage heatmap (14 tactics × techniques), 30-day retro-search bar chart, hunt backlog (10), intel-enriched events |
| 5  | Rule Health            | D5   | Detection-to-incident ratio gauge (target 10–25%, current 18%), alerts per rule (top 20), zero-fire rules, rule-age histogram, Sigma change log |
| 6  | MITRE ATT&CK Coverage  | D6   | All 20 Sigma rule cards organized by MITRE tactic with coverage summary (12/14 tactics = 85%)   |

## Sigma rule catalog

The dashboard ships with the 20 Sigma rules (`WZ-S001` → `WZ-S020`) defined in
`src/lib/mock-data.ts`. Each rule carries its MITRE tactic, technique, severity,
source log, FP rate, last-fired date, 30-day alert volume and age — all matching
the project specification exactly.

## Style guide

Dark-navy, Bloomberg-terminal inspired SOC console aesthetic:

| Token             | Value      |
| ----------------- | ---------- |
| Background        | `#0a0e1a`  |
| Surface           | `#111827`  |
| Border            | `#1f2937`  |
| Text primary      | `#f9fafb`  |
| Text secondary    | `#9ca3af`  |
| Accent (primary)  | `#3b82f6`  |
| Severity Critical | `#dc2626`  |
| Severity High     | `#f97316`  |
| Severity Medium   | `#eab308`  |
| Severity Low      | `#22c55e`  |

## File structure

```
soc-web-dashboard/
├── src/
│   ├── app/
│   │   ├── layout.tsx           # Root layout, metadata, fonts
│   │   ├── page.tsx             # SPA shell — sidebar + active section
│   │   └── globals.css          # SOC dark theme (CSS variables)
│   ├── components/
│   │   ├── soc/
│   │   │   ├── Navbar.tsx       # Top bar + Live (mock) indicator
│   │   │   ├── Sidebar.tsx      # Left nav (6 sections)
│   │   │   ├── KpiCard.tsx      # KPI tile + sparkline
│   │   │   ├── ChartCard.tsx    # Consistent chart panel
│   │   │   ├── StatTile.tsx     # Compact stat tile
│   │   │   ├── SeverityBadge.tsx
│   │   │   ├── SocTooltip.tsx   # Shared recharts tooltip
│   │   │   └── pages/
│   │   │       ├── ExecutiveOverview.tsx   (D1)
│   │   │       ├── SocOperations.tsx       (D2)
│   │   │       ├── AlertTriage.tsx         (D3)
│   │   │       ├── ThreatHunter.tsx        (D4)
│   │   │       ├── RuleHealth.tsx          (D5)
│   │   │       └── MitreCoverage.tsx       (D6)
│   │   └── ui/                 # shadcn/ui primitives
│   ├── hooks/                  # use-toast, use-mobile
│   └── lib/
│       ├── mock-data.ts        # All mock data + types (Sigma rules, KPIs, alerts, MITRE data)
│       └── utils.ts            # cn() helper
├── public/
├── package.json
├── tsconfig.json
├── next.config.ts
├── tailwind.config.ts
├── postcss.config.mjs
├── components.json
├── eslint.config.mjs
└── README.md
```

## Running locally

```bash
# 1. Install dependencies (npm, pnpm, or bun all work)
npm install

# 2. Start the dev server on http://localhost:3000
npm run dev

# 3. Open the preview in your browser
#    Navigate to http://localhost:3000
```

To produce a production build:

```bash
npm run build
npm run start
```

## Notes on the SPA architecture

This dashboard is intentionally implemented as a **single-route SPA**. All six
sections render inside `src/app/page.tsx` and the sidebar switches between them
via React state. This keeps the URL at `/` while still giving the user a
fully-featured multi-section dashboard experience. On mobile (< `lg`), the
sidebar collapses into a slide-out drawer triggered by the menu button in the
navbar.

## Data sources

All data is **mock** and generated programmatically in `src/lib/mock-data.ts`:

- 7-day timestamped series (MTTD, MTTR, alert volume)
- 24h hourly buckets (queue depth, escalation rate)
- 30-day daily retro-search results
- 20 Sigma rules with deterministic last-fired / age / FP-rate values
- 15-row live alert queue
- 10-row hunt backlog
- 8 intel-enriched events with MISP scores & tags

No real backend, database, or network calls are made. The dashboard is fully
self-contained and runs offline once `npm install` has completed.
