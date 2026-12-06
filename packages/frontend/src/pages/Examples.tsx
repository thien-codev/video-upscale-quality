import React from 'react';
import { Header } from '../components';
import { theme } from '../theme';

interface ExamplesProps {
  onNavigate: (page: string) => void;
  isAuthenticated?: boolean;
}

export const Examples: React.FC<ExamplesProps> = ({ onNavigate, isAuthenticated = false }) => {
  const examples = [
    { title: 'Portraits', type: 'Image' },
    { title: 'Landscapes', type: 'Image' },
    { title: 'Old photographs', type: 'Image' },
    { title: 'Anime & illustrations', type: 'Image' },
    { title: 'Gaming footage', type: 'Video' },
    { title: 'Social media videos', type: 'Video' },
  ];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', backgroundColor: 'white' }}>
      <Header currentPage="Examples" onSignIn={() => onNavigate('signin')} isAuthenticated={isAuthenticated} onNavigate={onNavigate} />

      <main style={{ maxWidth: '1120px', width: '100%', margin: '0 auto', padding: `56px ${theme.spacing.xxxl}`, boxSizing: 'border-box' }}>
        <div style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '14px', letterSpacing: '.08em', textTransform: 'uppercase', color: '#416180', marginBottom: theme.spacing.md }}>
          Examples
        </div>

        <h2 style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '48px', margin: `0 0 ${theme.spacing.xxxl}` }}>
          Before and after, from real output
        </h2>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: theme.spacing.xxxl }}>
          {examples.map((example) => (
            <div key={example.title}>
              <div
                style={{
                  aspectRatio: '4/3',
                  background: 'repeating-linear-gradient(45deg, #d6ebff 0 6px, #eef6ff 6px 12px)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontFamily: theme.fonts.mono,
                  fontSize: '12px',
                  fontWeight: 500,
                  color: '#416180',
                  textAlign: 'center',
                  padding: theme.spacing.md,
                  border: `1px solid ${theme.colors.border}`,
                  borderRadius: theme.borderRadius,
                }}
              >
                [Before/After Slider - Sample]
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginTop: theme.spacing.lg }}>
                <span style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '20px' }}>
                  {example.title}
                </span>
                <span style={{ fontFamily: theme.fonts.mono, fontSize: '12px', color: theme.colors.textMuted }}>
                  {example.type}
                </span>
              </div>
            </div>
          ))}
        </div>
      </main>
    </div>
  );
};
