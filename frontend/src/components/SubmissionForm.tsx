"use client";

import React, { useState, useRef } from "react";

interface Status {
  type: "idle" | "validating" | "uploading" | "success" | "error";
  message: string;
}

interface Props {
  cycleId?: string;
}

export default function SubmissionForm({ cycleId }: Props) {
  const [file, setFile] = useState<File | null>(null);
  const [status, setStatus] = useState<Status>({ type: "idle", message: "" });
  const [progress, setProgress] = useState(0);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Mock user for demo - in prod this comes from Auth context
  const USER_ID = "8268c4a6-3889-481d-a928-97b01d7d9be3"; 

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      const selectedFile = e.target.files[0];
      if (selectedFile.size > 5 * 1024 * 1024) { // 5MB limit
        setStatus({ type: "error", message: "File exceeds 5MB limit." });
        return;
      }
      setFile(selectedFile);
      setStatus({ type: "idle", message: selectedFile.name });
    }
  };

  const reset = () => {
    setFile(null);
    setStatus({ type: "idle", message: "" });
    setProgress(0);
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;

    setStatus({ type: "validating", message: "Analyzing predictions..." });
    
    // Synthetic validation delay
    await new Promise(r => setTimeout(r, 1500));
    
    setStatus({ type: "uploading", message: "Sending to scoring engine..." });
    
    try {
      const payload = await file.text();
      const res = await fetch("/api/backend/submit", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-User-Id": USER_ID,
          "Idempotency-Key": crypto.randomUUID(),
        },
        body: payload
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Submission failed");
      }

      setStatus({ 
        type: "success", 
        message: "Submission accepted! Scoring in progress." 
      });
    } catch (err: any) {
      setStatus({ type: "error", message: err.message });
    }
  };

  return (
    <div className="glass-card submission-form animate-fade">
      <h3 className="form-title">Submit Prediction Set</h3>
      <p className="text-muted text-sm margin-bottom">Upload your JSON prediction payload for {cycleId || "Active Cycle"}.</p>
      
      <form onSubmit={handleSubmit} className="form-content">
        <label 
          className={`file-dropzone ${status.type === "error" ? "error" : ""} ${file ? "has-file" : ""}`}
        >
          <input 
            type="file" 
            ref={fileInputRef}
            onChange={handleFileChange} 
            accept=".json"
            className="hidden-input"
          />
          <div className="dropzone-content">
            <div className="icon">📁</div>
            {file ? (
              <div className="file-info font-bold">
                {file.name}
                <span className="file-size text-dim"> ({(file.size / 1024).toFixed(1)} KB)</span>
              </div>
            ) : (
              <div>
                <p className="font-bold">Click or drag JSON</p>
                <p className="text-dim text-xs">Standard formatting required</p>
              </div>
            )}
          </div>
        </label>

        {status.type !== "idle" && (
          <div className={`status-box ${status.type}`}>
            <div className="status-header">
              <span className="status-label">{status.message}</span>
              {status.type === "uploading" && <span className="progress-text">{progress}%</span>}
            </div>
            {status.type === "uploading" && (
              <div className="p-progress-bg">
                <div className="p-progress-bar" style={{ width: `${progress}%` }}></div>
              </div>
            )}
          </div>
        )}

        <div className="form-footer flex-between margin-top">
          <button type="button" onClick={reset} className="btn-link text-dim font-bold">Clear</button>
          <button 
            type="submit" 
            disabled={!file || status.type === "uploading" || status.type === "success"}
            className="btn btn-primary"
          >
            {status.type === "success" ? "Subscribed ✅" : "Upload Payload"}
          </button>
        </div>
      </form>

      <style jsx>{`
        .submission-form {
          max-width: 500px;
          width: 100%;
        }
        
        .form-title { font-family: var(--font-heading); font-size: 1.25rem; }
        .text-sm { font-size: 0.85rem; }
        .text-xs { font-size: 0.75rem; }
        .margin-bottom { margin-bottom: 24px; }
        .margin-top { margin-top: 24px; }
        
        .file-dropzone {
          display: block;
          border: 2px dashed var(--border);
          border-radius: var(--radius-md);
          padding: 40px 24px;
          text-align: center;
          cursor: pointer;
          transition: var(--transition);
          position: relative;
        }
        
        .file-dropzone:hover {
          border-color: var(--primary);
          background: rgba(255, 255, 255, 0.02);
        }
        
        .file-dropzone.has-file {
          border-style: solid;
          border-color: var(--primary);
          background: rgba(99, 102, 241, 0.05);
        }
        
        .file-dropzone.error {
          border-color: var(--error);
          background: rgba(239, 68, 68, 0.05);
        }
        
        .hidden-input { display: none; }
        
        .icon { font-size: 2rem; margin-bottom: 12px; }
        
        .status-box {
          margin-top: 20px;
          padding: 16px;
          border-radius: var(--radius-sm);
          font-size: 0.9rem;
          font-weight: 600;
        }
        
        .status-box.validating { background: rgba(99, 102, 241, 0.1); color: var(--primary); }
        .status-box.uploading { background: rgba(6, 182, 212, 0.1); color: var(--secondary); }
        .status-box.success { background: rgba(16, 185, 129, 0.1); color: var(--success); }
        .status-box.error { background: rgba(239, 68, 68, 0.1); color: var(--error); }
        
        .status-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
        
        .flex-between { display: flex; justify-content: space-between; align-items: center; }
        
        .btn-link { 
          background: none; 
          border: none; 
          font-size: 0.85rem; 
          cursor: pointer; 
          padding: 0;
          text-decoration: underline;
        }
        
        .btn-link:hover { color: var(--text-main); }
        
        .p-progress-bg { height: 4px; background: rgba(255, 255, 255, 0.05); border-radius: 2px; }
        .p-progress-bar { height: 100%; background: var(--secondary); transition: width 0.3s ease-out; }
      `}</style>
    </div>
  );
}
