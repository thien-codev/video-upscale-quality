const API_URL = 'http://localhost:5001/api/v1';

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

export interface Job {
  id: string;
  status: string;
  job_type: string;
  input_filename: string;
  input_file_type: string;
  output_file_path: string | null;
  progress_percentage: number;
  created_at: string;
  started_at?: string;
  completed_at?: string;
  error_message?: string;
}

export interface CreateJobResponse {
  id: string;
  status: string;
  job_type: string;
  input_filename: string;
}

const getToken = () => localStorage.getItem('token');

const getHeaders = (includeAuth = true) => {
  const headers: HeadersInit = {
    'Content-Type': 'application/json',
  };
  if (includeAuth && getToken()) {
    headers['Authorization'] = `Bearer ${getToken()}`;
  }
  return headers;
};

// Auth API
export const authAPI = {
  login: async (email: string, password: string): Promise<LoginResponse> => {
    const response = await fetch(`${API_URL}/auth/login`, {
      method: 'POST',
      headers: getHeaders(false),
      body: JSON.stringify({ email, password }),
    });
    if (!response.ok) throw new Error('Login failed');
    return response.json();
  },

  logout: async () => {
    await fetch(`${API_URL}/auth/logout`, {
      method: 'POST',
      headers: getHeaders(),
    });
    localStorage.removeItem('token');
  },
};

// Jobs API
export const jobsAPI = {
  createJob: async (file: File, scale: string = '4x', denoise: number = 40, sharpening: number = 30, faceEnhance: boolean = false, format: string = 'PNG'): Promise<CreateJobResponse> => {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('scale', scale.replace('x', ''));
    formData.append('denoise', denoise.toString());
    formData.append('sharpening', sharpening.toString());
    formData.append('face_enhance_enabled', faceEnhance ? 'true' : 'false');

    const response = await fetch(`${API_URL}/jobs`, {
      method: 'POST',
      headers: { 'Authorization': `Bearer ${getToken()}` },
      body: formData,
    });
    if (!response.ok) throw new Error('Failed to create job');
    return response.json();
  },

  getJob: async (jobId: string): Promise<Job> => {
    const response = await fetch(`${API_URL}/jobs/${jobId}`, {
      headers: getHeaders(),
    });
    if (!response.ok) throw new Error('Failed to get job');
    return response.json();
  },

  listJobs: async (): Promise<Job[]> => {
    const response = await fetch(`${API_URL}/jobs/`, {
      headers: getHeaders(),
    });
    if (!response.ok) throw new Error('Failed to list jobs');
    return response.json();
  },

  deleteJob: async (jobId: string) => {
    const response = await fetch(`${API_URL}/jobs/${jobId}`, {
      method: 'DELETE',
      headers: getHeaders(),
    });
    if (!response.ok) throw new Error('Failed to delete job');
  },

  downloadJob: async (jobId: string) => {
    const response = await fetch(`${API_URL}/jobs/${jobId}/download`, {
      headers: getHeaders(),
    });
    if (!response.ok) throw new Error('Failed to download job');
    return response.blob();
  },

  // Poll for job status
  pollJobStatus: async (jobId: string, intervalMs = 2000): Promise<Job> => {
    return new Promise((resolve, reject) => {
      const checkStatus = async () => {
        try {
          const job = await jobsAPI.getJob(jobId);
          console.log(`Job status: ${job.status}, output: ${job.output_file_path}`);
          if (job.status === 'completed' || job.status === 'failed') {
            console.log('Job finished:', job);
            resolve(job);
          } else {
            setTimeout(checkStatus, intervalMs);
          }
        } catch (error) {
          reject(error);
        }
      };
      checkStatus();
    });
  },
};

// Health check
export const healthAPI = {
  check: async () => {
    const response = await fetch(`${API_URL.replace('/api/v1', '')}/health`);
    return response.ok;
  },
};
