import React, { useState, useEffect } from 'react';
import { Header, Button } from '../components';
import { theme } from '../theme';
import { API_URL } from '../services/api';
import { AccountSecurity } from '../components/AccountSecurity';

interface SettingsProps {
  onNavigate: (page: string) => void;
  isAuthenticated?: boolean;
  onLogout?: () => void;
  user?: { username: string; email: string; email_verified?: boolean; auth_provider?: string } | null;
}

export const Settings: React.FC<SettingsProps> = ({
  onNavigate,
  isAuthenticated = false,
  onLogout,
  user,
}) => {
  const [upscaleMode, setUpscaleMode] = useState<'cpu' | 'gpu'>('cpu');

  // Fetch current mode on mount
  useEffect(() => {
    fetchCurrentMode();
  }, []);

  const fetchCurrentMode = async () => {
    try {
      const response = await fetch(`${API_URL}/app/config`);
      if (response.ok) {
        const data = await response.json();
        setUpscaleMode(data?.processing?.upscale_mode === 'gpu' ? 'gpu' : 'cpu');
      }
    } catch {
      // Keep the default; the page only displays the mode
    }
  };

  return (
    <div className="settings-root" style={{ display: 'flex', flexDirection: 'column', height: '100vh', backgroundColor: 'white' }}>
      <style>{`
        @media (max-width: 640px) {
          .settings-root { height: auto !important; min-height: 100vh; overflow-x: hidden; }
          .settings-body { padding: 16px 12px !important; overflow-y: visible !important; box-sizing: border-box; }
          .settings-body * { min-width: 0; max-width: 100%; }
          .settings-body > div { padding: 16px !important; }
          .settings-body [data-testid^="mode-"] { padding: 12px !important; }
        }
      `}</style>
      <Header
        currentPage="Settings"
        onSignIn={() => onNavigate('signin')}
        isAuthenticated={isAuthenticated}
        user={user}
        onLogout={onLogout}
        onNavigate={onNavigate}
      />

      <div
        className="settings-body"
        style={{
          flex: 1,
          display: 'flex',
          flexDirection: 'column',
          padding: theme.spacing.xxxl,
          maxWidth: '900px',
          margin: '0 auto',
          width: '100%',
          overflowY: 'auto',
        }}
      >
        <h1 style={{ marginBottom: theme.spacing.lg, fontSize: '28px', fontWeight: 600 }}>
          ⚙️ Settings
        </h1>

        {isAuthenticated && <AccountSecurity user={user} />}

        {/* Upscale Mode Selection */}
        <div
          style={{
            border: `1px solid ${theme.colors.border}`,
            borderRadius: theme.borderRadius,
            padding: theme.spacing.xxxl,
            marginBottom: theme.spacing.xxxl,
          }}
        >
          <h2
            style={{
              marginBottom: theme.spacing.md,
              fontSize: '18px',
              fontWeight: 600,
              display: 'flex',
              alignItems: 'center',
              gap: theme.spacing.md,
            }}
          >
            🎮 Processing Mode
          </h2>

          <p
            style={{
              color: theme.colors.textMuted,
              marginBottom: theme.spacing.lg,
              fontSize: '14px',
            }}
          >
            The processing mode is set by the server (the UPSCALE_MODE setting). It is shown here for information and cannot be changed from this page.
          </p>

          {/* Mode Toggle */}
          <div
            style={{
              display: 'flex',
              gap: theme.spacing.lg,
              marginBottom: theme.spacing.xxxl,
            }}
          >
            {/* CPU Option */}
            <div
              data-testid="mode-cpu"
              style={{
                flex: 1,
                border: `2px solid ${upscaleMode === 'cpu' ? theme.colors.primary : theme.colors.border}`,
                borderRadius: theme.borderRadius,
                padding: theme.spacing.lg,
                cursor: 'default',
                backgroundColor: upscaleMode === 'cpu' ? '#f0f7ff' : 'white',
                transition: 'all 0.2s',
              }}
            >
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: theme.spacing.md,
                  marginBottom: theme.spacing.md,
                }}
              >
                <div style={{ fontSize: '20px' }}>🖥️</div>
                <div style={{ fontWeight: 600, fontSize: '16px' }}>CPU Mode</div>
                {upscaleMode === 'cpu' && (
                  <div
                    style={{
                      marginLeft: 'auto',
                      backgroundColor: theme.colors.primary,
                      color: 'white',
                      padding: `4px ${theme.spacing.sm}`,
                      borderRadius: theme.borderRadius,
                      fontSize: '12px',
                      fontWeight: 600,
                    }}
                  >
                    Active
                  </div>
                )}
              </div>
              <div style={{ fontSize: '12px', color: theme.colors.textMuted }}>
                <div>💰 Low cost</div>
                <div>⏱️ 60-120 sec per job</div>
                <div>✅ Good quality</div>
              </div>
            </div>

            {/* GPU Option */}
            <div
              data-testid="mode-gpu"
              style={{
                flex: 1,
                border: `2px solid ${upscaleMode === 'gpu' ? theme.colors.primary : theme.colors.border}`,
                borderRadius: theme.borderRadius,
                padding: theme.spacing.lg,
                cursor: 'default',
                backgroundColor: upscaleMode === 'gpu' ? '#f0f7ff' : 'white',
                transition: 'all 0.2s',
              }}
            >
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: theme.spacing.md,
                  marginBottom: theme.spacing.md,
                }}
              >
                <div style={{ fontSize: '20px' }}>⚡</div>
                <div style={{ fontWeight: 600, fontSize: '16px' }}>GPU Mode</div>
                {upscaleMode === 'gpu' && (
                  <div
                    style={{
                      marginLeft: 'auto',
                      backgroundColor: theme.colors.primary,
                      color: 'white',
                      padding: `4px ${theme.spacing.sm}`,
                      borderRadius: theme.borderRadius,
                      fontSize: '12px',
                      fontWeight: 600,
                    }}
                  >
                    Active
                  </div>
                )}
              </div>
              <div style={{ fontSize: '12px', color: theme.colors.textMuted }}>
                <div>💸 Higher cost</div>
                <div>⚡ 1-2 sec per job</div>
                <div>⭐ Excellent quality</div>
              </div>
            </div>
          </div>

          {/* Info Box */}
          <div
            style={{
              backgroundColor: '#f9fafb',
              border: `1px solid ${theme.colors.border}`,
              borderRadius: theme.borderRadius,
              padding: theme.spacing.lg,
              fontSize: '13px',
            }}
          >
            <div style={{ marginBottom: theme.spacing.sm }}>
              <strong>Current Mode:</strong> {upscaleMode === 'cpu' ? '🖥️ CPU (Cost-effective)' : '⚡ GPU (Fast)'}
            </div>
            <div style={{ marginBottom: theme.spacing.sm }}>
              <strong>Recommendation:</strong> CPU mode keeps costs low; GPU mode is faster. Ask the server administrator to change UPSCALE_MODE to switch.
            </div>
            <div style={{ color: theme.colors.textMuted, fontSize: '12px' }}>
              💡 The mode applies to every job the server runs.
            </div>
          </div>
        </div>

        {/* Performance Comparison */}
        <div
          style={{
            border: `1px solid ${theme.colors.border}`,
            borderRadius: theme.borderRadius,
            padding: theme.spacing.xxxl,
            marginBottom: theme.spacing.xxxl,
          }}
        >
          <h2
            style={{
              marginBottom: theme.spacing.md,
              fontSize: '18px',
              fontWeight: 600,
            }}
          >
            📊 Performance Comparison
          </h2>

          <div
            style={{
              overflowX: 'auto',
            }}
          >
            <table
              style={{
                width: '100%',
                borderCollapse: 'collapse',
                fontSize: '13px',
              }}
            >
              <thead>
                <tr style={{ borderBottom: `1px solid ${theme.colors.border}` }}>
                  <th style={{ textAlign: 'left', padding: theme.spacing.md, fontWeight: 600 }}>Metric</th>
                  <th style={{ textAlign: 'left', padding: theme.spacing.md, fontWeight: 600 }}>CPU Mode</th>
                  <th style={{ textAlign: 'left', padding: theme.spacing.md, fontWeight: 600 }}>GPU Mode</th>
                </tr>
              </thead>
              <tbody>
                <tr style={{ borderBottom: `1px solid ${theme.colors.border}` }}>
                  <td style={{ padding: theme.spacing.md }}>Image 4× upscale</td>
                  <td style={{ padding: theme.spacing.md }}>2-5 seconds</td>
                  <td style={{ padding: theme.spacing.md }}>1-2 seconds</td>
                </tr>
                <tr style={{ borderBottom: `1px solid ${theme.colors.border}` }}>
                  <td style={{ padding: theme.spacing.md }}>Video 4× upscale</td>
                  <td style={{ padding: theme.spacing.md }}>60-120 seconds</td>
                  <td style={{ padding: theme.spacing.md }}>15-30 seconds</td>
                </tr>
                <tr style={{ borderBottom: `1px solid ${theme.colors.border}` }}>
                  <td style={{ padding: theme.spacing.md }}>Algorithm</td>
                  <td style={{ padding: theme.spacing.md }}>Bilinear/Lanczos</td>
                  <td style={{ padding: theme.spacing.md }}>Real-ESRGAN AI</td>
                </tr>
                <tr style={{ borderBottom: `1px solid ${theme.colors.border}` }}>
                  <td style={{ padding: theme.spacing.md }}>Quality</td>
                  <td style={{ padding: theme.spacing.md }}>Good</td>
                  <td style={{ padding: theme.spacing.md }}>Excellent</td>
                </tr>
                <tr>
                  <td style={{ padding: theme.spacing.md }}>Cost/Month</td>
                  <td style={{ padding: theme.spacing.md }}>~$60</td>
                  <td style={{ padding: theme.spacing.md }}>$200-500</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        {/* Back Button */}
        <Button
          variant="secondary"
          onClick={() => onNavigate('home')}
          style={{ marginTop: 'auto', maxWidth: '200px' }}
        >
          ← Back to Home
        </Button>
      </div>
    </div>
  );
};
