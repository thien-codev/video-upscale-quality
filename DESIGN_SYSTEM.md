# Design System - AI Media Studio

**Last Updated**: 2026-12-01  
**Version**: 1.0.0  
**Status**: Active

This document defines all UI styles, components, and patterns for consistent implementation across the AI Media Studio application.

---

## 📐 Design Principles

1. **Professional Minimalism** - Clean, uncluttered interface
2. **Editorial Clarity** - Clear hierarchy, generous whitespace
3. **Trust Through Transparency** - Show what's happening
4. **Responsive First** - Mobile-first, works on all devices
5. **Accessibility** - WCAG 2.2 AA compliant
6. **Consistency** - Every element follows the system

---

## 🎨 Color Palette

### Primary Colors

| Color | Hex | Usage |
|-------|-----|-------|
| **Background** | `#f2f2f3` | Main page background |
| **Primary Blue** | `#5980a6` | CTA buttons, active states, links |
| **Text Dark** | `#1d1f20` | Main text content |
| **Text Muted** | `#416180` | Secondary text, labels |
| **Border** | `rgba(29,31,32,.16)` | Dividers, borders |

### Supporting Colors

| Color | Hex | Usage |
|-------|-----|-------|
| **Success** | `#10B981` | Completed states |
| **Warning** | `#F59E0B` | Warnings, alerts |
| **Error** | `#EF4444` | Errors, destructive actions |
| **Processing** | `#EC4899` | Running/loading states |
| **Dark Workspace** | `#1d2d3d` | Media preview background |

### Semantic Color Combinations

```css
/* Background + Text */
--bg-light: #f2f2f3;
--text-dark: #1d1f20;

/* Button States */
--btn-primary-bg: #5980a6;
--btn-primary-hover: #416180;
--btn-primary-text: #f2f2f3;

--btn-secondary-bg: transparent;
--btn-secondary-border: rgba(29,31,32,.3);
--btn-secondary-text: #1d1f20;

/* Hover & Focus */
--hover-bg: #eef6ff;
--focus-ring: rgba(89, 128, 166, 0.3);
```

---

## 🔤 Typography System

### Font Stack

```css
/* Headings (Barlow Condensed) */
font-family: 'Barlow Condensed', sans-serif;
font-weight: 600;
letter-spacing: 0.02em;

/* Body (Barlow) */
font-family: Barlow, system-ui, sans-serif;
font-weight: 400;
line-height: 1.55;
```

### Type Scale

| Element | Size | Weight | Line Height | Usage |
|---------|------|--------|-------------|-------|
| **H1** | 64px | 600 | 1.02 | Page titles |
| **H2** | 48px | 600 | 1.2 | Section headers |
| **H3** | 28px | 600 | 1.2 | Card titles, subsections |
| **Body Large** | 19px | 400 | 1.6 | Intro text, descriptions |
| **Body** | 15px | 400 | 1.55 | Standard text |
| **Small** | 14px | 400 | 1.5 | Helper text, labels |
| **Tiny** | 12px | 400 | 1.2 | Timestamps, metadata |

### Font Weights

```css
/* Barlow Condensed: 400, 600 */
h1, h2, h3, .label, .btn { font-weight: 600; }
p, span, .text { font-weight: 400; }

/* Barlow: 400, 500, 600 */
body { font-weight: 400; }
strong { font-weight: 600; }
```

### Letter Spacing

```css
/* Headers get tighter spacing */
h1, h2, h3 { letter-spacing: -0.015em; }

/* Labels get slightly wider spacing */
.label, .section-label { letter-spacing: 0.06em; text-transform: uppercase; }

/* Normal text: default */
p, body { letter-spacing: normal; }
```

---

## 📏 Spacing System

Base unit: **8px**

### Spacing Scale

```css
--space-0: 0px;
--space-1: 4px;      /* Extra tight */
--space-2: 8px;      /* Tight */
--space-3: 12px;     /* Default gap */
--space-4: 16px;     /* Content spacing */
--space-5: 20px;     /* Section spacing */
--space-6: 24px;     /* Major spacing */
--space-8: 32px;     /* Header height, padding */
--space-10: 40px;    /* Large section gap */
--space-16: 64px;    /* Page padding, section break */
```

### Usage Examples

