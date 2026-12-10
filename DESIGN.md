---
name: "MerchFlow · 品效工坊"
description: "AI-native warm-paper copywriting and Advertising Law compliance Artifacts studio."
colors:
  warm-paper: "#faf9f6"
  warm-paper-glass: "rgba(250, 249, 246, 0.86)"
  pure-sheet: "#ffffff"
  warm-stone: "#f3f1ec"
  warm-stone-hover: "#ece9e2"
  hairline-border: "rgba(26, 25, 23, 0.09)"
  hairline-border-strong: "rgba(26, 25, 23, 0.16)"
  charcoal-ink: "#1a1917"
  charcoal-ink-hover: "#302e2a"
  charcoal-ink-active: "#0f0e0d"
  ink-secondary: "#4e4b45"
  ink-muted: "#69655d"
  ink-placeholder: "#736e66"
  on-ink: "#faf9f6"
  terracotta-accent: "#b04929"
  terracotta-hover: "#963c20"
  terracotta-soft: "#fdf2ee"
  terracotta-border: "rgba(176, 73, 41, 0.28)"
  emerald-ok: "#16794f"
  emerald-ok-bg: "#eef9f3"
  emerald-ok-border: "rgba(22, 121, 79, 0.22)"
  crimson-danger: "#c0362c"
  crimson-danger-hover: "#9f2920"
  crimson-danger-bg: "#fef2f1"
  crimson-danger-border: "rgba(192, 54, 44, 0.22)"
  amber-warn: "#9f5408"
  amber-warn-bg: "#fef8ec"
  amber-warn-border: "rgba(159, 84, 8, 0.24)"
  slate-info: "#225582"
  slate-info-bg: "#f1f6fb"
  slate-info-border: "rgba(34, 85, 130, 0.22)"
  xhs-tint: "#fff5f6"
  xhs-border: "rgba(181, 40, 61, 0.18)"
  xhs-ink: "#b5283d"
  tb-tint: "#fff7f0"
  tb-border: "rgba(171, 68, 13, 0.18)"
  tb-ink: "#ab440d"
  wx-tint: "#f1f9f4"
  wx-border: "rgba(22, 121, 79, 0.18)"
typography:
  display:
    fontFamily: "'Inter', 'PingFang SC', 'Hiragino Sans GB', 'Noto Sans SC', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"
    fontSize: "1.75rem"
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: "-0.025em"
  display-editorial:
    fontFamily: "'Songti SC', 'Noto Serif SC', 'STSong', Georgia, serif"
    fontSize: "1.75rem"
    fontWeight: 700
    lineHeight: 1.3
    letterSpacing: "-0.015em"
  headline:
    fontFamily: "'Inter', 'PingFang SC', 'Hiragino Sans GB', 'Noto Sans SC', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"
    fontSize: "1.375rem"
    fontWeight: 700
    lineHeight: 1.35
    letterSpacing: "-0.02em"
  title:
    fontFamily: "'Inter', 'PingFang SC', 'Hiragino Sans GB', 'Noto Sans SC', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"
    fontSize: "1.0625rem"
    fontWeight: 650
    lineHeight: 1.35
    letterSpacing: "-0.015em"
  subtitle:
    fontFamily: "'Inter', 'PingFang SC', 'Hiragino Sans GB', 'Noto Sans SC', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 650
    lineHeight: 1.4
  body:
    fontFamily: "'Inter', 'PingFang SC', 'Hiragino Sans GB', 'Noto Sans SC', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.55
  body-compact:
    fontFamily: "'Inter', 'PingFang SC', 'Hiragino Sans GB', 'Noto Sans SC', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 400
    lineHeight: 1.6
  body-editorial:
    fontFamily: "'Songti SC', 'Noto Serif SC', 'STSong', Georgia, serif"
    fontSize: "0.9375rem"
    fontWeight: 400
    lineHeight: 1.85
  label:
    fontFamily: "'Inter', 'PingFang SC', 'Hiragino Sans GB', 'Noto Sans SC', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"
    fontSize: "0.75rem"
    fontWeight: 600
    lineHeight: 1.25
  mono:
    fontFamily: "'JetBrains Mono', 'SF Mono', Menlo, Consolas, ui-monospace, monospace"
    fontSize: "0.75rem"
    fontWeight: 400
    lineHeight: 1.4
