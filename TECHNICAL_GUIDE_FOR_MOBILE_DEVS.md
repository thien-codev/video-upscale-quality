# Backend Architecture Explained for Mobile Developers

**Target Audience:** iOS/Android/React Native developers  
**Goal:** Understand how the backend works and how mobile apps will interact with it

---

## Table of Contents

1. [Mobile to Backend Communication](#1-mobile-to-backend-communication)
2. [What is an API?](#2-what-is-an-api)
3. [Backend Components Explained](#3-backend-components-explained)
4. [How Processing Works](#4-how-processing-works)
5. [Database Explained](#5-database-explained)
6. [Real-Time Updates](#6-real-time-updates)
7. [Authentication & Security](#7-authentication--security)
8. [Billing & Credits System](#8-billing--credits-system)
9. [Mobile App Integration](#9-mobile-app-integration)
10. [Common Questions](#10-common-questions)

---

## 1. Mobile to Backend Communication

### What You Already Know (Mobile)

```swift
// iOS example
let url = URL(string: "https://api.example.com/users/profile")
var request = URLRequest(url: url)
request.httpMethod = "GET"
request.setValue("Bearer token123", forHTTPHeaderField: "Authorization")

URLSession.shared.dataTask(with: request) { data, response, error in
    let user = try? JSONDecoder().decode(User.self, from: data!)
}.resume()
```

### What Happens on Backend

```
1. Mobile sends HTTP request to URL
2. Request arrives at backend API server
3. Backend reads the Authorization header
4. Backend verifies the token
5. Backend finds the user in database
6. Backend returns user data as JSON
7. Mobile receives JSON and parses it
```

### The Backend API Server

Think of the backend API as:
- **A web server** that listens for requests (like a URL you visit)
- **Always running** (unlike mobile app which launches/closes)
- **Responds to requests** from multiple mobile apps simultaneously
- **Talks to database** to store/retrieve data
- **Handles business logic** (calculations, validations, permissions)

---

## 2. What is an API?

### API = "Agreement" between Mobile and Backend

```
Mobile App says: "Hey backend, I want to upload an image"
Backend says: "Sure! Send it to this URL with this format"
Mobile sends: Image + configuration
Backend processes: Upscales the image
Backend responds: "Done! Download from this URL"
Mobile receives: Download link
```

### REST API (The Standard Way)

REST = "Representational State Transfer" (fancy term for simple)

**HTTP Methods (Verbs):**

```
GET     = "Give me data"              (Read)
POST    = "Here's new data"           (Create)
PUT     = "Update this data"          (Update)
DELETE  = "Remove this data"          (Delete)
```

**URLs (Endpoints):**

```
GET  /api/v1/users/profile              → Get current user's profile
GET  /api/v1/media                      → List user's uploaded media
POST /api/v1/media/upload               → Upload a file
POST /api/v1/jobs                       → Create processing job
GET  /api/v1/jobs/{id}                  → Get job status
GET  /api/v1/jobs/{id}/download         → Download result
```

### Request/Response Format (JSON)

```
// Mobile sends POST request
POST /api/v1/jobs
{
  "media_id": "abc-123",
  "enhancement_type": "upscale",
  "scale_factor": 4,
  "denoise_enabled": true
}

// Backend responds
{
  "job_id": "job-456",
  "status": "queued",
  "estimated_time": 120,
  "credit_cost": 4.5
}
```

---

## 3. Backend Components Explained

### Component 1: FastAPI (The Main Server)

**What it is:**
- Python web framework
- Listens for HTTP requests
- Processes requests and sends responses
- Like the main view controller, but for requests

**Analogy:**
```
iOS App                          Backend (FastAPI)
├─ AppDelegate                   ├─ main.py (startup)
├─ View Controllers              ├─ Routes (endpoints)
├─ Models                        ├─ Services (business logic)
└─ Networking Layer              └─ Database Layer
```

**Example FastAPI endpoint:**

```python
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI()

class UploadRequest(BaseModel):
    media_id: str
    scale_factor: int

@app.post("/api/v1/jobs")
async def create_job(request: UploadRequest):
    """
    This endpoint is called when mobile sends:
    POST /api/v1/jobs
    """
    # Validate request (like input validation in iOS)
    if request.scale_factor not in [2, 4, 8]:
        raise HTTPException(status_code=400, detail="Invalid scale")
    
    # Check user has credits (like checking if user has permission)
    user_credits = get_user_credits(user_id)
    cost = calculate_credit_cost(request)
    if user_credits < cost:
        raise HTTPException(status_code=402, detail="Insufficient credits")
    
    # Create job (like saving to Core Data)
    job = Job.create(
        user_id=user_id,
        media_id=request.media_id,
        scale=request.scale_factor
    )
    
    # Return response to mobile
    return {
        "job_id": job.id,
        "status": "created",
        "cost": cost
    }
```

### Component 2: PostgreSQL (The Database)

**What it is:**
- Persistent data storage
- Like Core Data (iOS) or Realm (Android)
- Stores users, media, jobs, subscriptions, etc.
- Runs 24/7 on server

**Analogy:**

```
iOS: Core Data               PostgreSQL (Backend)
─────────────────          ───────────────────
User table                 ├─ Users table
Media table                ├─ Media table
Jobs table                 ├─ Jobs table
Subscriptions table        ├─ Subscriptions table
Transactions table         ├─ Transactions table
                           └─ ... many more tables
```

**Example query (backend code):**

```python
# Like fetching from Core Data
user = db.query(User).filter(User.id == user_id).first()

# Like fetching related data
jobs = db.query(Job).filter(Job.user_id == user_id).order_by(Job.created_at.desc()).all()

# Like updating data
job.status = "completed"
db.commit()
```

### Component 3: Redis (Fast Cache & Queue)

**What it is:**
- Fast, in-memory data store
- Like UserDefaults but on server
- Two main uses:
  1. **Cache:** Store frequently accessed data for speed
  2. **Queue:** Store list of tasks to process (like OperationQueue)

**Analogy:**

```
iOS:                         Backend (Redis):
─────────                   ───────────────
UserDefaults                Cache for fast lookups
├─ User session             ├─ Logged-in user data
├─ Preferences              ├─ API response cache
└─ App state                └─ Feature flags

OperationQueue              Job Queue
├─ Photo filter operation   ├─ Image upscale job
├─ Video export operation   ├─ Video upscale job
└─ Background sync          └─ Cleanup tasks
```

### Component 4: Celery (Background Worker)

**What it is:**
- Task processing system
- Like GCD (Grand Central Dispatch) for backend
- Picks up long-running tasks from queue and executes them
- Multiple workers can process jobs in parallel

**Analogy:**

```
iOS: GCD                     Backend: Celery
──────────                  ──────────────
Main Thread                 API Server
├─ Handle requests          ├─ Receive upload
├─ Respond to UI            ├─ Create job
└─ Keep app responsive      └─ Return immediately

Background Threads         Worker Processes
├─ Image processing        ├─ Run upscale job
├─ Video export            ├─ Publish progress
└─ Network sync            └─ Upload result
```

**Flow:**

```
Step 1: Mobile uploads image
├─ Mobile: POST /api/v1/jobs
└─ Backend (FastAPI): Creates job, adds to queue, returns immediately

Step 2: Queue stores job in Redis
└─ Redis: "Job-123" is in queue

Step 3: Worker picks up job
├─ Worker: "Hey Redis, give me next job"
├─ Redis: "Here's Job-123"
└─ Worker: Starting processing...

Step 4: Worker executes long task
├─ Worker: Downloading image, upscaling, uploading result
├─ Time: Can take seconds, minutes, or hours
└─ Mobile app doesn't wait!

Step 5: Worker finishes and updates database
├─ Worker: "Job-123 is now complete"
├─ Database: Updates job status to 'completed'
└─ Redis: Publishes event to notify mobile

Step 6: Mobile gets notification
├─ Mobile listens on WebSocket/SSE
├─ Backend: "Hey mobile client, job is done!"
└─ Mobile: Shows download button
```

---

## 4. How Processing Works

### The Complete Flow (Step by Step)

```
┌─────────────────────────────────────────────────────────────────┐
│                    USER PERSPECTIVE                              │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│ 1. User opens mobile app                                         │
│    └─→ Already signed in                                        │
│                                                                   │
│ 2. User selects image to upscale                               │
│    └─→ App shows: "4x upscale will cost 2.5 credits"           │
│                                                                   │
│ 3. User confirms                                                │
│    └─→ App shows: "Uploading..."                               │
│                                                                   │
│ 4. App uploads image to server                                 │
│    └─→ Shows progress: 25%, 50%, 75%, 100%                    │
│                                                                   │
│ 5. User waits (can close app!)                                 │
│    └─→ App connects via WebSocket for updates                  │
│                                                                   │
│ 6. Phone gets notification: "Image upscaled!"                  │
│    └─→ User taps notification → Opens download page            │
│                                                                   │
│ 7. User downloads upscaled image                               │
│    └─→ App shows: "✓ 4.0 credits used"                         │
│                                                                   │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│                 BACKEND PERSPECTIVE                              │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│ Time 0s: Mobile sends POST /api/v1/upload                      │
│          FastAPI receives request                               │
│          ├─ Validates file (is it really a JPG?)               │
│          ├─ Creates MediaAsset in database                      │
│          ├─ Generates S3 upload URL                            │
│          └─ Responds to mobile with URL                        │
│                                                                   │
│ Time 2s: Mobile sends actual image file to S3                  │
│          S3 stores it                                           │
│          Mobile calls: POST /api/v1/media/complete             │
│                                                                   │
│ Time 3s: FastAPI receives completion notification              │
│          ├─ Updates MediaAsset status                          │
│          ├─ Responds: "Ready for processing"                   │
│          └─ Mobile calls: POST /api/v1/jobs                    │
│                                                                   │
│ Time 4s: FastAPI creates Job                                   │
│          ├─ Reserves 2.5 credits (transaction)                 │
│          ├─ Creates Job record in database                     │
│          ├─ Adds Job to Redis queue                            │
│          ├─ Publishes event to Redis: "Job queued"             │
│          └─ Returns to mobile: { job_id, status: "queued" }    │
│                                                                   │
│ Time 5s: Celery Worker wakes up                                │
│          ├─ Checks Redis queue                                 │
│          ├─ Picks up Job-123                                   │
│          ├─ Updates Job status to "processing"                 │
│          ├─ Publishes to Redis: "Processing started"           │
│          └─ Mobile WebSocket receives: "0% complete"           │
│                                                                   │
│ Time 6-30s: Worker processes image                             │
│            ├─ Downloads from S3 (10 seconds)                   │
│            ├─ Upscales using Real-ESRGAN (15 seconds)          │
│            │  Every 5 frames, publishes: "30% complete"        │
│            │                             "60% complete"        │
│            │  Mobile shows progress bar in real-time           │
│            └─ Uploads result to S3 (5 seconds)                 │
│                                                                   │
│ Time 31s: Worker finishes                                      │
│           ├─ Updates Job in database                           │
│           │  status: "completed"                               │
│           │  output_path: "s3://bucket/outputs/job-123.jpg"    │
│           ├─ Finalizes credit deduction                        │
│           ├─ Publishes to Redis: "Job completed"               │
│           └─ Mobile WebSocket receives notification            │
│                                                                   │
│ Time 32s: Mobile receives notification (even if app closed!)   │
│           ├─ Shows: "Image upscaled! Ready to download"        │
│           └─ User can now download result                      │
│                                                                   │
└─────────────────────────────────────────────────────────────────┘
```

### Why This Architecture?

**Problem:** Upscaling takes 30-60 seconds, can't block the mobile user

**Solution:** Async processing

```
❌ WRONG (Blocks user)
Mobile: POST /api/v1/jobs
Backend: *processing for 60 seconds*
Backend: Returns upscaled image
Mobile: Waits entire time!

✅ RIGHT (Non-blocking)
Mobile: POST /api/v1/jobs
Backend: Immediately returns { job_id: "123", status: "queued" }
Mobile: Shows "Processing..." and can close app
Worker: Processes in background (60 seconds)
Backend: Publishes event when done
Mobile: Gets notification even if app was closed!
Mobile: Opens app and downloads result
```

---

## 5. Database Explained

### Core Tables (Simplified)

**Users Table**
```
id              | email           | password_hash
─────────────────────────────────────────────────
user-001        | user@gmail.com  | $2b$12$...
user-002        | dev@gmail.com   | $2b$12$...
```

**Media Assets Table** (what user uploads)
```
id          | user_id      | filename      | file_type | s3_key
────────────────────────────────────────────────────────────────
media-001   | user-001     | photo.jpg     | image     | uploads/photo.jpg
media-002   | user-002     | video.mp4     | video     | uploads/video.mp4
```

**Processing Jobs Table** (processing status)
```
id      | user_id   | media_id    | status      | credits_reserved | started_at
─────────────────────────────────────────────────────────────────────────────
job-001 | user-001  | media-001   | completed   | 2.5              | 2026-11-30 10:00
job-002 | user-002  | media-002   | processing  | 15.0             | 2026-11-30 10:05
```

**Credit Wallet Table** (how many credits user has)
```
user_id      | subscription_credits | purchased_credits
──────────────────────────────────────────────────────
user-001     | 950.5               | 100.0
user-002     | 1000.0              | 0.0
```

**Credit Transactions Table** (audit log)
```
id      | user_id   | job_id   | type           | amount | created_at
────────────────────────────────────────────────────────────────────
tx-001  | user-001  | job-001  | credit_reserve | -2.5   | 2026-11-30 10:00
tx-002  | user-001  | job-001  | credit_consume | -2.5   | 2026-11-30 10:03
tx-003  | user-001  | null     | subscription   | 1000   | 2026-12-01 00:00
```

### Relationships

```
User
  ├─ Has many MediaAssets
  │   └─ user_id references users.id
  │
  ├─ Has many ProcessingJobs
  │   └─ user_id references users.id
  │
  ├─ Has one Subscription
  │   └─ user_id references users.id
  │
  ├─ Has one CreditWallet
  │   └─ user_id references users.id
  │
  └─ Has many CreditTransactions
      └─ user_id references users.id

ProcessingJob
  ├─ Belongs to User
  │   └─ user_id references users.id
  │
  ├─ Belongs to MediaAsset (input)
  │   └─ media_asset_id references media_assets.id
  │
  └─ Belongs to MediaAsset (output)
      └─ output_media_id references media_assets.id
```

### How Credits Work

```
Day 1: User subscribes to Pro plan
├─ Subscription created: plan="pro", status="active"
├─ CreditWallet created: subscription_credits=1000
└─ Transaction recorded: +1000 subscription_credits

Day 2: User upscales image (cost: 2.5 credits)
├─ RESERVE: Backend reserves 2.5 credits
│   ├─ Deduct from subscription_credits: 1000 - 2.5 = 997.5
│   └─ Transaction: -2.5 (reserve)
├─ PROCESS: Worker upscales image
├─ CONSUME: Worker finishes successfully
│   ├─ Actual cost: 2.5 credits
│   └─ Transaction: -2.5 (consume)
└─ Result: subscription_credits = 997.5

Day 3: User upscales video (cost: 15.0 credits), job FAILS
├─ RESERVE: 15.0 credits reserved
│   ├─ Deduct: 1000 - 15 = 985
│   └─ Transaction: -15 (reserve)
├─ PROCESS: Worker starts processing...
├─ ERROR: Worker crashes
├─ REFUND: Automatic refund on failure
│   ├─ Add back: 985 + 15 = 1000
│   └─ Transaction: +15 (refund)
└─ Result: subscription_credits = 1000 (back to original)

Day 4: User purchases 300 extra credits
├─ Payment confirmed via Stripe
├─ CreditWallet updated: purchased_credits = 300
├─ Transaction: +300 (purchase)
└─ Result: 1000 subscription + 300 purchased = 1300 total
```

---

## 6. Real-Time Updates

### How Mobile Gets Notifications

**Without WebSocket (Polling - Less efficient)**

```
Time 0s:  Mobile: "Job status?" → Backend
Time 1s:  Backend: "Still processing..."
Time 2s:  Mobile: "Job status?" → Backend
Time 3s:  Backend: "Still processing..."
Time 4s:  Mobile: "Job status?" → Backend
...constantly asking...
```

**With WebSocket (Efficient)**

```
Time 0s:  Mobile connects: WebSocket /ws/jobs/123
          Backend: "Connected!"

Time 1s:  Backend publishes: "Progress: 25%"
          Mobile receives and updates UI

Time 5s:  Backend publishes: "Progress: 50%"
          Mobile receives and updates UI

Time 10s: Backend publishes: "Progress: 75%"
          Mobile receives and updates UI

Time 15s: Backend publishes: "Completed!"
          Mobile receives, stops animation, shows download button
```

### Implementation (For Mobile Developer)

**React Native / Swift / Kotlin can connect like this:**

```javascript
// React Native example
import { useEffect, useRef } from 'react';

function JobMonitor({ jobId }) {
  useEffect(() => {
    // Connect to WebSocket
    const ws = new WebSocket(`wss://api.example.com/ws/jobs/${jobId}?token=${authToken}`);
    
    ws.onopen = () => {
      console.log('Connected to job updates');
    };
    
    ws.onmessage = (event) => {
      const message = JSON.parse(event.data);
      
      // Handle different message types
      if (message.event === 'progress') {
        setProgress(message.percentage);
      } else if (message.event === 'completed') {
        setDownloadUrl(message.url);
        showNotification('Image ready!');
      } else if (message.event === 'failed') {
        showError(message.error);
      }
    };
    
    return () => ws.close();
  }, [jobId]);
}
```

---

## 7. Authentication & Security

### How Login Works

**Step 1: Register**
```
Mobile sends:
POST /api/v1/auth/register
{
  "email": "user@gmail.com",
  "password": "SecurePassword123"
}

Backend does:
1. Validate email format
2. Hash password with bcrypt (irreversible)
3. Store in database: User(email, hashed_password)
4. Response: { status: "created" }
```

**Step 2: Login**
```
Mobile sends:
POST /api/v1/auth/login
{
  "email": "user@gmail.com",
  "password": "SecurePassword123"
}

Backend does:
1. Find user by email
2. Compare provided password with stored hash
3. If match: Generate JWT token (like session ID)
4. Response: { token: "eyJhbGc..." }
```

**Step 3: Send Requests with Token**
```
Mobile stores token and uses it like this:

GET /api/v1/users/profile
Authorization: Bearer eyJhbGc...

Backend does:
1. Read Authorization header
2. Verify token is valid and not expired
3. If valid: Process request
4. If invalid: Return 401 Unauthorized
```

### Why This Design?

```
iOS Analogy:
├─ Keychain = Where to store token
├─ URLSessionConfiguration = How to send Authorization header
└─ URLSession = Make authenticated requests

Backend Analogy:
├─ Password hashing = Can never see user passwords
├─ JWT token = Session ID that expires
└─ Middleware = Check token before each request
```

---

## 8. Billing & Credits System

### Free vs Pro vs Studio Plans

```
                Free         Pro          Studio
────────────────────────────────────────────────
Price/month     $0           $19.99       $39.99
Credits/month   30           1,000        3,000
Max image res.  HD (1920p)    8K           8K
Max video res.  1080p        4K           8K
Concurrent jobs 1            3            5
Batch size      1            10           50
```

### How Credit Costs Work

```
Image 2x upscale:        1 credit
Image 4x upscale:        2 credits
Image 8x upscale:        4 credits

Video 1080p upscale:     5 credits/min
Video 2K upscale:        10 credits/min
Video 4K upscale:        20 credits/min
Video 8K upscale:        40 credits/min

Add-on costs:
+ Denoising:             +20% of base cost
+ Face enhancement:      +20% of base cost
```

### Example: User Processing Video

```
Scenario:
- User: Pro plan (1,000 credits/month)
- Video: 5 minutes long
- Target: 4K upscaling
- Enhancements: Denoising + Face enhancement

Calculation:
Base cost:       20 credits/min × 5 min = 100 credits
Denoising:       100 × 0.2 = 20 credits
Face enhance:    100 × 0.2 = 20 credits
Total:           100 + 20 + 20 = 140 credits

After processing:
1,000 - 140 = 860 credits remaining
```

### Why Use Credits?

```
❌ Problem with flat pricing:
- User can abuse: "Let me upscale 1000 4K videos"
- Profit margin disappears (too much compute cost)

✅ Solution with credits:
- Each operation costs credits based on compute
- 4K upscaling costs more than 1080p
- Longer videos cost more than short ones
- Incentivizes reasonable usage
- Can charge for excessive usage
```

---

## 9. Mobile App Integration

### What Mobile Developer Will Do

```swift
// Step 1: Authentication
let loginResponse = await api.post(
    "/api/v1/auth/login",
    body: ["email": "user@gmail.com", "password": "pass"]
)
let token = loginResponse["token"]  // Save to Keychain

// Step 2: Upload media
let uploadUrl = await api.post("/api/v1/media/upload")
await uploadFileToS3(uploadUrl, file: selectedImage)

// Step 3: Create processing job
let jobResponse = await api.post(
    "/api/v1/jobs",
    body: [
        "media_id": mediaId,
        "scale": 4,
        "denoise": true
    ]
)
let jobId = jobResponse["job_id"]

// Step 4: Monitor progress (WebSocket)
websocket.connect(to: "/ws/jobs/\(jobId)", token: token)
websocket.onMessage = { message in
    if message["event"] == "progress" {
        progressBar.progress = Float(message["percentage"]) / 100
    } else if message["event"] == "completed" {
        downloadButton.isEnabled = true
    }
}

// Step 5: Download result when ready
let downloadUrl = await api.get("/api/v1/jobs/\(jobId)/download")
await downloadFile(from: downloadUrl)
```

### Mobile App Flow Diagram

```
┌─────────────────────────────────────────────────────┐
│          Mobile App Architecture                     │
├─────────────────────────────────────────────────────┤
│                                                      │
│ ┌──────────────────────────────────────────────┐   │
│ │ UI Layer (Screens)                           │   │
│ ├─ Login Screen                                │   │
│ ├─ Dashboard Screen                            │   │
│ ├─ Image Enhancement Screen                    │   │
│ ├─ Video Enhancement Screen                    │   │
│ ├─ Processing Queue Screen                     │   │
│ ├─ Before/After Comparison Screen              │   │
│ └─ Subscription Screen                         │   │
│                                                     │
│ ┌──────────────────────────────────────────────┐   │
│ │ State Management (Zustand / Redux)           │   │
│ ├─ authStore (token, user data)               │   │
│ ├─ jobStore (processing jobs status)          │   │
│ └─ billingStore (credits, subscription)       │   │
│                                                     │
│ ┌──────────────────────────────────────────────┐   │
│ │ API Service Layer                            │   │
│ ├─ apiClient (HTTP requests + auth header)    │   │
│ ├─ uploadService (media uploads)              │   │
│ └─ websocketClient (real-time updates)        │   │
│                                                     │
│ ┌──────────────────────────────────────────────┐   │
│ │ Network Layer                                │   │
│ ├─ HTTP (REST API calls)                      │   │
│ └─ WebSocket (Real-time updates)              │   │
│                                                     │
│ ┌──────────────────────────────────────────────┐   │
│ │ Local Storage                                │   │
│ ├─ AsyncStorage (token, user preferences)     │   │
│ └─ File system (temp uploads, caches)         │   │
│                                                     │
└──────────────────────────────────────────────────┘
              ↓ ↑
         HTTP + WebSocket
              ↓ ↑
┌─────────────────────────────────────────────────────┐
│          Backend (FastAPI)                          │
│          (What we're building)                      │
└─────────────────────────────────────────────────────┘
```

---

## 10. Common Questions

### Q1: Why do we need Celery if we have FastAPI?

**A:** FastAPI runs the API (like app's main thread). Celery runs background tasks (like background threads).

```
FastAPI = Main Thread (handle requests quickly)
├─ Receive upload
├─ Validate file
├─ Create database record
└─ Return immediately

Celery = Background Thread (long processing)
├─ Download file
├─ Process for 60 seconds
├─ Upload result
└─ Update database
```

### Q2: Why can't we just call the upscaler script directly in FastAPI?

**A:** Because it blocks! If the upscaling takes 60 seconds and you do it directly:

```
❌ WRONG:
Mobile calls: POST /api/v1/jobs
FastAPI starts: Upscaling (blocks for 60 seconds)
Mobile waits: Timeout! (usually 30 seconds)
Result: Failed upload

✅ RIGHT:
Mobile calls: POST /api/v1/jobs
FastAPI returns: Immediately
Celery Worker: Upscales in background
Mobile: Gets notification when done
```

### Q3: What if the backend crashes during processing?

**A:** Redis Queue persists the job!

```
Step 1: Job added to Redis (persistent)
Step 2: Worker crashes
Step 3: Redis: "Job still needs processing"
Step 4: New worker starts (or existing worker restarts)
Step 5: Picks up unfinished job from Redis
Result: Job completes! No data loss
```

### Q4: What if user closes the mobile app during processing?

**A:** Perfectly fine! Processing continues on backend.

```
User closes app
├─ Backend still processing (doesn't care)
│  
15 minutes later...
├─ User opens app
├─ Backend: "Hey, your job finished!"
├─ Sends push notification
└─ Mobile: Shows download button
```

### Q5: How much disk space do we need for videos?

**Rough estimate:**

```
Input video:  1 GB
Upscaled 1080p: 2-3 GB
Upscaled 4K:   8-10 GB
Total:         ~15 GB per video

With S3 deletion after 7 days:
- 10 concurrent users × 15 GB = 150 GB
- After 7 days: Oldest files deleted
- Storage: Constant at ~150 GB
```

### Q6: What is the mobile-specific endpoint for real-time updates?

**A:** WebSocket endpoint (same as backend, different protocol):

```
HTTP endpoint:
GET /api/v1/jobs/{id}
← Pull status (inefficient for real-time)

WebSocket endpoint:
wss://api.example.com/ws/jobs/{id}?token={authToken}
← Push updates (efficient for real-time)
← "wss" = WebSocket Secure (HTTPS for WebSocket)
```

### Q7: Can mobile app work offline?

**A:** Partially:

```
✅ Can work offline:
- View previous results (cached)
- View subscription info (cached)
- Read settings

❌ Cannot work offline:
- Upload new media (needs internet)
- Create processing jobs (needs internet)
- Get real-time updates (needs internet)
- Download results (needs internet)
```

### Q8: How does mobile know to authenticate requests?

**A:** Use Authorization header (mobile dev already knows this):

```javascript
// Every API request includes token
const headers = {
    'Authorization': 'Bearer ' + userToken,
    'Content-Type': 'application/json'
};

// Backend reads this header
// If token is valid: Process request
// If token is invalid or missing: Return 401
```

### Q9: What happens if Stripe payment fails?

**A:** Subscription not activated:

```
User clicks "Subscribe to Pro"
├─ Mobile: Opens Stripe payment UI
├─ User enters card: DECLINED
├─ Stripe: Payment failed
├─ Backend: Subscription not created
├─ User remains on Free plan
└─ Mobile: Shows error "Payment failed"
```

### Q10: How does the mobile app know its user's subscription?

**A:** Backend provides this in profile endpoint:

```
Mobile calls: GET /api/v1/users/profile
Backend returns:
{
  "user_id": "user-123",
  "email": "user@gmail.com",
  "subscription": {
    "plan": "pro",
    "status": "active",
    "renews_at": "2026-12-30"
  },
  "credits": {
    "total": 1200,
    "subscription": 1000,
    "purchased": 200
  }
}

Mobile stores in: billingStore / Redux
Mobile UI: "Pro plan • 1,200 credits available"
```

---

## Summary: Mobile Dev to Backend Translation

| Mobile Concept | Backend Equivalent |
|---|---|
| ViewController | FastAPI endpoint |
| Core Data | PostgreSQL database |
| UserDefaults | Redis cache |
| Keychain | Secure token storage |
| URLSession | FastAPI HTTP handler |
| Background tasks (GCD) | Celery workers |
| OperationQueue | Redis job queue |
| Push notifications | WebSocket events |
| Reachability check | API health endpoint |
| Offline mode | Token validation on backend |

---

## Next Steps

Now that you understand the backend architecture:

1. **Should we start with Phase 1?** (Backend foundation)
2. **Do you want to build the mobile app alongside?** (Parallel development)
3. **Any other technical questions?**

The backend will provide REST API + WebSocket for your mobile app to consume. You can start building mobile UI immediately while backend is being built!