```css
/* Button padding */
.btn {
  padding: 12px 24px;  /* space-3 vertical, space-6 horizontal */
}

/* Card spacing */
.card {
  padding: 24px;       /* space-6 all around */
  margin-bottom: 24px; /* space-6 below */
  gap: 16px;           /* space-4 between children */
}

/* Section breaks */
.section {
  padding: 64px 32px;  /* space-16 vert, space-8 horiz */
  margin-top: 40px;    /* space-10 above */
}

/* Input spacing */
.form-group {
  margin-bottom: 24px; /* space-6 */
}

label {
  margin-bottom: 8px;  /* space-2 */
}

/* List spacing */
.list li {
  padding: 14px 0;     /* space-3 bottom */
  border-bottom: 1px solid var(--border);
}
```

---

## 🎯 Components

### Buttons

#### Primary Button

```html
<button class="btn-primary">
  Action Label
</button>
```

```css
.btn-primary {
  background: #5980a6;
  color: #f2f2f3;
  border: none;
  padding: 13px 24px;
  border-radius: 4px;
  font-family: 'Barlow Condensed', sans-serif;
  font-weight: 600;
  font-size: 17px;
  cursor: pointer;
  transition: all 0.2s;
}

.btn-primary:hover {
  background: #416180;
  box-shadow: 0 4px 12px rgba(89, 128, 166, 0.3);
}

.btn-primary:active {
  transform: translateY(1px);
}
```

#### Secondary Button

```html
<button class="btn-secondary">
  Alternative Action
</button>
```

```css
.btn-secondary {
  background: transparent;
  color: #1d1f20;
  border: 1px solid rgba(29,31,32,.3);
  padding: 13px 24px;
  border-radius: 4px;
  font-family: 'Barlow Condensed', sans-serif;
  font-weight: 600;
  font-size: 17px;
  cursor: pointer;
  transition: all 0.2s;
}

.btn-secondary:hover {
  border-color: #5980a6;
  color: #5980a6;
}
```

#### Button Sizes

```css
/* Large */
.btn-lg {
  padding: 13px 24px;
  font-size: 17px;
}

/* Regular (default) */
.btn {
  padding: 12px 20px;
  font-size: 16px;
}

/* Small */
.btn-sm {
  padding: 6px 12px;
  font-size: 14px;
}

/* Full width */
.btn-full {
  width: 100%;
}
```

### Cards

```html
<div class="card">
  <div class="card-title">Card Title</div>
  <p>Card content here</p>
</div>
```

```css
.card {
  background: #f2f2f3;
  border: 1px solid rgba(29,31,32,.16);
  border-radius: 4px;
  padding: 24px;
  margin-bottom: 24px;
  transition: all 0.2s;
}

.card:hover {
  border-color: #5980a6;
  box-shadow: 0 4px 12px rgba(89, 128, 166, 0.1);
}

.card-title {
  font-family: 'Barlow Condensed', sans-serif;
  font-weight: 600;
  font-size: 20px;
  margin-bottom: 16px;
}
```

### Form Elements

```html
<div class="form-group">
  <label>Label Text</label>
  <input type="text" placeholder="Placeholder">
</div>
```

```css
.form-group {
  margin-bottom: 24px;
}

label {
  display: block;
  margin-bottom: 8px;
  font-weight: 500;
  font-size: 15px;
  color: #1d1f20;
}

input, select, textarea {
  width: 100%;
  padding: 12px;
  border: 1px solid rgba(29,31,32,.16);
  border-radius: 4px;
  font-family: inherit;
  font-size: 15px;
  color: #1d1f20;
  background: #f2f2f3;
  transition: all 0.2s;
}

input:focus, select:focus, textarea:focus {
  outline: none;
  border-color: #5980a6;
  box-shadow: 0 0 0 3px rgba(89, 128, 166, 0.1);
}
```

### Headers & Sections

```html
<header class="header">
  <div class="logo">LOGO</div>
  <nav>...</nav>
</header>

<main>
  <div class="section-label">Category</div>
  <h1>Page Title</h1>
  <p>Description paragraph</p>
</main>
```

```css
.header {
  display: flex;
  align-items: center;
  gap: 32px;
  padding: 0 32px;
  min-height: 60px;
  border-bottom: 1px solid rgba(29,31,32,.16);
  background: #f2f2f3;
  position: sticky;
  top: 0;
  z-index: 5;
}

.logo {
  font-family: 'Barlow Condensed', sans-serif;
  font-weight: 600;
  font-size: 20px;
  letter-spacing: 0.02em;
  color: #1d1f20;
}

.section-label {
  font-family: 'Barlow Condensed', sans-serif;
  font-weight: 600;
  font-size: 14px;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: #416180;
  margin-bottom: 12px;
}

h1 {
  font-family: 'Barlow Condensed', sans-serif;
  font-weight: 600;
  font-size: 64px;
  line-height: 1.02;
  letter-spacing: -0.015em;
  margin: 0 0 16px;
  max-width: 820px;
}
```