rounded:
  sm: "6px"
  md: "10px"
  lg: "16px"
  xl: "20px"
  pill: "999px"
spacing:
  xs: "6px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "20px"
  2xl: "24px"
components:
  button-primary:
    backgroundColor: "{colors.charcoal-ink}"
    textColor: "{colors.on-ink}"
    typography: "{typography.body-compact}"
    rounded: "{rounded.pill}"
    padding: "0 14px"
    height: "34px"
  button-primary-hover:
    backgroundColor: "{colors.charcoal-ink-hover}"
  button-primary-active:
    backgroundColor: "{colors.charcoal-ink-active}"
  button-secondary:
    backgroundColor: "{colors.pure-sheet}"
    textColor: "{colors.charcoal-ink}"
    typography: "{typography.body-compact}"
    rounded: "{rounded.pill}"
    padding: "0 14px"
    height: "34px"
  button-secondary-hover:
    backgroundColor: "{colors.warm-stone-hover}"
  button-accent:
    backgroundColor: "{colors.terracotta-accent}"
    textColor: "{colors.on-ink}"
    typography: "{typography.body-compact}"
    rounded: "{rounded.pill}"
    padding: "0 14px"
    height: "34px"
  button-accent-hover:
    backgroundColor: "{colors.terracotta-hover}"
  button-ghost:
    backgroundColor: "transparent"
    textColor: "{colors.ink-secondary}"
    typography: "{typography.body-compact}"
    rounded: "{rounded.pill}"
    padding: "0 14px"
    height: "34px"
  button-ghost-hover:
    backgroundColor: "{colors.warm-stone}"
    textColor: "{colors.charcoal-ink}"
  input-field:
    backgroundColor: "{colors.pure-sheet}"
    textColor: "{colors.charcoal-ink}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "0 12px"
    height: "36px"
  status-pill-waiting:
    backgroundColor: "{colors.amber-warn-bg}"
    textColor: "{colors.amber-warn}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "3px 9px"
  status-pill-completed:
    backgroundColor: "{colors.emerald-ok-bg}"
    textColor: "{colors.emerald-ok}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "3px 9px"
  status-pill-failed:
    backgroundColor: "{colors.crimson-danger-bg}"
    textColor: "{colors.crimson-danger}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "3px 9px"
  artifact-sheet:
    backgroundColor: "{colors.pure-sheet}"
    rounded: "{rounded.xl}"
    padding: "24px 28px 32px"
---

# Design System: MerchFlow · 品效工坊

## Overview

**Creative North Star: "The Editorial Proofing Desk"**

MerchFlow（品效工坊）is a warm mineral-paper AI Artifacts studio built for e-commerce copywriting and Chinese Advertising Law self-correction. Instead of multi-column B2B admin chrome or heavy navigation rails, the interface behaves like a sunlit proofing desk: a single translucent top strip floats above either a centered, distraction-free Hero Composer or a 43%/57% split workspace that pairs the agent's live reasoning and violation-rewrite loop on the left with an authentic, editable publishing sheet on the right.

Depth is kept calm and tactile. Surfaces are defined by warm tonal shifts—mineral paper (`#faf9f6`), stone inset wells (`#f3f1ec`), and crisp white Artifact sheets (`#ffffff`)—edged with `1px` warm-charcoal hairlines and reserved soft shadows for floating composers, drawers, and active sheets. Interactive authority sits in deep charcoal (`#1a1917`), while a tuned terracotta accent (`#b04929`) highlights focus rings, selected modes, and active platform tabs without competing with proofread badges.

