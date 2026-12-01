# Design System - Quick Reference

**Keep this handy while implementing UI!**

---

## 🎨 Colors (Copy-Paste Ready)

```css
/* Main Colors */
#f2f2f3  /* Background */
#5980a6  /* Primary Blue */
#1d1f20  /* Text Dark */
#416180  /* Text Muted */
rgba(29,31,32,.16)  /* Border */

/* States */
#10B981  /* Success */
#F59E0B  /* Warning */
#EF4444  /* Error */
#EC4899  /* Processing */
#1d2d3d  /* Dark Workspace BG */
#eef6ff  /* Hover light */
```

---

## 🔤 Typography

```css
/* Headings */
font-family: 'Barlow Condensed', sans-serif;
font-weight: 600;

/* Body */
font-family: Barlow, system-ui, sans-serif;
font-weight: 400;

/* Sizes */
H1: 64px   | H2: 48px | H3: 28px
Body: 15px | Small: 14px | Tiny: 12px

/* Line Height */
Headings: 1.02-1.2
Body: 1.55
```

---

## 📏 Spacing (8px grid)

```css
--space-2:  8px
--space-3:  12px
--space-4:  16px
--space-5:  20px
--space-6:  24px
--space-8:  32px
--space-10: 40px
--space-16: 64px

/* Common Patterns */
Buttons:     12-13px vert, 20-24px horiz
Cards:       24px padding all
Section:     64px vert, 32px horiz padding
Form gap:    24px between groups
Label gap:   8px above input
```

---

## 🎯 Components - Code Snippets

### Button Primary
```html
<button class="btn-primary">Action</button>
```
```css
.btn-primary {
  background: #5980a6; color: #f2f2f3;
  padding: 13px 24px; border-radius: 4px;
  font-family: 'Barlow Condensed', sans-serif;
  font-weight: 600; border: none; cursor: pointer;
}
.btn-primary:hover { background: #416180; }
```

### Button Secondary
```html
<button class="btn-secondary">Cancel</button>
```
```css
.btn-secondary {
  background: transparent; color: #1d1f20;
  border: 1px solid rgba(29,31,32,.3);
  padding: 13px 24px; border-radius: 4px;
}
.btn-secondary:hover { border-color: #5980a6; color: #5980a6; }
```

### Card
```html
<div class="card">
  <div class="card-title">Title</div>
  <p>Content</p>
</div>
```
```css
.card {
  background: #f2f2f3; border: 1px solid rgba(29,31,32,.16);
  border-radius: 4px; padding: 24px; margin-bottom: 24px;
}
.card:hover { border-color: #5980a6; }
```

### Form Input
```html
<label>Label</label>
<input type="text" placeholder="Text">
```
```css
label { display: block; margin-bottom: 8px; }
input {
  width: 100%; padding: 12px; border: 1px solid rgba(29,31,32,.16);
  background: #f2f2f3; border-radius: 4px; font-size: 15px;
}
input:focus { border-color: #5980a6; outline: none; }
```

### Header
```html
<header class="header">
  <div class="logo">LOGO</div>
  <nav>...</nav>
</header>
```
```css
.header {
  display: flex; align-items: center; gap: 32px;
  padding: 0 32px; min-height: 60px;
  border-bottom: 1px solid rgba(29,31,32,.16);
  position: sticky; top: 0; z-index: 5;
}
```

---

## 📱 Responsive Breakpoints

```css
/* Mobile First */
320px - 1023px   /* Mobile & Tablet */

/* Tablet */
@media (min-width: 1024px) { /* 1024px - 1399px */ }

/* Desktop */
@media (min-width: 1400px) { /* 1400px+ */ }

/* Common Pattern */
.grid { grid-template-columns: 1fr; }
@media (min-width: 1024px) { .grid { grid-template-columns: repeat(2, 1fr); } }
```

---

## ♿ Accessibility Checklist

- [ ] Text color ratio 4.5:1 on background
- [ ] Touch targets min 44x44px
- [ ] Focus indicators visible (outline: 2px)
- [ ] Semantic HTML (`<header>`, `<nav>`, `<main>`)
- [ ] Form labels with `for=""` attribute
- [ ] Alt text on images
- [ ] Proper heading hierarchy (H1 → H2 → H3)

---

## 🎬 Animations

```css
/* Standard transition */
transition: all 0.2s ease-out;

/* Hover effect */
:hover { transform: translateY(-2px); box-shadow: 0 4px 12px rgba(0,0,0,0.1); }

/* Loading spinner */
@keyframes spin { to { transform: rotate(360deg); } }
.spinner { animation: spin 1s linear infinite; }

/* Pulse */
@keyframes pulse { 50% { opacity: 0.6; } }
.pulsing { animation: pulse 2s infinite; }
```

---

## 🔗 Google Fonts Link

```html
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Barlow:wght@400;500;600&family=Barlow+Condensed:wght@400;600&display=swap">
```

---

## ❌ What NOT to Do

| ❌ Don't | ✅ Do Instead |
|----------|--------------|
| Hardcode colors | Use defined hex values |
| Non-standard spacing | Use 8px grid |
| Custom font choices | Use Barlow family |
| Inconsistent hover states | Follow pattern |
| Small touch targets (<44px) | Make 44x44 minimum |
| Gray text <4.5:1 ratio | Use darker colors |
| Broken heading order | Keep H1→H2→H3 |
| Justified text | Use left-aligned |

---

## 📋 Before You Code

1. **Define colors first** - Pick from palette
2. **Set typography** - Font family & size
3. **Plan spacing** - Sketch layout on grid
4. **Check responsive** - Will it work mobile?
5. **Test accessibility** - Run through checklist
6. **Review hover states** - Is feedback clear?
7. **Compare with system** - Looks consistent?

---

## 🚀 Template: New Component

```html
<!-- HTML -->
<div class="my-component">
  <div class="my-component-title">Title</div>
  <p>Content</p>
</div>
```

```css
/* CSS - Follow the system */
.my-component {
  background: #f2f2f3;              /* Use palette color */
  border: 1px solid rgba(29,31,32,.16);  /* Use border color */
  border-radius: 4px;               /* Standard radius */
  padding: 24px;                    /* Use grid spacing */
  margin-bottom: 24px;              /* Use grid spacing */
}

.my-component-title {
  font-family: 'Barlow Condensed', sans-serif;  /* Use font */
  font-weight: 600;                 /* Use weight */
  font-size: 20px;                  /* From type scale */
  margin-bottom: 16px;              /* Use grid */
  color: #1d1f20;                   /* Use palette */
}

/* Hover state */
.my-component:hover {
  border-color: #5980a6;            /* Primary color */
  box-shadow: 0 4px 12px rgba(89, 128, 166, 0.1);
}

/* Focus state */
.my-component:focus {
  outline: 2px solid #5980a6;
  outline-offset: 2px;
}
```

---

## 📚 For More Details

👉 See **DESIGN_SYSTEM.md** for complete documentation

---

**Last Updated**: 2026-12-01  
**Status**: Active Design System v1.0