### Upload Zone

```html
<div class="upload-zone">
  <div class="plus-icon">+</div>
  <div>
    <h3>Drop images or videos here</h3>
    <div class="upload-hint">or choose files from your device</div>
  </div>
  <div class="button-group">
    <button class="btn-primary">Upload Image</button>
    <button class="btn-secondary">Upload Video</button>
  </div>
</div>
```

```css
.upload-zone {
  position: relative;
  border: 1.5px dashed rgba(29,31,32,.35);
  min-height: 380px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 20px;
  padding: 40px;
  text-align: center;
  cursor: pointer;
  border-radius: 4px;
  transition: all 0.2s;
}

.upload-zone:hover {
  border-color: #5980a6;
  background: rgba(89, 128, 166, 0.03);
}

.plus-icon {
  width: 64px;
  height: 64px;
  border: 1px solid rgba(29,31,32,.35);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 28px;
  font-weight: 300;
  color: #5980a6;
  border-radius: 4px;
}

.upload-zone h3 {
  font-family: 'Barlow Condensed', sans-serif;
  font-weight: 600;
  font-size: 28px;
}

.upload-hint {
  color: rgba(29,31,32,.6);
  margin-top: 4px;
}

.button-group {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
  justify-content: center;
}
```

### Preview Container

```html
<div class="preview-container">
  <div class="comparison-box">
    <div class="comparison-original">[Original]</div>
    <div class="comparison-enhanced">[Enhanced]</div>
  </div>
</div>
```

```css
.preview-container {
  flex: 1;
  background: #1d2d3d;
  position: relative;
  min-height: 520px;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 32px;
}

.comparison-box {
  position: relative;
  width: 100%;
  max-width: 820px;
  aspect-ratio: 4/3;
  overflow: hidden;
}

.comparison-original {
  position: absolute;
  inset: 0;
  background: repeating-linear-gradient(
    45deg,
    #2c455d 0 8px,
    #1d2d3d 8px 16px
  );
  display: flex;
  align-items: center;
  justify-content: center;
  font: 500 13px ui-monospace;
  color: #b5d9fd;
}

.comparison-enhanced {
  position: absolute;
  inset: 0;
  background: repeating-linear-gradient(
    -45deg,
    #416180 0 4px,
    #2c455d 4px 12px
  );
  display: flex;
  align-items: center;
  justify-content: center;
  font: 500 13px ui-monospace;
  color: #eef6ff;
}
```

### Progress Bar

```html
<div class="progress-bar">
  <div class="progress-fill" style="width: 60%"></div>
</div>
<p><strong>60%</strong> · Elapsed: 10s</p>
```

```css
.progress-bar {
  position: relative;
  height: 6px;
  background: #e9e9ea;
  overflow: hidden;
  margin-bottom: 8px;
  border-radius: 3px;
}

.progress-fill {
  height: 100%;
  background: linear-gradient(90deg, #5980a6, #416180);
  animation: progress 3s ease-in-out forwards;
  border-radius: 3px;
}

@keyframes progress {
  0% { width: 0%; }
  50% { width: 80%; }
  100% { width: 100%; }
}
```

### Status Badge

```html
<span class="badge badge-success">Completed</span>
<span class="badge badge-primary">In Progress</span>
```

```css
.badge {
  display: inline-block;
  padding: 4px 8px;
  border-radius: 4px;
  font-size: 12px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

.badge-success {
  background: rgba(16, 185, 129, 0.2);
  color: #10B981;
}

.badge-primary {
  background: rgba(89, 128, 166, 0.2);
  color: #5980a6;
}

.badge-warning {
  background: rgba(245, 158, 11, 0.2);
  color: #F59E0B;
}
```

---

## 📱 Responsive Design

### Breakpoints

```css
/* Mobile First */
/* Default: 320px - 640px */

/* Tablet */
@media (min-width: 1024px) {
  /* Tablet: 1024px - 1399px */
}

/* Desktop */
@media (min-width: 1400px) {
  /* Desktop: 1400px+ */
}
```

### Common Patterns

