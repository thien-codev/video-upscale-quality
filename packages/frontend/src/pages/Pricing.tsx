import React, { useEffect, useState } from 'react';
import { Header, Button } from '../components';
import { theme } from '../theme';
import { billingAPI, CreditPack, Plan } from '../services/api';

interface PricingProps {
  onNavigate: (page: string) => void;
  isAuthenticated?: boolean;
  user?: { username: string; email: string } | null;
  onLogout?: () => void;
  // Set when the browser comes back from Stripe Checkout (#billing=success|cancelled)
  billingResult?: string | null;
}

const RES_LABEL: Record<string, string> = { hd: 'HD', '1080p': '1080p', '2k': '2K', '4k': '4K', '8k': '8K' };

const planFeatures = (p: Plan): string[] => [
  `${p.monthly_credits.toLocaleString()} credits / month`,
  `Images up to ${RES_LABEL[p.max_image_resolution] || p.max_image_resolution}, video up to ${RES_LABEL[p.max_video_resolution] || p.max_video_resolution}`,
  `${p.concurrent_jobs} job${p.concurrent_jobs > 1 ? 's' : ''} at a time`,
  p.batch_size_limit > 1 ? `Batch upload (${p.batch_size_limit} files)` : 'Single file uploads',
];

export const Pricing: React.FC<PricingProps> = ({ onNavigate, isAuthenticated = false, user, onLogout, billingResult }) => {
  const [plans, setPlans] = useState<Plan[]>([]);
  const [packs, setPacks] = useState<CreditPack[]>([]);
  const [cycle, setCycle] = useState<'monthly' | 'annual'>('monthly');
  const [currentPlan, setCurrentPlan] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    billingAPI.plans()
      .then((data) => {
        setPlans(data.plans.filter((p) => p.monthly_price > 0));
        setPacks(data.credit_packs);
      })
      .catch((e) => setError(e instanceof Error ? e.message : 'Could not load plans'));
  }, []);

  useEffect(() => {
    if (!isAuthenticated) return;
    billingAPI.subscription().then((s) => setCurrentPlan(s.plan)).catch(() => setCurrentPlan(null));
  }, [isAuthenticated, billingResult]);

  const startCheckout = async (key: string, body: Parameters<typeof billingAPI.checkout>[0]) => {
    if (!isAuthenticated) {
      onNavigate('signin');
      return;
    }
    setBusy(key);
    setError('');
    try {
      const url = await billingAPI.checkout(body);
      window.location.assign(url);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not start checkout');
      setBusy(null);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', minHeight: '100vh', backgroundColor: 'white' }}>
      <style>{`
        @media (max-width: 1024px) {
          .pricing-main { padding: 48px 24px !important; }
          .pricing-heading { font-size: 36px !important; }
          .pricing-grid { grid-template-columns: 1fr !important; gap: 24px !important; }
        }
        @media (max-width: 768px) {
          .pricing-main { padding: 32px 16px !important; }
          .pricing-heading { font-size: 28px !important; margin: 12px 0 20px !important; }
        }
      `}</style>
      <Header currentPage="Pricing" onSignIn={() => onNavigate('signin')} isAuthenticated={isAuthenticated} user={user} onLogout={onLogout} onNavigate={onNavigate} />

      <main className="pricing-main" style={{ maxWidth: '1120px', width: '100%', margin: '0 auto', padding: `56px ${theme.spacing.xxxl}`, boxSizing: 'border-box' }}>
        <div style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '14px', letterSpacing: '.08em', textTransform: 'uppercase', color: '#416180', marginBottom: theme.spacing.md }}>
          Pricing
        </div>
        <h2 className="pricing-heading" style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '48px', margin: `0 0 ${theme.spacing.md}` }}>
          Simple, transparent pricing
        </h2>
        <p style={{ maxWidth: '640px', color: theme.colors.textLight, margin: `0 0 ${theme.spacing.xl}` }}>
          Choose a plan or top up credits. Payments are handled by Stripe.
          {currentPlan && <> You are on the <strong data-testid="current-plan">{currentPlan}</strong> plan.</>}
        </p>

        {billingResult === 'success' && (
          <div role="status" style={{ background: '#e8f7ec', border: '1px solid #63b97a', color: '#1e6b33', padding: theme.spacing.md, marginBottom: theme.spacing.lg }}>
            Payment received. Your credits are added as soon as Stripe confirms the payment.
          </div>
        )}
        {billingResult === 'cancelled' && (
          <div role="status" style={{ background: '#fff7e0', border: '1px solid #e0b84a', color: '#7a5a00', padding: theme.spacing.md, marginBottom: theme.spacing.lg }}>
            Checkout was cancelled. You were not charged.
          </div>
        )}
        {error && (
          <div role="alert" style={{ background: '#ffe8e8', border: '1px solid #ff6b6b', color: '#c92a2a', padding: theme.spacing.md, marginBottom: theme.spacing.lg }}>
            {error}
          </div>
        )}

        <div style={{ display: 'flex', gap: theme.spacing.sm, marginBottom: theme.spacing.xl }}>
          {(['monthly', 'annual'] as const).map((c) => (
            <Button key={c} size="sm" variant={cycle === c ? 'primary' : 'secondary'} onClick={() => setCycle(c)}>
              {c === 'monthly' ? 'Monthly' : 'Annual (2 months free)'}
            </Button>
          ))}
        </div>

        <div className="pricing-grid" style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: theme.spacing.xxxl }}>
          {plans.map((plan) => {
            const price = cycle === 'annual' ? plan.annual_price : plan.monthly_price;
            const isCurrent = currentPlan === plan.id;
            return (
              <div key={plan.id} data-testid={`plan-${plan.id}`} className="pricing-card" style={{ border: `1px solid ${isCurrent ? theme.colors.primary : theme.colors.border}`, padding: theme.spacing.xxxl, display: 'flex', flexDirection: 'column', gap: theme.spacing.lg, minWidth: 0, background: theme.colors.background }}>
                <div style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '24px' }}>{plan.name}</div>
                <div style={{ fontFamily: theme.fonts.mono, fontSize: '12px', color: theme.colors.textMuted }}>
                  ${price} · {cycle === 'annual' ? '/year' : '/month'}
                </div>
                <div style={{ fontSize: '14px', color: theme.colors.textLight }}>
                  {planFeatures(plan).map((f) => <div key={f} style={{ marginBottom: theme.spacing.sm }}>✓ {f}</div>)}
                </div>
                <Button
                  size="lg"
                  style={{ marginTop: 'auto', width: '100%' }}
                  disabled={busy !== null || isCurrent}
                  onClick={() => startCheckout(plan.id, { kind: 'subscription', plan: plan.id, billing_cycle: cycle })}
                >
                  {isCurrent ? 'Current plan' : busy === plan.id ? 'Opening checkout...' : 'Choose plan'}
                </Button>
              </div>
            );
          })}
          <div className="pricing-card" style={{ border: `1px solid ${theme.colors.border}`, padding: theme.spacing.xxxl, display: 'flex', flexDirection: 'column', gap: theme.spacing.lg, minWidth: 0, background: theme.colors.background }}>
            <div style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '24px' }}>Enterprise</div>
            <div style={{ fontFamily: theme.fonts.mono, fontSize: '12px', color: theme.colors.textMuted }}>Custom · pricing</div>
            <div style={{ fontSize: '14px', color: theme.colors.textLight }}>
              {['Custom limits', 'Dedicated API', '24/7 support', 'On-premise option'].map((f) => <div key={f} style={{ marginBottom: theme.spacing.sm }}>✓ {f}</div>)}
            </div>
            <a href="mailto:sales@example.com?subject=Enterprise%20plan" style={{ marginTop: 'auto' }}>
              <Button size="lg" variant="secondary" style={{ width: '100%' }}>Contact us</Button>
            </a>
          </div>
        </div>

        <h3 style={{ fontFamily: theme.fonts.barlowCondensed, fontWeight: 600, fontSize: '28px', margin: `${theme.spacing.xxxl} 0 ${theme.spacing.md}` }}>Top up credits</h3>
        <div style={{ display: 'flex', gap: theme.spacing.xl, flexWrap: 'wrap' }}>
          {packs.map((pack) => (
            <div key={pack.id} data-testid={`pack-${pack.id}`} style={{ border: `1px solid ${theme.colors.border}`, padding: theme.spacing.xl, minWidth: 200, display: 'flex', flexDirection: 'column', gap: theme.spacing.md }}>
              <strong style={{ fontSize: '20px' }}>{pack.credits.toLocaleString()} credits</strong>
              <span style={{ color: theme.colors.textMuted }}>${pack.price} one-time</span>
              <Button size="md" disabled={busy !== null} onClick={() => startCheckout(pack.id, { kind: 'credits', pack: pack.id })}>
                {busy === pack.id ? 'Opening checkout...' : 'Buy'}
              </Button>
            </div>
          ))}
        </div>
      </main>
    </div>
  );
};
