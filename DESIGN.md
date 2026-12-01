# Design System & Guidelines

## 🎨 Design Philosophy: Neumorphism

This project follows **Neumorphism** design principles - a modern aesthetic combining skeuomorphism and flat design with soft shadows, subtle gradients, and embossed elements.

## Color Palette

### Light Mode
```
Background:     #F0F4F9  (Soft white/beige)
Surface:        #FFFFFF  (Pure white for cards)
Text Primary:   #2D3748  (Dark gray)
Text Secondary: #718096  (Medium gray)
Accent:         #667EEA  (Purple)
Success:        #48BB78  (Green)
Warning:        #ED8936  (Orange)
Error:          #F56565  (Red)
```

### Dark Mode
```
Background:     #0F172A  (Deep navy)
Surface:        #1E293B  (Slate)
Text Primary:   #F1F5F9  (Light gray)
Text Secondary: #94A3B8  (Medium gray)
Accent:         #818CF8  (Lighter purple)
Success:        #4ADE80  (Green)
Warning:        #FBBF24  (Orange)
Error:          #EF4444  (Red)
```

## Shadows & Elevation

### Light Mode Shadows
```css
/* Embossed (inset) */
box-shadow: inset 2px 2px 5px #E2E8F0, inset -2px -2px 5px #FFFFFF;

/* Pressed */
box-shadow: inset 1px 1px 3px #E2E8F0, inset -1px -1px 3px #FFFFFF;

/* Elevated */
box-shadow: 5px 5px 10px #CBD5E1, -5px -5px 10px #FFFFFF;

/* Hover */
box-shadow: 8px 8px 15px #CBD5E1, -8px -8px 15px #FFFFFF;
```

### Dark Mode Shadows
```css
/* Embossed (inset) */
box-shadow: inset 2px 2px 5px #0F172A, inset -2px -2px 5px #334155;

/* Pressed */
box-shadow: inset 1px 1px 3px #0F172A, inset -1px -1px 3px #334155;

/* Elevated */
box-shadow: 5px 5px 10px #000000, -5px -5px 10px #334155;

/* Hover */
box-shadow: 8px 8px 15px #000000, -8px -8px 15px #334155;
```

## Typography

### Font Family
- **Primary:** Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif
- **Code:** 'Courier New', monospace

### Font Sizes
```
Display:    48px (font-weight: 700)
Heading 1:  36px (font-weight: 600)
Heading 2:  28px (font-weight: 600)
Heading 3:  24px (font-weight: 500)
Body Large: 18px (font-weight: 400)
Body:       16px (font-weight: 400)
Small:      14px (font-weight: 400)
Tiny:       12px (font-weight: 500)
```

## Components

### Buttons
- **Primary**: Neumorphic elevated with accent color
- **Secondary**: Embossed/inset style
- **Tertiary**: Minimal with accent text
- **State**: Hover (deeper shadow), Pressed (inset), Disabled (opacity 0.5)

### Cards
- **Default**: Elevated with subtle shadow
- **Elevated**: Deeper shadow for important content
- **Embossed**: Inset shadow for input areas

### Input Fields
- **Style**: Embossed/inset appearance
- **Focus**: Accent color border + subtle glow
- **Error**: Red accent with error shadow
- **Success**: Green accent

## Spacing Scale

```
xs:  4px
sm:  8px
md:  12px
lg:  16px
xl:  24px
2xl: 32px
3xl: 48px
4xl: 64px
```

## Border Radius

```
sm:  4px
md:  8px
lg:  12px
xl:  16px
2xl: 24px
full: 9999px
```

## Transitions & Animations

### Duration
```
instant:  0ms
fast:     100ms
normal:   200ms
slow:     300ms
slower:   500ms
```

### Easing
```
linear:     cubic-bezier(0.25, 0.46, 0.45, 0.94)
ease-in:    cubic-bezier(0.42, 0, 1, 1)
ease-out:   cubic-bezier(0, 0, 0.58, 1)
ease-in-out: cubic-bezier(0.42, 0, 0.58, 1)
```

## Rules to Follow

### 1. Consistency
- Always use colors from the palette
- Maintain consistent spacing using the scale
- Use defined shadows - never create custom ones

