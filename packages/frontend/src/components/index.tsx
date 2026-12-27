import React, { useState } from 'react';
import { theme } from '../theme';

// Button Component
interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'tertiary' | 'disabled';
  size?: 'sm' | 'md' | 'lg';
}

export const Button: React.FC<ButtonProps> = ({ variant = 'primary', size = 'md', children, ...props }) => {
  const baseStyles: React.CSSProperties = {
    fontFamily: theme.fonts.barlowCondensed,
    fontWeight: 600,
    borderRadius: theme.borderRadius,
    cursor: 'pointer',
    border: 'none',
    transition: 'all 0.2s',
    whiteSpace: 'nowrap',
  };

  const sizeStyles: Record<string, React.CSSProperties> = {
    sm: { padding: `${theme.spacing.sm} ${theme.spacing.md}`, fontSize: '14px' },
    md: { padding: '11px 20px', fontSize: '16px' },
    lg: { padding: '12px 26px', fontSize: '18px' },
  };

  const variantStyles: Record<string, React.CSSProperties> = {
    primary: {
      background: theme.colors.primary,
      color: theme.colors.background,
    },
    secondary: {
      background: 'transparent',
      border: `1px solid ${theme.colors.border}`,
      color: theme.colors.text,
    },
    tertiary: {
      background: 'transparent',
      border: 'none',
      color: theme.colors.primary,
      padding: theme.spacing.sm,
    },
    disabled: {
      background: theme.colors.disabled,
      color: theme.colors.background,
      cursor: 'not-allowed',
      opacity: 0.6,
    },
  };

  return (
    <button
      style={{
        ...baseStyles,
        ...sizeStyles[size],
        ...variantStyles[variant],
      }}
      {...props}
    >
      {children}
    </button>
  );
};

// Header Component
interface HeaderProps {
  currentPage?: string;
  onSignIn?: () => void;
  isAuthenticated?: boolean;
  user?: { username: string; email: string; profile_picture_url?: string | null; is_admin?: boolean } | null;
  onLogout?: () => void;
  onNavigate?: (page: string) => void;
  style?: React.CSSProperties;
}

