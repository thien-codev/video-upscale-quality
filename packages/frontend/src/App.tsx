import { useState, useEffect, useRef, useCallback } from 'react';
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
import { Header, Button } from './components';
import { parseRoute, buildHash, pathToHashUrl, MISSING_JOB_MESSAGE } from './routing';
import { createSubmissionKeys, fingerprintOf } from './idempotency';
import { normalizeScale, defaultFormat } from './scales';
import { authAPI, jobsAPI, Job, HttpError, setTokenExpiredHandler } from './services/api';
import { consumeOAuthFragment } from './oauthFragment';
import toast, { Toaster } from 'react-hot-toast';
import { classifyFile, UNSUPPORTED_FILE_MESSAGE, EMPTY_FILE_MESSAGE } from './fileTypes';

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
  routeJobId: string | null;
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

// /history and /results/<id> open the same page as #/history and #/results/<id>
const cleanUrl = pathToHashUrl(window.location.pathname, window.location.search, window.location.hash);
if (cleanUrl) window.history.replaceState(null, '', cleanUrl);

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

// Page from the address bar (#/history, #/results/<id>, ...); the upload page needs files, so reload goes home
const initialRoute = parseRoute(window.location.hash);
if (initialRoute.page === 'uploaded') initialRoute.page = 'home';

const defaultSettings = {
  scale: '4x',
  denoise: 40,
  sharpening: 30,
  faceEnhance: false, // hidden and not charged until implemented (issue #9)
  format: 'PNG',
};

const JOB_PAGES = ['results', 'processing'];

