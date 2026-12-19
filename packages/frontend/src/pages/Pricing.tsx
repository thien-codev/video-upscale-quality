import React from 'react';
import { Header, Button } from '../components';
import { theme } from '../theme';

interface PricingProps {
  onNavigate: (page: string) => void;
  isAuthenticated?: boolean;
  user?: { username: string; email: string } | null;
  onLogout?: () => void;
}

export const Pricing: React.FC<PricingProps> = ({ onNavigate, isAuthenticated = false, user, onLogout }) => {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', backgroundColor: 'white' }}>
      <style>{`
        @media (max-width: 1024px) {
          .pricing-main { padding: 48px 24px !important; }
          .pricing-heading { font-size: 36px !important; }
          .pricing-grid { grid-template-columns: 1fr !important; gap: 24px !important; }
        }
        @media (max-width: 768px) {
          .pricing-main { padding: 32px 16px !important; }
          .pricing-label { font-size: 12px !important; margin-bottom: 12px !important; }
          .pricing-heading { font-size: 28px !important; margin: 12px 0 20px !important; }
          .pricing-desc { font-size: 14px !important; margin-bottom: 24px !important; }
        }
        @media (max-width: 480px) {
          .pricing-main { padding: 24px 12px !important; }
          .pricing-heading { font-size: 24px !important; }
          .pricing-card { padding: 20px !important; }
          .pricing-card-name { font-size: 18px !important; }
        }
      `}</style>
      <Header currentPage="Pricing" onSignIn={() => onNavigate('signin')} isAuthenticated={isAuthenticated} user={user} onLogout={onLogout} onNavigate={onNavigate} />

      <main className="pricing-main" style={{ maxWidth: '1120px', width: '100%', margin: '0 auto', padding: `56px ${theme.spacing.xxxl}`, boxSizing: 'border-box' }}>
        <div className="pricing-label" style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '14px', letterSpacing: '.08em', textTransform: 'uppercase', color: '#416180', marginBottom: theme.spacing.md }}>
          Pricing
        </div>

        <h2 className="pricing-heading" style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '48px', margin: `0 0 ${theme.spacing.md}` }}>
          Simple, transparent pricing
        </h2>

        <p className="pricing-desc" style={{ maxWidth: '640px', color: theme.colors.textLight, margin: `0 0 ${theme.spacing.xxxl}` }}>
          Choose the plan that works best for your needs. Scale up anytime.
        </p>

        <div className="pricing-grid" style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: theme.spacing.xxxl }}>
          {[
            { name: 'Starter', price: '$9', unit: '/month', features: ['100 uploads/month', 'Up to 4K resolution', 'Standard support'] },
            { name: 'Professional', price: '$29', unit: '/month', features: ['Unlimited uploads', 'Up to 8K resolution', 'Priority support', 'Batch processing'] },
            { name: 'Enterprise', price: 'Custom', unit: 'pricing', features: ['Custom limits', 'Dedicated API', '24/7 support', 'On-premise option'] },
          ].map((plan) => (
            <div
              key={plan.name}
              className="pricing-card"
              style={{
                position: 'relative',
                border: `1px solid ${theme.colors.border}`,
                padding: theme.spacing.xxxl,
                display: 'flex',
                flexDirection: 'column',
                gap: theme.spacing.lg,
                minWidth: 0,
                background: theme.colors.background,
              }}
            >
              <div className="pricing-card-name" style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '24px' }}>
                {plan.name}
              </div>
              <div style={{ fontFamily: theme.fonts.mono, fontSize: '12px', color: theme.colors.textMuted }}>
                {plan.price} · {plan.unit}
              </div>
              <div style={{ fontSize: '14px', color: theme.colors.textLight }}>
                {plan.features.map((feature) => (
                  <div key={feature} style={{ marginBottom: theme.spacing.sm }}>
                    ✓ {feature}
                  </div>
                ))}
              </div>
              <Button size="lg" style={{ marginTop: 'auto', width: '100%' }}>
                Choose plan
              </Button>
            </div>
          ))}
        </div>
      </main>
    </div>
  );
};
