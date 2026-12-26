import { useState, useEffect } from 'react';
import { Home } from './pages/Home';
import { Uploading } from './pages/Uploading';
import { Uploaded } from './pages/Uploaded';
import { Processing } from './pages/Processing';
import { Results } from './pages/Results';
import { SignIn } from './pages/SignIn';
import { Pricing } from './pages/Pricing';
import { Examples } from './pages/Examples';
import { Settings } from './pages/Settings';
import { Admin } from './pages/Admin';
import { History } from './pages/History';
import { theme, globalStyles } from './theme';
import { authAPI, jobsAPI, Job, HttpError, setTokenExpiredHandler } from './services/api';
import { consumeOAuthFragment } from './oauthFragment';
import toast, { Toaster } from 'react-hot-toast';
import { classifyFile, UNSUPPORTED_FILE_MESSAGE } from './fileTypes';

interface UploadedFileData {
  file: File;
  url: string;
  mediaType: string;
}

interface User {
  id: string;
  email: string;
  username: string;
  profile_picture_url?: string | null;
  is_admin?: boolean;
  email_verified?: boolean;
  auth_provider?: string;
}

interface AppState {
  currentPage: string;
  isAuthenticated: boolean;
  user: User | null;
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

const oauthResult = consumeOAuthFragment();

// Stripe Checkout returns to #billing=success&session_id=... or #billing=cancelled
const consumeBillingFragment = (): string | null => {
  const params = new URLSearchParams(window.location.hash.replace(/^#/, ''));
  const result = params.get('billing');
  if (!result) return null;
  window.history.replaceState(null, '', window.location.pathname + window.location.search);
  return result;
};

const billingResult = consumeBillingFragment();

// Links from account emails: #reset_token=... (password reset) and #verify_token=... (confirm email)
const consumeAccountFragment = (): { resetToken: string | null; verifyToken: string | null } => {
  const params = new URLSearchParams(window.location.hash.replace(/^#/, ''));
  const resetToken = params.get('reset_token');
  const verifyToken = params.get('verify_token');
  if (resetToken || verifyToken) {
    window.history.replaceState(null, '', window.location.pathname + window.location.search);
  }
  return { resetToken, verifyToken };
};

const accountLink = consumeAccountFragment();

function App() {
  const [authError] = useState<string | null>(oauthResult.error);
  // Page to return to after signing in (e.g. the upload page)
  const [returnPage, setReturnPage] = useState<string | null>(null);
  // Inline message on the upload page (plan limit, login needed) instead of an error modal
  const [exportNotice, setExportNotice] = useState<string | null>(null);
  const [state, setState] = useState<AppState>({
    currentPage: oauthResult.error || accountLink.resetToken ? 'signin' : billingResult ? 'pricing' : 'home',
    isAuthenticated: !!localStorage.getItem('token'),
    user: null,
    currentJob: null,
    uploadedFiles: [],
    selectedFileIndex: -1,
    originalImageUrl: null,
    jobSettings: {
      scale: '4x',
      denoise: 40,
      sharpening: 30,
      faceEnhance: false, // hidden and not charged until implemented (issue #9)
      format: 'PNG',
    },
  });

  useEffect(() => {
    setTokenExpiredHandler(() => {
      setState((prev) => ({
        ...prev,
        isAuthenticated: false,
        user: null,
        currentPage: 'signin',
        currentJob: null,
      }));
    });
  }, []);

  useEffect(() => {
    if (!accountLink.verifyToken) return;
    const token = accountLink.verifyToken;
    accountLink.verifyToken = null;
    authAPI.verifyEmail(token)
      .then((message) => {
        toast.success(message);
        setState((prev) => ({ ...prev, user: prev.user ? { ...prev.user, email_verified: true } : prev.user }));
      })
      .catch((e) => toast.error(e instanceof Error ? e.message : 'Could not confirm the email'));
  }, []);

  useEffect(() => {
    if (state.isAuthenticated && !state.user) {
      jobsAPI.getCurrentUser()
        .then((user) => {
          setState((prev) => ({ ...prev, user }));
        })
        .catch((error) => {
          console.error('Failed to fetch user profile:', error);
        });
    }
  }, [state.isAuthenticated]);

  const navigate = (page: string) => {
    // Remember the upload page so that signing in brings the user back to it
    if (page === 'signin' && state.currentPage === 'uploaded') setReturnPage('uploaded');
    setState((prev) => ({ ...prev, currentPage: page }));
  };

  const handleUpload = (file: File, addMore: boolean = false) => {
    // Allow upload without login - only require login when processing
    const mediaType = classifyFile(file);
    if (!mediaType) {
      toast.error(UNSUPPORTED_FILE_MESSAGE, { duration: 5000 });
      return;
    }
    const fileUrl = URL.createObjectURL(file);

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
      setReturnPage('uploaded');
      navigate('signin');
      return;
    }
    setExportNotice(null);

    // Several files: one batch request, one job per file; follow them in History
    if (state.uploadedFiles.length > 1) {
      try {
        const batch = await jobsAPI.createBatch(
          state.uploadedFiles.map((f) => f.file),
          state.jobSettings.scale,
          state.jobSettings.denoise,
          state.jobSettings.sharpening,
          state.jobSettings.faceEnhance,
          state.jobSettings.format
        );
        toast.success(`${batch.count} jobs started`);
        navigate('history');
      } catch (error) {
        console.error('Batch error:', error);
        alert('Error processing files: ' + (error instanceof Error ? error.message : 'Unknown error'));
      }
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
      // A failed job stays on the Processing page, which shows the error and a Retry button
      navigate({ completed: 'results', cancelled: 'history' }[completedJob.status as string] ?? 'processing');
    } catch (error) {
      console.error('Processing error:', error);
      const message = error instanceof Error ? error.message : 'Unknown error';
      if (error instanceof HttpError && (error.status === 401 || error.status === 403 || error.status === 402)) {
        // Plan limit, sign-in needed or no credits: stay on the upload page with a short inline message
        if (error.status === 401) setReturnPage('uploaded');
        setExportNotice(error.status === 401 ? `${message}. Sign in to continue.` : message);
        navigate('uploaded');
      } else {
        toast.error('Could not process the file: ' + message);
        navigate('uploaded');
      }
    }
  };

  const handleLogin = () => {
    const target = returnPage && state.uploadedFiles.length > 0 ? returnPage : 'home';
    setReturnPage(null);
    setState((prev) => ({ ...prev, isAuthenticated: true, currentPage: target }));
  };

  const handleLogout = () => {
    void authAPI.logout();
    setState((prev) => ({ ...prev, isAuthenticated: false, user: null, currentPage: 'signin', currentJob: null }));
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
        return <Home onNavigate={navigate} onUpload={handleUpload} isAuthenticated={state.isAuthenticated} user={state.user} onLogout={handleLogout} />;
      case 'uploading':
        return (
          <Uploading
            uploadedFile={state.uploadedFiles[state.selectedFileIndex]?.file || null}
            onUploadComplete={handleUploadComplete}
            isAuthenticated={state.isAuthenticated}
            onNavigate={navigate}
            onSignIn={() => navigate('signin')}
            user={state.user}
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
            user={state.user}
            notice={exportNotice}
            onDismissNotice={() => setExportNotice(null)}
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
            user={state.user}
          />
        );
      case 'results':
        return <Results onNavigate={navigate} currentJob={state.currentJob} originalImageUrl={state.originalImageUrl} onLogout={handleLogout} user={state.user} />;
      case 'signin':
        return <SignIn onNavigate={navigate} onLogin={handleLogin} initialError={authError} resetToken={accountLink.resetToken} />;
      case 'pricing':
        return <Pricing onNavigate={navigate} isAuthenticated={state.isAuthenticated} user={state.user} onLogout={handleLogout} billingResult={billingResult} />;
      case 'examples':
        return <Examples onNavigate={navigate} isAuthenticated={state.isAuthenticated} user={state.user} onLogout={handleLogout} />;
      case 'history':
        return (
          <History
            onNavigate={navigate}
            isAuthenticated={state.isAuthenticated}
            user={state.user}
            onLogout={handleLogout}
            onOpenJob={(job) => setState((prev) => ({ ...prev, currentJob: job, originalImageUrl: null, currentPage: 'results' }))}
          />
        );
      case 'admin':
        return <Admin onNavigate={navigate} isAuthenticated={state.isAuthenticated} user={state.user} onLogout={handleLogout} />;
      case 'settings':
        return <Settings onNavigate={navigate} isAuthenticated={state.isAuthenticated} onLogout={handleLogout} user={state.user} />;
      default:
        return <Home onNavigate={navigate} onUpload={handleUpload} isAuthenticated={state.isAuthenticated} user={state.user} />;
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
      <Toaster position="top-center" />
      {renderPage()}
    </>
  );
}

export default App;