function App() {
  const [authError] = useState<string | null>(oauthResult.error);
  // Page to return to after signing in (e.g. the upload page)
  const [returnPage, setReturnPage] = useState<string | null>(null);
  // Inline message on the upload page (plan limit, login needed) instead of an error modal
  const [exportNotice, setExportNotice] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  // State of loading a job that was opened from the address bar (#/results/<id>)
  const [jobLoad, setJobLoad] = useState<{ state: 'loading' | 'error'; message?: string } | null>(null);
  const initialPage = oauthResult.error || accountLink.resetToken ? 'signin' : billingResult ? 'pricing' : initialRoute.page;
  const [state, setState] = useState<AppState>({
    currentPage: initialPage,
    routeJobId: JOB_PAGES.includes(initialPage) ? initialRoute.jobId : null,
    isAuthenticated: !!localStorage.getItem('token'),
    user: null,
    currentJob: null,
    uploadedFiles: [],
    selectedFileIndex: -1,
    originalImageUrl: null,
    jobSettings: { ...defaultSettings },
  });

  const stateRef = useRef(state);
  stateRef.current = state;
  const submittingRef = useRef(false);
  // Bumped on sign-out: work that started before it must not touch the page afterwards
  const epochRef = useRef(0);
  const submissionKeys = useRef(createSubmissionKeys()).current;

  const revokeUrls = (files: UploadedFileData[]) => files.forEach((f) => URL.revokeObjectURL(f.url));

  useEffect(() => () => revokeUrls(stateRef.current.uploadedFiles), []);

  // Keep the address bar in step with the page
  const writeHash = (page: string, jobId: string | null, replace = false) => {
    const hash = buildHash(page, jobId);
    if (window.location.hash === hash) return;
    if (replace) window.history.replaceState(null, '', hash);
    else window.history.pushState(null, '', hash);
  };

  useEffect(() => {
    writeHash(stateRef.current.currentPage, stateRef.current.routeJobId, true);
  }, []);

  // Back/Forward and edited addresses
  useEffect(() => {
    const onRoute = () => {
      const route = parseRoute(window.location.hash);
      const cur = stateRef.current;
      let page = route.page;
      if (page === 'uploaded' && cur.uploadedFiles.length === 0) {
        page = 'home';
        window.history.replaceState(null, '', buildHash('home', null));
      }
      const jobId = JOB_PAGES.includes(page) ? route.jobId : null;
      if (page === cur.currentPage && jobId === cur.routeJobId) return;
      setState((prev) => ({ ...prev, currentPage: page, routeJobId: jobId }));
    };
    window.addEventListener('popstate', onRoute);
    window.addEventListener('hashchange', onRoute);
    return () => {
      window.removeEventListener('popstate', onRoute);
      window.removeEventListener('hashchange', onRoute);
    };
  }, []);

  // Forget everything that belongs to the signed-in user (files, job, previews, guest job tokens)
  const clearUserData = () => {
    epochRef.current += 1;
    submittingRef.current = false;
    submissionKeys.reset();
    revokeUrls(stateRef.current.uploadedFiles);
    sessionStorage.removeItem('guestJobTokens');
    setIsSubmitting(false);
    setJobLoad(null);
    setReturnPage(null);
    setExportNotice(null);
    setState((prev) => ({
      ...prev,
      currentPage: 'home',
      routeJobId: null,
      isAuthenticated: false,
      user: null,
      currentJob: null,
      uploadedFiles: [],
      selectedFileIndex: -1,
      originalImageUrl: null,
      jobSettings: { ...defaultSettings },
    }));
    writeHash('home', null);
  };

  useEffect(() => {
    setTokenExpiredHandler(() => {
      epochRef.current += 1;
      setState((prev) => ({
        ...prev,
        isAuthenticated: false,
        user: null,
        currentPage: 'signin',
        routeJobId: null,
        currentJob: null,
      }));
      writeHash('signin', null);
    });
  }, []);

  // Another tab signed out (token removed) or signed in
  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key !== null && e.key !== 'token') return;
      const hasToken = !!localStorage.getItem('token');
      if (!hasToken && stateRef.current.isAuthenticated) clearUserData();
      else if (hasToken && !stateRef.current.isAuthenticated) setState((prev) => ({ ...prev, isAuthenticated: true }));
    };
    window.addEventListener('storage', onStorage);
    return () => window.removeEventListener('storage', onStorage);
    // eslint-disable-next-line react-hooks/exhaustive-deps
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
          if (!localStorage.getItem('token')) return; // signed out meanwhile
          setState((prev) => (prev.isAuthenticated ? { ...prev, user } : prev));
        })
        .catch((error) => {
          console.error('Failed to fetch user profile:', error);
        });
    }
  }, [state.isAuthenticated]);

  // Deep link: #/results/<id> or #/processing/<id> loads the job from the API
  useEffect(() => {
    const { currentPage, routeJobId, currentJob } = state;
    if (!JOB_PAGES.includes(currentPage)) {
      setJobLoad(null);
      return;
    }
    if (!routeJobId) {
      setJobLoad({ state: 'error', message: MISSING_JOB_MESSAGE });
      return;
    }
    if (currentJob?.id === routeJobId) {
      setJobLoad(null);
      return;
    }
    let cancelled = false;
    setJobLoad({ state: 'loading' });
    jobsAPI.getJob(routeJobId)
      .then((job) => {
        if (cancelled) return;
        setJobLoad(null);
        setState((prev) => ({ ...prev, currentJob: job, originalImageUrl: null }));
      })
      .catch((e) => {
        if (cancelled) return;
        const status = e instanceof HttpError ? e.status : 0;
        const message =
          status === 404 ? MISSING_JOB_MESSAGE
          : status === 401 || status === 403 ? 'Sign in with the account that created this job to see it.'
          : 'Could not load this job. Check your connection and try again.';
        setJobLoad({ state: 'error', message });
      });
    return () => {
      cancelled = true;
    };
  }, [state.currentPage, state.routeJobId, state.currentJob?.id, state.isAuthenticated]);

  // A finished job opened on the Processing route belongs on Results, a running one on Processing
  useEffect(() => {
    const { currentPage, currentJob, routeJobId } = state;
    if (!currentJob || currentJob.id !== routeJobId) return;
    if (currentPage === 'results' && ['pending', 'queued', 'processing'].includes(currentJob.status)) {
      setState((prev) => ({ ...prev, currentPage: 'processing' }));
      writeHash('processing', currentJob.id, true);
    }
  }, [state.currentPage, state.currentJob?.status, state.currentJob?.id, state.routeJobId]);

  const navigate = (page: string, jobId?: string | null) => {
    // Remember the upload page so that signing in brings the user back to it
    if (page === 'signin' && stateRef.current.currentPage === 'uploaded') setReturnPage('uploaded');
    const id = JOB_PAGES.includes(page) ? (jobId ?? stateRef.current.currentJob?.id ?? null) : null;
    writeHash(page, id);
    setState((prev) => ({ ...prev, currentPage: page, routeJobId: id }));
  };

  const handleUpload = (file: File, addMore: boolean = false) => {
    // Allow upload without login - only require login when processing
    const mediaType = classifyFile(file);
    if (!mediaType) {
      toast.error(UNSUPPORTED_FILE_MESSAGE, { duration: 5000 });
      return;
    }
    if (file.size === 0) {
      toast.error(EMPTY_FILE_MESSAGE, { duration: 5000 });
      return;
    }
    const fileUrl = URL.createObjectURL(file);
    const page = addMore ? 'uploaded' : 'uploading';
    writeHash(page, null);

    if (addMore) {
      // Adding more files - append to list
      setState((prev) => ({
        ...prev,
        uploadedFiles: [...prev.uploadedFiles, { file, url: fileUrl, mediaType }],
        selectedFileIndex: prev.uploadedFiles.length,
        originalImageUrl: fileUrl,
        currentPage: 'uploaded',
        routeJobId: null,
        jobSettings: { ...prev.jobSettings, scale: normalizeScale(prev.jobSettings.scale, mediaType), format: defaultFormat(mediaType) },
      }));
    } else {
      // First upload - create new list (previews of the old list are released)
      revokeUrls(stateRef.current.uploadedFiles);
      setState((prev) => ({
        ...prev,
        uploadedFiles: [{ file, url: fileUrl, mediaType }],
        selectedFileIndex: 0,
        originalImageUrl: fileUrl,
        currentPage: 'uploading',
        routeJobId: null,
        jobSettings: { ...prev.jobSettings, scale: normalizeScale(prev.jobSettings.scale, mediaType), format: defaultFormat(mediaType) },
      }));
    }
  };

  const handleUploadComplete = useCallback(() => {
    if (stateRef.current.currentPage !== 'uploading') return;
    writeHash('uploaded', null, true);
    setState((prev) => ({ ...prev, currentPage: 'uploaded', routeJobId: null }));
  }, []);

  const handleStartProcessing = async () => {
    if (state.selectedFileIndex < 0 || !state.uploadedFiles[state.selectedFileIndex]) return;
    if (submittingRef.current) return; // a click while the job is being created is ignored

    // Check scale - require login only for 4x/8x (Pro features)
    const scaleNum = parseInt(state.jobSettings.scale) || 4;
    if (!state.isAuthenticated && scaleNum >= 4) {
      setReturnPage('uploaded');
      navigate('signin');
      return;
    }
    setExportNotice(null);

    submittingRef.current = true;
    setIsSubmitting(true);
    const epoch = epochRef.current;
    const { jobSettings: js, uploadedFiles, selectedFileIndex } = state;
    // One key per submission; a retry of the same files and settings reuses it
    const idempotencyKey = submissionKeys.keyFor(fingerprintOf(uploadedFiles.map((f) => f.file), js));

    try {
      // Several files: one batch request, one job per file; follow them in History
      if (uploadedFiles.length > 1) {
        const batch = await jobsAPI.createBatch(uploadedFiles.map((f) => f.file), js.scale, js.denoise, js.sharpening, js.faceEnhance, js.format, idempotencyKey);
        if (epoch !== epochRef.current) return;
        submissionKeys.reset();
        toast.success(`${batch.count} jobs started`);
        navigate(stateRef.current.isAuthenticated ? 'history' : 'home');
        return;
      }

      const selectedFile = uploadedFiles[selectedFileIndex];
      const jobResponse = await jobsAPI.createJob(selectedFile.file, js.scale, js.denoise, js.sharpening, js.faceEnhance, js.format, idempotencyKey);
      if (epoch !== epochRef.current) return;
      submissionKeys.reset();

      // The Processing page follows the job from here
      setState((prev) => ({
        ...prev,
        currentJob: jobResponse as any,
        originalImageUrl: selectedFile.url,
      }));
      navigate('processing', jobResponse.id);
    } catch (error) {
      if (epoch !== epochRef.current) return; // signed out meanwhile: stay quiet
      console.error('Processing error:', error);
      const message = error instanceof Error ? error.message : 'Unknown error';
      // The server answered: this attempt is over, the next one is a new submission
      if (error instanceof HttpError) submissionKeys.reset();
      if (error instanceof HttpError && (error.status === 401 || error.status === 403 || error.status === 402)) {
        // Plan limit, sign-in needed or no credits: stay on the upload page with a short inline message
        if (error.status === 401) setReturnPage('uploaded');
        setExportNotice(error.status === 401 ? `${message}. Sign in to continue.` : message);
        navigate('uploaded');
      } else if (uploadedFiles.length > 1) {
        toast.error('Error processing files: ' + message);
      } else {
        toast.error('Could not process the file: ' + message);
        navigate('uploaded');
      }
    } finally {
      if (epoch === epochRef.current) {
        submittingRef.current = false;
        setIsSubmitting(false);
      }
    }
  };

  const handleLogin = () => {
    const target = returnPage && state.uploadedFiles.length > 0 ? returnPage : 'home';
    setReturnPage(null);
    writeHash(target, null);
    setState((prev) => ({ ...prev, isAuthenticated: true, currentPage: target, routeJobId: null }));
  };

  const handleLogout = () => {
    void authAPI.logout();
    clearUserData();
  };

  const handleUpdateSettings = (settings: Partial<AppState['jobSettings']>) => {
    setState((prev) => ({
      ...prev,
      jobSettings: { ...prev.jobSettings, ...settings },
    }));
  };

  const renderJobNotice = () => (
    <div style={{ display: 'flex', flexDirection: 'column', minHeight: '100vh', backgroundColor: 'white' }}>
      <Header currentPage="Upscaler" onSignIn={() => navigate('signin')} isAuthenticated={state.isAuthenticated} user={state.user} onLogout={handleLogout} onNavigate={navigate} />
      <div data-testid={jobLoad?.state === 'error' ? 'job-error' : 'job-loading'} role={jobLoad?.state === 'error' ? 'alert' : 'status'} style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: theme.spacing.lg, padding: theme.spacing.xxxl, textAlign: 'center' }}>
        {jobLoad?.state === 'error' ? (
          <>
            <p style={{ fontSize: '18px', maxWidth: '520px' }}>{jobLoad.message}</p>
            <div style={{ display: 'flex', gap: theme.spacing.md }}>
              {state.isAuthenticated ? (
                <Button onClick={() => navigate('history')}>Go to History</Button>
              ) : (
                <Button onClick={() => navigate('signin')}>Sign in</Button>
              )}
              <Button variant="secondary" onClick={() => navigate('home')}>Upload a file</Button>
            </div>
          </>
        ) : (
          <p style={{ color: theme.colors.textMuted }}>Loading job…</p>
        )}
      </div>
    </div>
  );

  const renderPage = () => {
    if (JOB_PAGES.includes(state.currentPage) && (jobLoad || !state.currentJob || state.currentJob.id !== state.routeJobId)) return renderJobNotice();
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
            onLogout={handleLogout}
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
              const mediaType = selectedFile?.mediaType ?? 'Image';
              setState((prev) => ({
                ...prev,
                selectedFileIndex: index,
                originalImageUrl: prev.uploadedFiles[index]?.url || null,
                jobSettings: { ...prev.jobSettings, scale: normalizeScale(prev.jobSettings.scale, mediaType), format: defaultFormat(mediaType) },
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
            isSubmitting={isSubmitting}
          />
        );
      case 'processing':
        return (
          <Processing
            onNavigate={navigate}
            currentJob={state.currentJob}
            onJobUpdate={(updatedJob) => {
              setState((prev) => (prev.currentJob?.id === updatedJob.id ? { ...prev, currentJob: updatedJob } : prev));
            }}
            user={state.user}
            isAuthenticated={state.isAuthenticated}
            onLogout={handleLogout}
          />
        );
      case 'results':
        return <Results onNavigate={navigate} currentJob={state.currentJob} originalImageUrl={state.originalImageUrl} onLogout={handleLogout} isAuthenticated={state.isAuthenticated} user={state.user} />;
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
            onOpenJob={(job) => {
              writeHash('results', job.id);
              setState((prev) => ({ ...prev, currentJob: job, originalImageUrl: null, currentPage: 'results', routeJobId: job.id }));
            }}
          />
        );
      case 'admin':
        return <Admin onNavigate={navigate} isAuthenticated={state.isAuthenticated} user={state.user} onLogout={handleLogout} />;
      case 'settings':
        return <Settings onNavigate={navigate} isAuthenticated={state.isAuthenticated} onLogout={handleLogout} user={state.user} />;
      default:
        return <Home onNavigate={navigate} onUpload={handleUpload} isAuthenticated={state.isAuthenticated} user={state.user} onLogout={handleLogout} />;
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