export const Header: React.FC<HeaderProps> = ({ currentPage = 'Upscaler', onSignIn, isAuthenticated = false, user, onLogout, onNavigate, style }) => {
  const [menuOpen, setMenuOpen] = useState(false);
  const navItems = [
    { name: 'Upscaler', page: 'home' },
    { name: 'Pricing', page: 'pricing' },
    { name: 'Examples', page: 'examples' },
    { name: 'Settings', page: 'settings' },
    ...(isAuthenticated ? [{ name: 'History', page: 'history' }] : []),
    ...(isAuthenticated && user?.is_admin ? [{ name: 'Admin', page: 'admin' }] : []),
  ];
  return (
    <header
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: theme.spacing.xxxl,
        padding: `0 ${theme.spacing.xxxl}`,
        height: '60px',
        minHeight: '60px',
        maxHeight: '60px',
        borderBottom: `1px solid ${theme.colors.border}`,
        backgroundColor: 'white',
        flexWrap: 'wrap',
        overflow: 'hidden',
        ...style,
      }}
    >
      <style>{`
        @media (max-width: 768px) {
          .header-logo { font-size: 14px !important; }
          .header-logo svg { width: 16px !important; height: 16px !important; }
          .header-nav { gap: 2px !important; }
          .header-nav button { padding: 4px 8px !important; font-size: 12px !important; }
          .header-auth button { font-size: 12px !important; padding: 6px 12px !important; }
        }
        .header-menu-toggle { display: none; }
        .header-mobile-menu { display: none; }
        @media (max-width: 480px) {
          .header-nav { display: none !important; }
          .header-menu-toggle { display: inline-flex; margin-left: auto; }
          .header-mobile-menu { display: flex; }
          header { gap: 8px !important; padding: 0 12px !important; flex-wrap: nowrap !important; }
        }
      `}</style>
      <button
        className="header-logo"
        style={{
          fontFamily: theme.fonts.barlowCondensed,
          fontWeight: 600,
          fontSize: '20px',
          display: 'flex',
          alignItems: 'center',
          gap: theme.spacing.md,
          whiteSpace: 'nowrap',
          cursor: 'pointer',
          background: 'transparent',
          border: 'none',
          padding: 0,
        }}
        onClick={() => {
          if (onNavigate) onNavigate('home');
        }}
      >
        <svg width="24" height="24" viewBox="0 0 120 120" aria-hidden="true">
          <rect x="6" y="78" width="36" height="36" fill={theme.colors.primary} opacity="0.4" />
          <rect x="42" y="6" width="72" height="72" fill={theme.colors.primary} />
        </svg>
        UPSCALE
      </button>

      <nav
        className="header-nav"
        style={{
          display: 'flex',
          gap: theme.spacing.sm,
          flex: 1,
          pointerEvents: 'auto',
          flexWrap: 'nowrap',
          minWidth: 0,
        }}
      >
        {navItems.map((item) => (
          <button
            key={item.name}
            onClick={() => {
              if (onNavigate) onNavigate(item.page);
            }}
            style={{
              padding: `${theme.spacing.sm} ${theme.spacing.md}`,
              borderRadius: theme.borderRadius,
              fontFamily: theme.fonts.barlowCondensed,
              fontWeight: 600,
              fontSize: '16px',
              background: currentPage === item.name ? theme.colors.primaryLight : 'transparent',
              color: currentPage === item.name ? theme.colors.primary : theme.colors.text,
              cursor: 'pointer',
              border: 'none',
              transition: 'all 0.2s',
              pointerEvents: 'auto',
              zIndex: 10,
            }}
          >
            {item.name}
          </button>
        ))}
      </nav>

      <button
        type="button"
        className="header-menu-toggle"
        aria-label="Menu"
        aria-expanded={menuOpen}
        aria-controls="header-mobile-menu"
        onClick={() => setMenuOpen((o) => !o)}
        style={{ alignItems: 'center', justifyContent: 'center', width: '40px', height: '40px', background: 'transparent', border: `1px solid ${theme.colors.border}`, borderRadius: theme.borderRadius, cursor: 'pointer', fontSize: '20px', lineHeight: 1 }}
      >
        {menuOpen ? '\u2715' : '\u2630'}
      </button>
      {menuOpen && (
        <nav
          id="header-mobile-menu"
          className="header-mobile-menu"
          aria-label="Main"
          style={{ position: 'fixed', top: '60px', left: 0, right: 0, zIndex: 1000, flexDirection: 'column', background: 'white', borderBottom: `1px solid ${theme.colors.border}`, boxShadow: '0 8px 16px rgba(0,0,0,0.08)' }}
        >
          {navItems.map((item) => (
            <button
              key={item.name}
              type="button"
              onClick={() => {
                setMenuOpen(false);
                onNavigate?.(item.page);
              }}
              style={{ padding: '14px 16px', textAlign: 'left', background: currentPage === item.name ? theme.colors.primaryLight : 'transparent', border: 'none', borderBottom: `1px solid ${theme.colors.border}`, fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '18px', cursor: 'pointer' }}
            >
              {item.name}
            </button>
          ))}
        </nav>
      )}

      <div className="header-auth" style={{ display: 'flex', alignItems: 'center', gap: theme.spacing.md }}>
        {isAuthenticated ? (
          <>
            {user && (
              user.profile_picture_url ? (
                <img
                  src={user.profile_picture_url}
                  alt={user.username || user.email}
                  title={user.email}
                  style={{
                    width: '32px',
                    height: '32px',
                    borderRadius: '50%',
                    flexShrink: 0,
                    objectFit: 'cover',
                  }}
                />
              ) : (
                <div
                  style={{
                    width: '32px',
                    height: '32px',
                    borderRadius: '50%',
                    background: theme.colors.primary,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    color: 'white',
                    fontWeight: 600,
                    fontSize: '14px',
                    flexShrink: 0,
                  }}
                  title={user.email}
                >
                  {user.username ? user.username[0].toUpperCase() : user.email[0].toUpperCase()}
                </div>
              )
            )}
            <Button variant="secondary" size="sm" onClick={onLogout}>
              Sign out
            </Button>
          </>
        ) : (
          <Button variant="secondary" size="sm" onClick={onSignIn}>
            Sign in
          </Button>
        )}
      </div>
    </header>
  );
};

// Input Component
interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  error?: string;
}

export const Input: React.FC<InputProps> = ({ label, error, ...props }) => {
  return (
    <label
      style={{
        display: 'flex',
        flexDirection: 'column',
        gap: theme.spacing.sm,
        fontSize: '14px',
      }}
    >
      {label && <strong style={{ fontWeight: 600 }}>{label}</strong>}
      <input
        style={{
          padding: '11px',
          border: `1px solid ${error ? theme.colors.error : theme.colors.border}`,
          background: theme.colors.background,
          borderRadius: theme.borderRadius,
          fontSize: '15px',
          fontFamily: 'inherit',
        }}
        {...props}
      />
      {error && <span style={{ color: theme.colors.error, fontSize: '12px' }}>{error}</span>}
    </label>
  );
};