**Key Characteristics:**
- Zero-sidebar single-header studio shell with a centered Hero Composer entry and a 43%/57% Artifacts split workspace.
- Warm mineral-paper ground (`#faf9f6`) paired with crisp white floating sheets (`#ffffff`) and stone inset wells (`#f3f1ec`).
- Dual-action ink hierarchy: deep charcoal (`#1a1917`) owns primary commits while WCAG-AA terracotta (`#b04929`) marks focus, selection, and active tabs.
- Distinct typography triad: clean CJK/Latin sans for workspace chrome, editorial serif inside WeChat previews, and tabular monospace for tokens, latency, and CNY cost receipts.
- High-legibility semantic proofing states (`#16794f` pass, `#c0362c` violation, `#9f5408` waiting review, `#225582` running) plus subtle platform-tinted preview canvases.

## Colors

A sunlit mineral-paper neutral foundation anchored by charcoal ink, accented sparingly with terracotta and strictly functional compliance and platform tints.

### Primary
- **Charcoal Ink** (`#1a1917`): Primary body copy, display headlines, primary action buttons (`.btn-primary`), active filter pills, and active switch toggles. Chosen so primary workspace commits feel editorial and authoritative rather than promotional.
- **Terracotta Accent** (`#b04929`): Focus rings (`--focus-ring`), active platform tab underline, selected mode/platform chips (`.plat-chip.is-selected` with `#fdf2ee` soft wash and `#963c20` hover ink), text links, caret color, and text selection wash. Tuned darker than `#c45735` to maintain `>= 4.5:1` WCAG AA contrast on `#faf9f6` and `#ffffff`.

### Secondary
- **Proof Emerald** (`#16794f` on `#eef9f3`, border `rgba(22, 121, 79, 0.22)`): Compliance pass pills, audit-pass banners, cache-hit tags, saved-token highlights, and completed export footers.
- **Proofreader Crimson** (`#c0362c` on `#fef2f1`, border `rgba(192, 54, 44, 0.22)`): Advertising Law round-0 rejection alerts, violation lists, destructive confirmation actions, and failure toasts.
- **Review Amber** (`#9f5408` on `#fef8ec`, border `rgba(159, 84, 8, 0.24)`): `WAITING_REVIEW` status pills, audit-demo hints, and fallback tags.
- **Pipeline Slate** (`#225582` on `#f1f6fb`, border `rgba(34, 85, 130, 0.22)`): `RUNNING` / `PENDING` timeline markers, status pills, and SSRF security notices.

### Tertiary
- **Xiaohongshu Rose** (`#b5283d` on `#fff5f6`, border `rgba(181, 40, 61, 0.18)`): Authentic cover header wash and hashtag chips inside Xiaohongshu note previews.
- **Taobao Persimmon** (`#ab440d` on `#fff7f0`, border `rgba(171, 68, 13, 0.18)`): Hero price strip, official copy badge, and bullet checkmarks inside Taobao PDP previews.
- **WeChat Forest** (`#16794f` on `#f1f9f4`, border `rgba(22, 121, 79, 0.18)`): Author byline and topic tag pills inside WeChat Official Account article previews.

### Neutral
- **Warm Mineral Paper** (`#faf9f6`): Global canvas ground (`--bg`), narrative pane background, and text on dark charcoal buttons (`--on-ink`).
- **Translucent Header Glass** (`rgba(250, 249, 246, 0.86)`): Sticky `56px` topbar backdrop paired with `backdrop-filter: blur(12px)`.
- **Pure Sheet** (`#ffffff`): Elevated Artifact sheet, Hero Composer box, Knowledge Base ledger, Metrics ledger, Slide Drawer, and secondary pill buttons.
- **Warm Stone Well** (`#f3f1ec`) / **Warm Stone Hover** (`#ece9e2`): Inset brief cards, pill track wells, selling-point boxes, and hover fills.
- **Hairline Border** (`rgba(26, 25, 23, 0.09)`) / **Strong Border** (`rgba(26, 25, 23, 0.16)`): Subtle 1px structural boundaries on flat surfaces and elevated cards/inputs.
- **Secondary / Muted / Placeholder Ink** (`#4e4b45` / `#69655d` / `#736e66`): Prose copy, metadata captions, and input placeholders maintaining `>= 4.5:1` contrast on paper grounds.