### 2. Accessibility
- Minimum contrast ratio 4.5:1 for text
- All interactive elements must be keyboard accessible
- Include proper ARIA labels
- Support keyboard navigation

### 3. Responsiveness
- Mobile first approach
- Breakpoints: sm(640px), md(768px), lg(1024px), xl(1280px)
- Touch targets minimum 44x44px

### 4. Performance
- Use CSS transitions instead of animations where possible
- Limit animations to 300ms or less
- Lazy load images
- Optimize SVGs

### 5. Dark Mode
- Always support both light and dark modes
- Use CSS variables for theme colors
- Test contrast in both modes
- Provide smooth transition (200ms)

### 6. Code Style
- Use Tailwind CSS classes
- Keep components small and reusable
- Follow React best practices
- Use semantic HTML

## Component Checklist

When creating new components:
- [ ] Works in light and dark mode
- [ ] Responsive on mobile, tablet, desktop
- [ ] Keyboard accessible
- [ ] Proper focus states
- [ ] Loading states
- [ ] Error states
- [ ] Hover states
- [ ] Proper spacing using scale
- [ ] Uses design system colors
- [ ] Uses design system shadows
- [ ] No custom CSS outside Tailwind

## Examples

### Button (Neumorphic)
```html
<!-- Primary Button (Light Mode) -->
<button class="
  px-6 py-3 rounded-lg
  bg-gradient-to-b from-[#F0F4F9] to-[#FFFFFF]
  text-[#2D3748] font-medium
  shadow-[5px_5px_10px_#CBD5E1,-5px_-5px_10px_#FFFFFF]
  hover:shadow-[8px_8px_15px_#CBD5E1,-8px_-8px_15px_#FFFFFF]
  active:shadow-[inset_1px_1px_3px_#E2E8F0,inset_-1px_-1px_3px_#FFFFFF]
  transition-shadow duration-200
">
  Upload
</button>
```

### Card (Neumorphic)
```html
<!-- Card (Light Mode) -->
<div class="
  p-6 rounded-2xl
  bg-[#FFFFFF]
  shadow-[5px_5px_10px_#CBD5E1,-5px_-5px_10px_#FFFFFF]
  hover:shadow-[8px_8px_15px_#CBD5E1,-8px_-8px_15px_#FFFFFF]
  transition-shadow duration-200
">
  Card Content
</div>
```

### Input (Neumorphic Embossed)
```html
<!-- Input Field (Light Mode) -->
<input class="
  w-full px-4 py-3 rounded-lg
  bg-[#F0F4F9]
  shadow-[inset_2px_2px_5px_#E2E8F0,inset_-2px_-2px_5px_#FFFFFF]
  focus:shadow-[inset_1px_1px_3px_#E2E8F0,inset_-1px_-1px_3px_#FFFFFF]
  focus:outline-none focus:ring-2 focus:ring-[#667EEA]
  text-[#2D3748] placeholder-[#94A3B8]
  transition-all duration-200
" />
```

## Theme Implementation

### CSS Variables (Recommended)
```css
:root {
  --bg-primary: #F0F4F9;
  --bg-secondary: #FFFFFF;
  --text-primary: #2D3748;
  --text-secondary: #718096;
  --accent: #667EEA;
  --shadow-sm: 2px 2px 5px #E2E8F0, -2px -2px 5px #FFFFFF;
  --shadow-md: 5px 5px 10px #CBD5E1, -5px -5px 10px #FFFFFF;
}

@media (prefers-color-scheme: dark) {
  :root {
    --bg-primary: #0F172A;
    --bg-secondary: #1E293B;
    --text-primary: #F1F5F9;
    --text-secondary: #94A3B8;
    --accent: #818CF8;
    --shadow-sm: 2px 2px 5px #0F172A, -2px -2px 5px #334155;
    --shadow-md: 5px 5px 10px #000000, -5px -5px 10px #334155;
  }
}
```

## Maintenance

- Review design every sprint
- Keep color palette updated
- Test all components in both modes
- Document new patterns
- Get design review before major changes

---

**Last Updated:** 2026-12-01
**Version:** 1.0
**Maintainer:** Thien Nguyen
