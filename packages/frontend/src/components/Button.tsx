import { theme } from '../theme';

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'tertiary' | 'disabled';
  size?: 'sm' | 'md' | 'lg';
}

export const Button = ({ variant = 'primary', size = 'md', ...props }: ButtonProps) => {
  const baseStyles = `
    font-family: ${theme.fonts.barlowCondensed};
    font-weight: 600;
    border-radius: ${theme.borderRadius};
    cursor: pointer;
    border: none;
    transition: all 0.2s;
    white-space: nowrap;
  `;

  const sizeStyles = {
    sm: `padding: ${theme.spacing.sm} ${theme.spacing.md}; font-size: 14px;`,
    md: `padding: 11px 20px; font-size: 16px;`,
    lg: `padding: 12px 26px; font-size: 18px;`,
  };

  const variantStyles = {
    primary: `
      background: ${theme.colors.primary};
      color: ${theme.colors.background};
      &:hover { opacity: 0.9; }
      &:active { transform: scale(0.98); }
    `,
    secondary: `
      background: transparent;
      border: 1px solid ${theme.colors.border};
      color: ${theme.colors.text};
      &:hover { background: ${theme.colors.primaryLight}; }
    `,
    tertiary: `
      background: transparent;
      border: 0;
      color: ${theme.colors.primary};
      padding: ${theme.spacing.sm};
      &:hover { opacity: 0.8; }
    `,
    disabled: `
      background: ${theme.colors.disabled};
      color: ${theme.colors.background};
      cursor: not-allowed;
      opacity: 0.6;
    `,
  };

  return (
    <button
      style={{
        ...Object.fromEntries(
          `${baseStyles} ${sizeStyles[size]} ${variantStyles[variant]}`
            .split(';')
            .filter(Boolean)
            .map(rule => {
              const [key, value] = rule.split(':').map(s => s.trim());
              return [key, value];
            })
        ),
      } as React.CSSProperties}
      {...props}
    />
  );
};