### Named Rules
**The Rare Terracotta Rule.** Reserve `#b04929` and `#fdf2ee` for active focus states, selected chips, active tab underlines, and text links; never use terracotta for bulk fills or static cards so compliance greens, ambers, and crimsons remain immediately readable.

## Typography

**Display & Body Font:** `Inter`, `PingFang SC`, `Hiragino Sans GB`, `Noto Sans SC`, system sans-serif fallback.
**Editorial Preview Font:** `Songti SC`, `Noto Serif SC`, `STSong`, `Georgia`, serif.
**Telemetry & Cost Font:** `JetBrains Mono`, `SF Mono`, `Menlo`, `Consolas`, `ui-monospace`, monospace.

**Character:** A crisp bilingual UI sans carries dense Chinese/English workflow chrome, while Songti serif gives WeChat long-form previews an authentic magazine cadence and JetBrains Mono locks tokens, scores, latency, and CNY figures into `tabular-nums` alignment.

### Hierarchy
- **Display** (`700`, `1.75rem` / `28px`, line-height `1.25`, tracking `-0.025em`): Hero Composer headline and Metrics ledger numeric figures (`.stat-val` with monospace `tabular-nums`).
- **Editorial Display** (`700`, `1.75rem` / `28px`, line-height `1.3`, tracking `-0.015em`, serif): WeChat article headline inside the Artifact preview sheet.
- **Headline** (`700`, `1.375rem` / `22px`, line-height `1.35`, tracking `-0.02em`): Knowledge Base and Metrics page titles, plus Xiaohongshu cover titles.
- **Title** (`650`–`700`, `1.0625rem` / `17px`, line-height `1.35`–`1.4`): Drawer headers, Xiaohongshu note titles, and Taobao PDP titles.
- **Subtitle** (`650`, `0.9375rem` / `15px`, line-height `1.4`): Task brief title, Token sheet header, and seamless Hero Composer input.
- **Body** (`400`, `0.875rem` / `14px`, line-height `1.55`–`1.75`): Standard inputs, document ledger copy, and Xiaohongshu/Taobao preview paragraphs (max `66ch` measure on preview canvas).
- **Editorial Body** (`400`, `0.9375rem` / `15px`, line-height `1.85`, serif): WeChat preview article paragraphs.
- **Compact Body** (`400`–`600`, `0.8125rem` / `13px`, line-height `1.6`): Standard buttons, timeline step headings, ordered selling points, and HITL input bar.
- **Label & Mono** (`550`–`650`, `0.75rem` / `12px`, line-height `1.25`): Navigation pills, status pills, filter chips, form labels, and tabular-nums token/cost telemetry.

### Named Rules
**The Triple-Voice Typography Rule.** Workspace controls stay in sans, numerical telemetry (`tok`, `ms`, `¥`, scores) always carries `.mono` + `.tabular-nums`, and serif appears strictly inside WeChat editorial article previews—never in buttons, headers, or metrics tables.

## Layout

The application runs as a full-height flex column (`min-height: 100vh`) under a sticky `56px` floating header (`padding: 0 24px`) arranged in a `1fr auto 1fr` grid (brand + history popover left, 3-pill view switcher centered, LLM status + `+ 新创作` CTA right).

- **Hero Composer (`HeroComposer`):** Vertically and horizontally centered stage (`padding: 40px 20px 64px`) constrained to `max-width: 740px`, keeping prompt entry, quick presets, and up to 3 recent chips focused in a single column.
- **Artifacts Split Studio (`WorkbenchView`):** Occupies `calc(100vh - 56px)` as a two-column grid (`minmax(380px, 43%) minmax(0, 57%)`). The left `AgentNarrativePane` scrolls independently (`padding: 20px 24px 28px`, `18px` vertical stack gap) with a pinned bottom HITL command bar (`padding: 12px 24px 16px`); the right `ArtifactPreviewPane` sits inside a `16px 20px 20px 8px` outer well framing the floating `.artifact-sheet` (`max-width: 66ch` reading column).
- **Knowledge Base & Metrics Canvases:** Centered single-column reading layouts (`max-width: 980px` and `max-width: 960px`, `padding: 28px 24px 56px`, `22px`–`24px` vertical gap) with hairline-divided 4-column stat ledgers (`grid-template-columns: repeat(4, 1fr)`).
- **Responsive Breakpoints:** At `<= 980px`, the split studio becomes a single pane controlled by a 2-tab mobile switcher (`推理与质检过程` / `成品画布预览`); at `<= 820px`, the 4-column stat ledger becomes 2x2 (`1` column at `<= 500px`); at `<= 720px`, the header unsticks, hides `.brand-cn` and `.api-label`, and wraps the 3-pill nav onto row 2; at `<= 640px`, narrative padding tightens to `14px 12px 20px`.

