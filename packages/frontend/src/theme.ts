// Design system and theme
export const theme = {
  colors: {
    primary: '#5980a6',
    primaryLight: '#eef6ff',
    background: '#f2f2f3',
    dark: '#1d1f20',
    text: '#1d1f20',
    textLight: 'rgba(29,31,32,.72)',
    textMuted: 'rgba(29,31,32,.68)',
    border: 'rgba(29,31,32,.16)',
    borderDark: 'rgba(29,31,32,.35)',
    disabled: '#c9cacd',
    error: '#d32f2f',
    success: '#388e3c',
  },
  fonts: {
    barlow: "'Barlow', system-ui, sans-serif",
    barlowCondensed: "'Barlow Condensed', sans-serif",
    mono: "'Monaco', 'Courier New', monospace",
  },
  spacing: {
    xs: '4px',
    sm: '8px',
    md: '12px',
    lg: '16px',
    xl: '24px',
    xxl: '32px',
    xxxl: '48px',
  },
  borderRadius: '4px',
};

export const globalStyles = `
  * {
    margin: 0;
    padding: 0;
    box-sizing: border-box;
  }

  html, body {
    font-family: ${theme.fonts.barlow};
    color: ${theme.colors.text};
    background: ${theme.colors.background};
    font-size: 15px;
    line-height: 1.55;
  }

  button, input, select {
    font: inherit;
    color: inherit;
  }

  a {
    color: ${theme.colors.primary};
    text-decoration: none;
  }

  @keyframes slideIn {
    from {
      transform: translateX(-100%);
    }
    to {
      transform: translateX(350%);
    }
  }

  @keyframes spin {
    from {
      transform: rotate(0deg);
    }
    to {
      transform: rotate(360deg);
    }
  }
`;
