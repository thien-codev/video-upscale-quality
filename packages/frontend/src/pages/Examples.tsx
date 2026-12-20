import React from 'react';
import { Header } from '../components';
import { theme } from '../theme';

interface ExamplesProps {
  onNavigate: (page: string) => void;
  isAuthenticated?: boolean;
  user?: { username: string; email: string } | null;
  onLogout?: () => void;
}

export const Examples: React.FC<ExamplesProps> = ({ onNavigate, isAuthenticated = false, user, onLogout }) => {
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
      <style>{`
        @media (max-width: 1024px) {
          .examples-main { padding: 48px 24px !important; }
          .examples-heading { font-size: 36px !important; }
          .examples-grid { grid-template-columns: repeat(2, minmax(0, 1fr)) !important; }
        }
        @media (max-width: 768px) {
          .examples-main { padding: 32px 16px !important; }
          .examples-label { font-size: 12px !important; margin-bottom: 12px !important; }
          .examples-heading { font-size: 28px !important; margin-bottom: 24px !important; }
          .examples-grid { grid-template-columns: 1fr !important; }
          .examples-title { font-size: 16px !important; }
        }
        @media (max-width: 480px) {
          .examples-main { padding: 24px 12px !important; }
          .examples-heading { font-size: 24px !important; }
          .examples-title { font-size: 14px !important; }
        }
      `}</style>
      <Header currentPage="Examples" onSignIn={() => onNavigate('signin')} isAuthenticated={isAuthenticated} user={user} onLogout={onLogout} onNavigate={onNavigate} />

      <main className="examples-main" style={{ maxWidth: '1120px', width: '100%', margin: '0 auto', padding: `56px ${theme.spacing.xxxl}`, boxSizing: 'border-box' }}>
        <div className="examples-label" style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '14px', letterSpacing: '.08em', textTransform: 'uppercase', color: '#416180', marginBottom: theme.spacing.md }}>
          Examples
        </div>

        <h2 className="examples-heading" style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '48px', margin: `0 0 ${theme.spacing.xxxl}` }}>
          Before and after, from real output
        </h2>

        <div className="examples-grid" style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: theme.spacing.xxxl }}>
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
                <span className="examples-title" style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '20px' }}>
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