### Named Rules
**The Single-Canvas Artifacts Rule.** Keep global navigation in the single `56px` translucent header and dedicate the full viewport below it to either the centered Composer or the 43%/57% Narrative-and-Artifact split—never introduce persistent sidebars or multi-panel admin dashboards.

## Elevation & Depth

MerchFlow relies on **tonal layering plus hairline borders** (`1px solid rgba(26, 25, 23, 0.09)`) for resting structure, reserving four warm charcoal-tinted shadows strictly for floating sheets, popovers, drawers, and active switch thumbs.

### Shadow Vocabulary
- **Subtle Rest / Thumb Lift (`--shadow-sm`):** `box-shadow: 0 1px 2px rgba(26, 25, 23, 0.04)` — active segmented-pill thumbs (`.nav-pill.is-active`, `.mode-pill.is-active`, `.ms-btn.is-active`) and switch knob.
- **Floating Sheet (`--shadow-card`):** `box-shadow: 0 2px 14px rgba(26, 25, 23, 0.05), 0 1px 2px rgba(26, 25, 23, 0.03)` — the right-hand `.artifact-sheet`, pinned HITL input wrap, Knowledge Base search box, and floating toast cards.
- **Hero & Popover Float (`--shadow-float`):** `box-shadow: 0 14px 40px -10px rgba(26, 25, 23, 0.11), 0 2px 8px rgba(26, 25, 23, 0.04)` — the centered `.composer-box` and `.history-popover` menu.
- **Slide Drawer (`--shadow-drawer`):** `box-shadow: -12px 0 36px -8px rgba(26, 25, 23, 0.14)` over `--backdrop` (`rgba(26, 25, 23, 0.32)`) — the right-anchored `SlideDrawer`.

### Named Rules
**The Warm Paper & Hairline Rule.** Resting cards, timeline steps, and ledger rows stay flat on `#ffffff` or `#f3f1ec` bounded by `1px` warm-ink hairlines; apply elevation shadows only to floating composers, primary artifact sheets, popovers, toasts, and drawers.

## Shapes

The system pairs **full-pill interactive controls** (`999px`) with **softly rounded architectural sheets** (`6px` to `20px`) so clickable actions immediately read differently from content containers.

- **Pill (`999px`):** Every `.btn`, `.nav-pill`, `.mode-pill`, `.plat-chip`, `.quick-chip`, `.recent-chip`, `.status-pill`, `.cat-badge`, `.switch-btn`, and token split progress bar.
- **Sheet XL (`20px`):** Primary floating workspaces—`.composer-box`, `.artifact-sheet`, and Knowledge Base `.search-box`.
- **Card LG (`16px`):** Secondary containers—`.brief-card`, `.history-popover`, `.xhs-note`, `.tb-hero`, `.ledger-wrap`, `.stat-ledger`, `.token-sheet`, and `.hitl-input-wrap`.
- **Field MD (`10px`):** Inputs (`.field-input`, `.field-select`, `.field-textarea`), alert/notice boxes, trace boxes, toast items, and popover items.
- **Micro SM (`6px`):** Compact numeric inputs (`.topk-num`), citation footnote chips, Taobao attribute tags, and skeleton bars.

### Named Rules
**The Pill-Control / Rounded-Sheet Contrast Rule.** Action controls and status chips use `999px` full-pill geometry while content frames and text fields step cleanly across `6px`, `10px`, `16px`, and `20px`—avoid sharp `0px` corners or mixing square buttons with pill chips.

