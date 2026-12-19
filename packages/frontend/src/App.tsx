import React, { useState, useEffect } from 'react';
import { Home } from './pages/Home';
import { Uploading } from './pages/Uploading';
import { Uploaded } from './pages/Uploaded';
import { Processing } from './pages/Processing';
import { Results } from './pages/Results';
import { SignIn } from './pages/SignIn';
import { Pricing } from './pages/Pricing';
import { Examples } from './pages/Examples';
import { Settings } from './pages/Settings';
import { theme, globalStyles } from './theme';
import { jobsAPI, Job, setTokenExpiredHandler } from './services/api';

interface UploadedFileData {
  file: File;
  url: string;
  mediaType: string;
}

interface AppState {
  currentPage: string;
  isAuthenticated: boolean;
  currentJob: Job | null;
  uploadedFiles: UploadedFileData[];
  selectedFileIndex: number;
  originalImageUrl: string | null;
  jobSettings: {
    scale: string;
    denoise: number;
    sharpening: number;
    faceEnhance: boolean;
    format: string;
  };
}

// Google sign-in returns to the frontend with the result in the URL fragment:
// #access_token=...&expires_in=... on success, #auth_error=... on failure.
// Read it once at load, store the token, and remove it from the address bar.
const consumeOAuthFragment = (): { error: string | null; signedIn: boolean } => {
  const hash = window.location.hash.replace(/^#/, '');
  if (!hash) return { error: null, signedIn: false };
  const params = new URLSearchParams(hash);
  const token = params.get('access_token');
  const error = params.get('auth_error');
  if (!token && !error) return { error: null, signedIn: false };
  window.history.replaceState(null, '', window.location.pathname + window.location.search);
  if (token) {
    localStorage.setItem('token', token);
    return { error: null, signedIn: true };
  }
  return { error, signedIn: false };
};

const oauthResult = consumeOAuthFragment();

function App() {
  const [authError] = useState<string | null>(oauthResult.error);
  const [state, setState] = useState<AppState>({
    currentPage: oauthResult.error ? 'signin' : 'home',
    isAuthenticated: !!localStorage.getItem('token'),
    currentJob: null,
    uploadedFiles: [],
    selectedFileIndex: -1,
    originalImageUrl: null,
    jobSettings: {
      scale: '4x',
      denoise: 40,
      sharpening: 30,
      faceEnhance: true,
      format: 'PNG',
    },
  });

  useEffect(() => {
    setTokenExpiredHandler(() => {
      setState((prev) => ({
        ...prev,
        isAuthenticated: false,
        currentPage: 'signin',
        currentJob: null,
      }));
    });
  }, []);

  const navigate = (page: string) => {
    setState((prev) => ({ ...prev, currentPage: page }));
  };

  const handleUpload = (file: File, addMore: boolean = false) => {
    // Allow upload without login - only require login when processing
    const fileUrl = URL.createObjectURL(file);
    const mediaType = file.type.startsWith('video/') ? 'Video' : 'Image';

    if (addMore) {
      // Adding more files - append to list
      setState((prev) => ({
        ...prev,
        uploadedFiles: [...prev.uploadedFiles, { file, url: fileUrl, mediaType }],
        selectedFileIndex: prev.uploadedFiles.length,
        originalImageUrl: fileUrl,
        currentPage: 'uploaded',
      }));
    } else {
      // First upload - create new list
      setState((prev) => ({
        ...prev,
        uploadedFiles: [{ file, url: fileUrl, mediaType }],
        selectedFileIndex: 0,
        originalImageUrl: fileUrl,
        currentPage: 'uploading',
      }));
    }
  };

  const handleUploadComplete = () => {
    navigate('uploaded');
  };

  const handleStartProcessing = async () => {
    if (state.selectedFileIndex < 0 || !state.uploadedFiles[state.selectedFileIndex]) return;

    // Check scale - require login only for 4x/8x (Pro features)
    const scaleNum = parseInt(state.jobSettings.scale) || 4;
    console.log(`🔍 DEBUG: handleStartProcessing - jobSettings.scale='${state.jobSettings.scale}', scaleNum=${scaleNum}`);
    if (!state.isAuthenticated && scaleNum >= 4) {
      navigate('signin');
      return;
    }

    try {
      const selectedFile = state.uploadedFiles[state.selectedFileIndex];

      // Create the job
      const jobResponse = await jobsAPI.createJob(
        selectedFile.file,
        state.jobSettings.scale,
        state.jobSettings.denoise,
        state.jobSettings.sharpening,
        state.jobSettings.faceEnhance,
        state.jobSettings.format
      );

      // Set the initial job and navigate to processing page
      setState((prev) => ({
        ...prev,
        currentJob: jobResponse as any,
        originalImageUrl: selectedFile.url
      }));

      // Navigate to processing page with the job info
      navigate('processing');

      // Poll for job completion in background
      const completedJob = await jobsAPI.pollJobStatus(jobResponse.id);
      setState((prev) => ({ ...prev, currentJob: completedJob }));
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
            uploadedFile={state.uploadedFiles[state.selectedFileIndex]?.file || null}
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
            uploadedFiles={state.uploadedFiles}
            selectedFileIndex={state.selectedFileIndex}
            onSelectFile={(index) => {
              const selectedFile = state.uploadedFiles[index];
              const isVideo = selectedFile?.mediaType === 'Video';
              const newFormat = isVideo ? 'MP4' : 'PNG';
              setState((prev) => ({
                ...prev,
                selectedFileIndex: index,
                originalImageUrl: prev.uploadedFiles[index]?.url || null,
                jobSettings: { ...prev.jobSettings, format: newFormat },
              }));
            }}
            onAddMore={(file) => handleUpload(file, true)}
            settings={state.jobSettings}
            onSettingsChange={handleUpdateSettings}
            onEnhance={handleStartProcessing}
            isAuthenticated={state.isAuthenticated}
            onLogout={handleLogout}
          />
        );
      case 'processing':
        return (
          <Processing
            onNavigate={navigate}
            currentJob={state.currentJob}
            onJobUpdate={(updatedJob) => {
              setState((prev) => ({ ...prev, currentJob: updatedJob }));
            }}
          />
        );
      case 'results':
        return <Results onNavigate={navigate} currentJob={state.currentJob} originalImageUrl={state.originalImageUrl} onLogout={handleLogout} />;
      case 'signin':
        return <SignIn onNavigate={navigate} onLogin={handleLogin} initialError={authError} />;
      case 'pricing':
        return <Pricing onNavigate={navigate} isAuthenticated={state.isAuthenticated} />;
      case 'examples':
        return <Examples onNavigate={navigate} isAuthenticated={state.isAuthenticated} />;
      case 'settings':
        return <Settings onNavigate={navigate} isAuthenticated={state.isAuthenticated} onLogout={handleLogout} />;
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
