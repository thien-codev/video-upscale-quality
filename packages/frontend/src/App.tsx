import React, { useState } from 'react';
import { Home } from './pages/Home';
import { Uploading } from './pages/Uploading';
import { Uploaded } from './pages/Uploaded';
import { Processing } from './pages/Processing';
import { Results } from './pages/Results';
import { SignIn } from './pages/SignIn';
import { Pricing } from './pages/Pricing';
import { Examples } from './pages/Examples';
import { theme, globalStyles } from './theme';
import { jobsAPI, Job } from './services/api';

interface AppState {
  currentPage: string;
  isAuthenticated: boolean;
  currentJob: Job | null;
  uploadedFile: File | null;
  originalImageUrl: string | null;
  jobSettings: {
    scale: string;
    denoise: number;
    sharpening: number;
    faceEnhance: boolean;
    format: string;
    mediaType: string;
  };
}

function App() {
  const [state, setState] = useState<AppState>({
    currentPage: 'home',
    isAuthenticated: !!localStorage.getItem('token'),
    currentJob: null,
    uploadedFile: null,
    originalImageUrl: null,
    jobSettings: {
      scale: '4x',
      denoise: 40,
      sharpening: 30,
      faceEnhance: true,
      format: 'PNG',
      mediaType: 'Image',
    },
  });

  const navigate = (page: string) => {
    setState((prev) => ({ ...prev, currentPage: page }));
  };

  const handleUpload = (file: File) => {
    // Allow upload without login - only require login when processing
    const imageUrl = URL.createObjectURL(file);
    setState((prev) => ({ ...prev, uploadedFile: file, originalImageUrl: imageUrl, currentPage: 'uploading' }));
  };

  const handleUploadComplete = () => {
    navigate('uploaded');
  };

  const handleStartProcessing = async () => {
    if (!state.uploadedFile) return;

    // Require login to process
    if (!state.isAuthenticated) {
      navigate('signin');
      return;
    }

    try {
      navigate('processing');

      const jobResponse = await jobsAPI.createJob(
        state.uploadedFile,
        state.jobSettings.scale,
        state.jobSettings.denoise,
        state.jobSettings.sharpening,
        state.jobSettings.faceEnhance,
        state.jobSettings.format
      );

      // Poll for job completion
      const completedJob = await jobsAPI.pollJobStatus(jobResponse.id);
      setState((prev) => ({ ...prev, currentJob: completedJob, originalImageUrl: state.originalImageUrl }));
      navigate('results');
    } catch (error) {
      console.error('Processing error:', error);
      alert('Error processing file: ' + (error instanceof Error ? error.message : 'Unknown error'));
      navigate('uploaded');
    }
  };

  const handleLogin = () => {
    setState((prev) => ({ ...prev, isAuthenticated: true, currentPage: 'home' }));
  };

  const handleLogout = () => {
    localStorage.removeItem('token');
    setState((prev) => ({ ...prev, isAuthenticated: false, currentPage: 'signin', currentJob: null }));
  };

  const handleUpdateSettings = (settings: Partial<AppState['jobSettings']>) => {
    setState((prev) => ({
      ...prev,
      jobSettings: { ...prev.jobSettings, ...settings },
    }));
  };

  const renderPage = () => {
    switch (state.currentPage) {
      case 'home':
        return <Home onNavigate={navigate} onUpload={handleUpload} isAuthenticated={state.isAuthenticated} />;
      case 'uploading':
        return (
          <Uploading
            uploadedFile={state.uploadedFile}
            onUploadComplete={handleUploadComplete}
            isAuthenticated={state.isAuthenticated}
            onNavigate={navigate}
            onSignIn={() => navigate('signin')}
          />
        );
      case 'uploaded':
        return (
          <Uploaded
            onNavigate={navigate}
            uploadedFile={state.uploadedFile}
            settings={state.jobSettings}
            onSettingsChange={handleUpdateSettings}
            onEnhance={handleStartProcessing}
          />
        );
      case 'processing':
        return <Processing onNavigate={navigate} currentJob={state.currentJob} />;
      case 'results':
        return <Results onNavigate={navigate} currentJob={state.currentJob} originalImageUrl={state.originalImageUrl} onLogout={handleLogout} />;
      case 'signin':
        return <SignIn onNavigate={navigate} onLogin={handleLogin} />;
      case 'pricing':
        return <Pricing onNavigate={navigate} isAuthenticated={state.isAuthenticated} />;
      case 'examples':
        return <Examples onNavigate={navigate} isAuthenticated={state.isAuthenticated} />;
      default:
        return <Home onNavigate={navigate} onUpload={handleUpload} isAuthenticated={state.isAuthenticated} />;
    }
  };

  return (
    <>
      <style>{globalStyles}</style>
      <style>
        {`
          html, body {
            margin: 0;
            padding: 0;
          }
          body {
            font-family: ${theme.fonts.barlow};
            background: ${theme.colors.background};
          }
        `}
      </style>
      {renderPage()}
    </>
  );
}

export default App;