## Components

Controls are lightweight, border-crisp custom Vue 3 primitives with `150ms` `cubic-bezier(0.16, 1, 0.3, 1)` state transitions and a crisp double-ring focus indicator (`0 0 0 2px #ffffff, 0 0 0 4px #b04929`).

### Buttons
- **Shape:** Full pill (`999px` radius), `34px` default height (`30px` `.btn-sm`, `40px` `.btn-lg`), `0 14px` horizontal padding (`0 11px` small, `0 18px` large), `6px` icon gap.
- **Primary (`.btn-primary`):** Solid Charcoal Ink (`#1a1917`) with `#faf9f6` text; darkens to `#302e2a` on hover and `#0f0e0d` on active with `translateY(1px)` press feedback.
- **Secondary (`.btn`):** Pure White (`#ffffff`) with `1px solid rgba(26, 25, 23, 0.16)` border and `#1a1917` ink; shifts to `#ece9e2` fill and `#69655d` border on hover.
- **Accent / Ghost / Danger:** `.btn-accent` (`#b04929` fill, `#963c20` hover), `.btn-ghost` (transparent → `#f3f1ec` hover), `.btn-danger` (`#c0362c` fill, `#9f2920` hover), and `.btn-danger-ghost` (`#c0362c` text → `#fef2f1` hover).

### Chips & Status Pills
- **Style:** `999px` pill, `12px` (`0.75rem`) semibold label (`padding: 3px 9px` for `.status-pill`, `28px` height `0 11px` for `.plat-chip`).
- **State:** `.plat-chip.is-selected` switches from stone `#f3f1ec` to `#fdf2ee` soft terracotta with `rgba(176, 73, 41, 0.28)` border and `#963c20` text; `.status-pill` maps directly to pipeline states (`is-running`/`is-pending` slate, `is-waiting_review` amber, `is-completed`/`is-ok` emerald, `is-failed`/`is-danger` crimson, `is-stale` muted with `line-through`).

### Cards / Containers
- **Corner Style:** `20px` (`--radius-xl`) for primary `.artifact-sheet` and `.composer-box`; `16px` (`--radius-lg`) for `.brief-card`, `.stat-ledger`, `.ledger-wrap`, and `.hitl-input-wrap`.
- **Background & Border:** `#ffffff` sheets or `#f3f1ec` inset wells edged by `1px solid rgba(26, 25, 23, 0.09)` (or `0.16` on active floating composers).
- **Internal Padding:** `14px 16px` for compact brief/composer boxes; `20px 22px` for Metrics sheets; `24px 28px 32px` for the scrolling Artifact sheet.

### Inputs / Fields
- **Style:** `36px` height (`0 12px` padding) for `.field-input` and `.field-select`; `10px 12px` padding for `.field-textarea`; `10px` radius (`--radius-md`), `#ffffff` fill, `1px solid rgba(26, 25, 23, 0.16)` border.
- **Focus:** Border shifts to `#b04929` (`--accent`) with a `0 0 0 3px #fdf2ee` (`--accent-soft`) halo; seamless inputs inside `.composer-box` and `.hitl-input-wrap` delegate the focus halo to their outer container via `:focus-within`.
- **Disabled:** `#f3f1ec` fill, `#69655d` text, `not-allowed` cursor.

### Navigation
- **Topbar:** Sticky `56px` translucent glass strip (`rgba(250, 249, 246, 0.86)`, `backdrop-filter: blur(12px)`, `1px` bottom hairline) containing the Brand button (`26px` charcoal monogram badge), compact `历史 N` popover trigger, centered segmented `.topbar-nav` pill track (`#f3f1ec` track, `#ffffff` active pill with `--shadow-sm`), live LLM status indicator dot, and `+ 新创作` button.
- **Artifact Platform Tabs:** Underline tabs (`15px 2px` padding, `18px` gap) inside `.artifact-bar` with a `2px` `#b04929` bottom indicator bar on `.is-active`.

