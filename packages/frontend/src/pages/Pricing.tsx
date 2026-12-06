import React from 'react';
import { Header, Button } from '../components';
import { theme } from '../theme';

interface PricingProps {
  onNavigate: (page: string) => void;
  isAuthenticated?: boolean;
}

export const Pricing: React.FC<PricingProps> = ({ onNavigate, isAuthenticated = false }) => {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', backgroundColor: 'white' }}>
      <Header currentPage="Pricing" onSignIn={() => onNavigate('signin')} isAuthenticated={isAuthenticated} onNavigate={onNavigate} />

      <main style={{ maxWidth: '1120px', width: '100%', margin: '0 auto', padding: `56px ${theme.spacing.xxxl}`, boxSizing: 'border-box' }}>
        <div style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '14px', letterSpacing: '.08em', textTransform: 'uppercase', color: '#416180', marginBottom: theme.spacing.md }}>
          Pricing
        </div>

        <h2 style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '48px', margin: `0 0 ${theme.spacing.md}` }}>
          Simple, transparent pricing
        </h2>

        <p style={{ maxWidth: '640px', color: theme.colors.textLight, margin: `0 0 ${theme.spacing.xxxl}` }}>
          Choose the plan that works best for your needs. Scale up anytime.
        </p>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: theme.spacing.xxxl }}>
          {[
            { name: 'Starter', price: '$9', unit: '/month', features: ['100 uploads/month', 'Up to 4K resolution', 'Standard support'] },
            { name: 'Professional', price: '$29', unit: '/month', features: ['Unlimited uploads', 'Up to 8K resolution', 'Priority support', 'Batch processing'] },
            { name: 'Enterprise', price: 'Custom', unit: 'pricing', features: ['Custom limits', 'Dedicated API', '24/7 support', 'On-premise option'] },
          ].map((plan) => (
            <div
              key={plan.name}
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
              <div style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '24px' }}>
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