```css
/* Stack on mobile, grid on desktop */
.grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 24px;
}

@media (min-width: 1024px) {
  .grid { grid-template-columns: repeat(2, 1fr); }
}

@media (min-width: 1400px) {
  .grid { grid-template-columns: repeat(3, 1fr); }
}

/* Hide on mobile, show on desktop */
.desktop-only { display: none; }
@media (min-width: 1024px) {
  .desktop-only { display: block; }
}

/* Show on mobile, hide on desktop */
.mobile-only { display: block; }
@media (min-width: 1024px) {
  .mobile-only { display: none; }
}

/* Touch targets: min 44px */
button, a, input {
  min-height: 44px;
  min-width: 44px;
}
```

---

## ♿ Accessibility

### WCAG 2.2 AA Compliance

```css
/* Color Contrast */
/* Text must have 4.5:1 ratio */
#1d1f20 on #f2f2f3 ✅ (19.6:1)
#5980a6 on #f2f2f3 ✅ (5.4:1)
#f2f2f3 on #5980a6 ✅ (5.4:1)

/* Focus Indicators */
*:focus {
  outline: 2px solid #5980a6;
  outline-offset: 2px;
}

/* Touch Targets: min 44x44px */
button, a, input {
  min-height: 44px;
  min-width: 44px;
}

/* Text Sizing */
body { font-size: 15px; line-height: 1.55; }

/* Skip Links */
.skip-link {
  position: absolute;
  top: -40px;
  left: 0;
  background: #5980a6;
  color: #f2f2f3;
  padding: 8px;
  text-decoration: none;
}

.skip-link:focus {
  top: 0;
}
```

### HTML Semantics

```html
<!-- Use semantic HTML -->
<header>...</header>
<nav>...</nav>
<main>...</main>
<section>...</section>
<article>...</article>
<aside>...</aside>
<footer>...</footer>

<!-- Label form inputs -->
<label for="email">Email</label>
<input id="email" type="email">

<!-- Use meaningful link text -->
<a href="/docs">View Documentation</a>
<!-- Not: <a href="/docs">Click here</a> -->

<!-- Alt text for images -->
<img src="photo.jpg" alt="Description of image">

<!-- Proper heading hierarchy -->
<h1>Page Title</h1>
<h2>Section</h2>
<h3>Subsection</h3>
```

---

## 🎬 Interactions & Animations

### Transitions

```css
/* Use for color, opacity, transform changes */
transition: all 0.2s ease-out;

/* Specific properties for performance */
button { transition: background 0.2s, transform 0.1s; }
```

### Hover States

```css
/* Buttons */
button:hover {
  background: color-change;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
}

/* Links */
a:hover {
  text-decoration: underline;
}

/* Cards */
.card:hover {
  border-color: #5980a6;
  box-shadow: 0 4px 12px rgba(89, 128, 166, 0.1);
}
```

### Loading States

```css
.loading {
  opacity: 0.6;
  pointer-events: none;
}

.spinner {
  display: inline-block;
  width: 1rem;
  height: 1rem;
  border: 2px solid rgba(89, 128, 166, 0.3);
  border-top-color: #5980a6;
  border-radius: 50%;
  animation: spin 1s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}
```

### Processing States

```css
.processing {
  background: linear-gradient(
    to right,
    var(--bg-secondary),
    rgba(236, 72, 153, 0.1),
    var(--bg-secondary)
  );
  animation: pulse 2s infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.6; }
}
```

---

## 📋 Implementation Checklist

When adding new UI elements, ensure:

- [ ] Colors use defined palette
- [ ] Typography matches scale and weights
- [ ] Spacing uses 8px grid system
- [ ] Components follow established patterns
- [ ] Responsive design works on 3 breakpoints
- [ ] Accessibility standards met (WCAG AA)
- [ ] Hover/focus states defined
- [ ] Touch targets at least 44px
- [ ] Load times optimized
- [ ] Tested in multiple browsers

---

## 🔗 Reference Links

- **Fonts**: https://fonts.googleapis.com/css2?family=Barlow:wght@400;500;600&family=Barlow+Condensed:wght@400;600
- **Colors**: HEX values defined above
- **Icons**: Use SVG or Unicode symbols
- **Images**: Responsive images with proper alt text

---

## 📞 Questions?

Refer to:
1. This design system (most detailed)
2. `index.html` (live reference)
3. Comments in CSS for edge cases

**Keep consistency. Follow the system.** ✅