### Signature Components
- **Agent Compliance Story Stream (`AgentNarrativePane`):** Vertical timeline (`16px` gap) with `22px` circular step markers (`is-done`, `is-running`, `is-ok`, `is-danger`), collapsible RAG citation drawer, inline selling-point editor (`重跑下游（标 STALE）`), round-0 violation alert box vs. round-1 pass box, and pinned bottom HITL command bar.
- **Authentic Platform Preview Canvas (`ArtifactPreviewPane`):** Toggleable Preview/Edit sheet (`max-width: 66ch`) rendering Xiaohongshu rose-tinted note cards with engagement footer—displaying a real uploaded photo cover carousel (`.xhs-photo-cover` with category/price glass badges and `.xhs-photo-dots` switcher when `productImages.length > 0`, falling back to `.xhs-cover` typographic cover when absent)—Taobao persimmon-tinted PDP hero + bullet box, or WeChat serif editorial long-form articles with a `COMPLETED` emerald export footer (`.xlsx` / `.md`).
- **Hero Composer Multimodal Dropzone & Style Selector (`HeroComposer`):** Centered `.composer-box` (`max-width: 740px`) hosting 4 source mode pills (`商品识图` / `内置样本` / `商品文本` / `网页链接`), an inset `.image-dropzone` (`--surface-subtle` fill, `1px dashed --border-strong`, shifting to `--accent` / `--accent-soft` on `.is-dragging`) with `84x84px` `.thumb-card` previews (up to 3 images, supporting click, drag-and-drop, and `Ctrl+V` paste) plus `.seamless-note` input, and a bottom `.composer-bar` housing platform chips, the `.style-select` pill (`5` viral styles), cache switch, and primary charcoal submit CTA.
- **Universal Model Configurator (`ModelSettingsDrawer` & `ModelCombobox`):** `540px` right-anchored `SlideDrawer` featuring a live/mock `.runtime-banner`, OpenAI-compatible Base URL & masked API Key fields (`xxxx••••xxxx` with show/hide and clear controls), `/models` auto-discovery status readout, role cards (`文字创作模型`, optional `轻量分析 / 质检模型`, `图文视觉模型` with collapsible independent Vision URL/Key), runtime timeout/audit-round controls, and collapsible fallback settings. `ModelCombobox` pairs a `field-input mono` free-text input with a floating `.combobox-menu` (`--shadow-float`, `role="listbox"`) containing `全部 / 图文 / 文字` `.filter-pill` tabs and `.option-tag` (`is-vision` terracotta vs. `is-text` stone) badges.

## Do's and Don'ts

### Do:
- **Do** keep the viewport free of persistent left/right sidebars; place task history in the header popover and secondary tools in the top segmented pill switcher.
- **Do** pair `font-family: var(--font-mono)` with `font-variant-numeric: tabular-nums` on every token count, latency, audit score, and CNY cost readout.
- **Do** keep `#b04929` terracotta rare—use it for focus halos, active underlines, selected chips, and links while leaving primary commits in `#1a1917` charcoal.
- **Do** maintain the 150ms `cubic-bezier(0.16, 1, 0.3, 1)` ease-out curve and honor `prefers-reduced-motion: reduce`.
- **Do** use inline 24x24 stroke SVGs (`AppIcon`, `1.75` stroke width) rather than icon fonts or third-party UI component packs.

### Don't:
- **Don't** introduce Element Plus, multi-level sidebar drawers, or decorative KPI card walls above the fold.
- **Don't** apply heavy drop shadows to resting list items, timeline steps, or table rows; use `1px` warm-ink hairlines (`rgba(26, 25, 23, 0.09)`) instead.
- **Don't** use `#c45735` or low-contrast warm oranges for body-sized text or buttons on `#faf9f6`/`#ffffff`; keep interactive terracotta at `#b04929` or `#963c20` for AA legibility.
- **Don't** place kickers or eyebrows above `.brief-title`, `.hero-title`, or page headings.
- **Don't** mix sharp square (`0px`) buttons with the pill-button / rounded-sheet vocabulary.
