import React, { useState, useEffect } from 'react';
import { Header, Button } from '../components';
import { theme } from '../theme';
import toast from 'react-hot-toast';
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
  const [isLoading, setIsLoading] = useState(false);

  // Fetch current mode on mount
  useEffect(() => {
    fetchCurrentMode();
  }, []);

  const fetchCurrentMode = async () => {
    try {
      const response = await fetch(`${API_URL}/jobs/settings/upscale-mode`, {
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('token')}`,
        },
      });
      if (response.ok) {
        const data = await response.json();
        setUpscaleMode(data.mode || 'cpu');
      }
    } catch (error) {
      console.log('Could not fetch mode (endpoint may not exist yet)');
    }
  };

  const handleModeChange = async (newMode: 'cpu' | 'gpu') => {
    if (newMode === upscaleMode) {
      return; // Already in this mode
    }

    setIsLoading(true);
    console.log('🔄 Changing mode to:', newMode);

    try {
      const response = await fetch(`${API_URL}/jobs/settings/upscale-mode`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ mode: newMode }),
      });

      console.log('📡 Response status:', response.status);
      const data = await response.json();
      console.log('📡 Response data:', data);

      if (response.ok) {
        setUpscaleMode(newMode);
        toast.success(`✅ Switched to ${newMode.toUpperCase()} mode`);
        console.log('✅ Mode changed successfully');
      } else {
        const errorMsg = data?.error?.message || data?.detail || 'Failed to change mode';
        toast.error(errorMsg);
        console.error('❌ Error response:', data);
      }
    } catch (error) {
      console.error('❌ Error changing mode:', error);
      toast.error('Error: Could not connect to backend');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', backgroundColor: 'white' }}>
      <Header
        currentPage="Settings"
        onSignIn={() => onNavigate('signin')}
        isAuthenticated={isAuthenticated}
        user={user}
        onLogout={onLogout}
        onNavigate={onNavigate}
      />

      <div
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
            Choose between cost-effective CPU processing or fast GPU acceleration.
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
              onClick={() => !isLoading && handleModeChange('cpu')}
              style={{
                flex: 1,
                border: `2px solid ${upscaleMode === 'cpu' ? theme.colors.primary : theme.colors.border}`,
                borderRadius: theme.borderRadius,
                padding: theme.spacing.lg,
                cursor: isLoading ? 'not-allowed' : 'pointer',
                backgroundColor: upscaleMode === 'cpu' ? '#f0f7ff' : 'white',
                transition: 'all 0.2s',
                opacity: isLoading ? 0.6 : 1,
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
              onClick={() => !isLoading && handleModeChange('gpu')}
              style={{
                flex: 1,
                border: `2px solid ${upscaleMode === 'gpu' ? theme.colors.primary : theme.colors.border}`,
                borderRadius: theme.borderRadius,
                padding: theme.spacing.lg,
                cursor: isLoading ? 'not-allowed' : 'pointer',
                backgroundColor: upscaleMode === 'gpu' ? '#f0f7ff' : 'white',
                transition: 'all 0.2s',
                opacity: isLoading ? 0.6 : 1,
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
              <strong>Recommendation:</strong> Start with CPU mode to reduce costs. Switch to GPU as usage grows.
            </div>
            <div style={{ color: theme.colors.textMuted, fontSize: '12px' }}>
              💡 This setting affects all new upscaling jobs. Already running jobs will continue on their original mode.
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