// Card Component
interface CardProps {
  children: React.ReactNode;
  style?: React.CSSProperties;
}

export const Card: React.FC<CardProps> = ({ children, style }) => {
  return (
    <div
      style={{
        border: `1px solid ${theme.colors.border}`,
        padding: theme.spacing.xxxl,
        display: 'flex',
        flexDirection: 'column',
        gap: theme.spacing.lg,
        minWidth: 0,
        background: theme.colors.background,
        borderRadius: theme.borderRadius,
        ...style,
      }}
    >
      {children}
    </div>
  );
};

// Segment Control Component
interface SegmentControlProps {
  options: string[];
  value: string;
  onChange: (value: string) => void;
  size?: 'sm' | 'md' | 'lg';
}

export const SegmentControl: React.FC<SegmentControlProps> = ({
  options,
  value,
  onChange,
  size = 'md',
}) => {
  const sizeMap = {
    sm: { fontSize: '14px', padding: theme.spacing.sm },
    md: { fontSize: '16px', padding: `${theme.spacing.sm} ${theme.spacing.md}` },
    lg: { fontSize: '18px', padding: theme.spacing.lg },
  };

  return (
    <div
      style={{
        display: 'flex',
        border: `1px solid ${theme.colors.border}`,
        borderRadius: theme.borderRadius,
        overflow: 'hidden',
      }}
    >
      {options.map((option) => (
        <button
          key={option}
          onClick={() => onChange(option)}
          style={{
            flex: 1,
            ...sizeMap[size],
            textAlign: 'center',
            background: value === option ? theme.colors.primary : 'white',
            color: value === option ? 'white' : theme.colors.text,
            border: 'none',
            cursor: 'pointer',
            fontFamily: theme.fonts.barlowCondensed,
            fontWeight: 600,
            transition: 'all 0.2s',
          }}
        >
          {option}
        </button>
      ))}
    </div>
  );
};

// Progress Bar Component
interface ProgressBarProps {
  percentage: number;
}

export const ProgressBar: React.FC<ProgressBarProps> = ({ percentage }) => {
  return (
    <div
      style={{
        position: 'relative',
        height: '6px',
        background: theme.colors.border,
        overflow: 'hidden',
        borderRadius: theme.borderRadius,
      }}
    >
      <div
        style={{
          position: 'absolute',
          top: 0,
          bottom: 0,
          left: 0,
          width: `${percentage}%`,
          background: theme.colors.primary,
          transition: 'width 0.3s ease',
        }}
      />
    </div>
  );
};

// Chip Component
interface ChipProps {
  children: React.ReactNode;
  selected?: boolean;
  onClick?: () => void;
}

export const Chip: React.FC<ChipProps> = ({ children, selected, onClick }) => {
  return (
    <button
      onClick={onClick}
      style={{
        background: selected ? theme.colors.primary : 'transparent',
        border: `1px solid ${theme.colors.border}`,
        padding: `${theme.spacing.sm} ${theme.spacing.md}`,
        borderRadius: theme.borderRadius,
        fontSize: '14px',
        color: selected ? 'white' : theme.colors.text,
        cursor: 'pointer',
        fontFamily: 'inherit',
        transition: 'all 0.2s',
      }}
    >
      {children}
    </button>
  );
};

// File Thumbnail Component
interface ThumbnailProps {
  size?: number;
}

export const Thumbnail: React.FC<ThumbnailProps> = ({ size = 56 }) => {
  return (
    <div
      style={{
        width: `${size}px`,
        height: `${size}px`,
        flex: 'none',
        background: 'repeating-linear-gradient(45deg, #d6ebff 0 6px, #eef6ff 6px 12px)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        font: `500 9px/1.2 ${theme.fonts.mono}`,
        color: '#416180',
        textAlign: 'center',
        borderRadius: theme.borderRadius,
      }}
    >
      [image]
    </div>
  );
};

// Loading Spinner Component
export const Spinner: React.FC<{ size?: number }> = ({ size = 24 }) => {
  return (
    <div
      style={{
        width: `${size}px`,
        height: `${size}px`,
        border: `3px solid ${theme.colors.border}`,
        borderTopColor: theme.colors.primary,
        borderRadius: '50%',
        animation: 'spin 1s linear infinite',
      }}
    />
  );
};
