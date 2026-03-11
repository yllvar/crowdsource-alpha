"use client";

import React, { useState, useEffect } from "react";
import SubmissionForm from "@/components/SubmissionForm";

export default function Home() {
  const [showSubmit, setShowSubmit] = useState(false);
  const [cycle, setCycle] = useState<any>(null);
  const [signal, setSignal] = useState<any>(null);
  const [leaderboard, setLeaderboard] = useState<any[]>([]);
  const [timeLeft, setTimeLeft] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchData = async () => {
      try {
        const [cycleRes, signalRes, leaderRes] = await Promise.all([
          fetch("/api/backend/cycle/active"),
          fetch("/api/backend/signal/latest"),
          fetch("/api/backend/leaderboard?limit=5")
        ]);

        if (cycleRes.ok) setCycle(await cycleRes.json());
        if (signalRes.ok) setSignal(await signalRes.json());
        if (leaderRes.ok) setLeaderboard(await leaderRes.json());
      } catch (err) {
        console.error("Dashboard fetch error:", err);
      } finally {
        setLoading(false);
      }
    };

    fetchData();
    const interval = setInterval(fetchData, 30000); // Poll every 30s
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    if (!cycle?.closes_at) return;
    
    const updateTime = () => {
      const now = new Date().getTime();
      const end = new Date(cycle.closes_at).getTime();
      const diff = end - now;
      
      if (diff <= 0) {
        setTimeLeft("Closing...");
        return;
      }

      const m = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60));
      const s = Math.floor((diff % (1000 * 60)) / 1000);
      setTimeLeft(`${m}m ${s}s`);
    };

    updateTime();
    const timer = setInterval(updateTime, 1000);
    return () => clearInterval(timer);
  }, [cycle]);

  const handleDownloadFeatures = () => {
    if (!cycle?.id) return;
    window.location.href = `/api/backend/datasets/${cycle.id}/features`;
  };

  return (
    <div className="container animate-fade">
      {/* Modal Overlay */}
      {showSubmit && (
        <div className="modal-overlay flex-center" onClick={() => setShowSubmit(false)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <SubmissionForm cycleId={cycle?.id} />
            <button className="modal-close" onClick={() => setShowSubmit(false)}>✕</button>
          </div>
        </div>
      )}

      {/* Hero Section */}
      <section className="dashboard-hero section-padding">
        <header className="hero-header">
          <div className="badge animate-pulse">Live Alpha Cycle</div>
          <h1 className="hero-title">
            Generating <span className="text-gradient">Alpha</span> for the Decentralized Hedge Fund.
          </h1>
          <p className="hero-subtitle text-muted">
            Submit your ML models, compete for precision, and earn rewards based on your impact on the ensemble signal.
          </p>
          <div className="hero-actions">
            <button className="btn btn-primary" onClick={() => setShowSubmit(true)}>Submit Forecasts</button>
            <button className="btn btn-secondary" onClick={handleDownloadFeatures}>Download Features</button>
          </div>
        </header>
      </section>

      {/* ... rest of the content ... */}

      {/* Stats Cards */}
      <section className="stats-grid grid-3">
        <article className="glass-card stat-card">
          <div className="stat-label text-muted">Active Cycle</div>
          <div className="stat-value">{cycle?.status || "LOCKED"}</div>
          <p className="stat-p text-dim">Closes in {timeLeft || "00m 00s"}</p>
          <div className="p-progress-bg">
            <div className="p-progress-bar" style={{ width: "65%" }}></div>
          </div>
        </article>
        
        <article className="glass-card stat-card">
          <div className="stat-label text-muted">Submissions</div>
          <div className="stat-value">{cycle?.submission_count || 0}</div>
          <p className="stat-p text-dim">Active participants</p>
        </article>
        
        <article className="glass-card stat-card">
          <div className="stat-label text-muted">Platform ECE</div>
          <div className="stat-value">{signal?.calibration_error?.toFixed(4) || "0.024"}</div>
          <p className="stat-p text-dim text-success">Calibrated & Reliable</p>
        </article>
      </section>

      {/* Main Content Grid */}
      <section className="content-grid grid-2-1 section-padding">
        {/* Signal Preview */}
        <article className="glass-card main-area">
          <div className="card-header">
            <h2 className="card-title">Latest Ensemble Signal</h2>
            <div className="card-tag">v2.0 CALIBRATED</div>
          </div>
          <div className="signal-preview">
            <div className="signal-row text-dim">
              <span>ASSET</span>
              <span>CONFIDENCE</span>
              <span>TREND</span>
            </div>
            {signal?.predictions ? Object.entries(signal.predictions).map(([asset, prob]: [string, any]) => (
              <div key={asset} className="signal-row">
                <span>{asset}</span>
                <span className="text-secondary">{prob.toFixed(4)}</span>
                <span className={prob > 0.5 ? "text-success" : "text-error"}>
                  {prob > 0.55 ? "BULLISH" : prob < 0.45 ? "BEARISH" : "NEUTRAL"}
                </span>
              </div>
            )) : (
              <div className="text-center p-8 text-dim italic">
                Awaiting first ensemble generation...
              </div>
            )}
          </div>
          <div className="signal-cta section-padding border-top flex-center">
            <button className="btn btn-secondary">Explore Historical Signals</button>
          </div>
        </article>

        {/* Info Sidebar */}
        <aside className="sidebar">
          <div className="glass-card sidebar-card">
            <h3 className="sidebar-title">Cycle Phase</h3>
            <div className="phase-steps">
              <div className={`phase-step ${cycle?.status === 'OPEN' ? 'active' : ''}`}>
                <span className="step-point"></span>
                <span>SUBMISSION</span>
                <span className="text-dim">{timeLeft}</span>
              </div>
              <div className={`phase-step ${cycle?.status === 'SCORING' ? 'active' : 'disabled'}`}>
                <span className="step-point"></span>
                <span>SCORING</span>
                <span className="text-dim">{cycle?.status === 'SCORING' ? 'Processing' : 'Pending'}</span>
              </div>
              <div className={`phase-step ${cycle?.status === 'ENSEMBLING' ? 'active' : 'disabled'}`}>
                <span className="step-point"></span>
                <span>ENSEMBLING</span>
                <span className="text-dim">{cycle?.status === 'ENSEMBLING' ? 'Processing' : 'Pending'}</span>
              </div>
            </div>
          </div>
          
          <div className="glass-card sidebar-card margin-top">
            <h3 className="sidebar-title">Top Contributors</h3>
            <div className="leader-list">
              {leaderboard.length > 0 ? leaderboard.map((l, i) => (
                <div key={l.user_id} className="leader-item">
                  <div className="leader-info">
                    <span className="leader-rank">#{i + 1}</span>
                    <span>{l.display_name}</span>
                  </div>
                  <span className="leader-score text-success">{l.avg_log_loss?.toFixed(4)} LL</span>
                </div>
              )) : (
                <div className="text-muted text-sm italic">No entries yet this season</div>
              )}
            </div>
          </div>
        </aside>
      </section>

      <style jsx>{`
        .dashboard-hero {
          text-align: center;
          max-width: 800px;
          margin: 0 auto;
        }
        
        .hero-header {
          display: flex;
          flex-direction: column;
          align-items: center;
          gap: 24px;
        }
        
        .badge {
          background: var(--primary-glow);
          color: var(--primary);
          padding: 6px 16px;
          border-radius: var(--radius-full);
          font-size: 0.8rem;
          font-weight: 700;
          letter-spacing: 0.05em;
          text-transform: uppercase;
        }
        
        .hero-title {
          font-size: clamp(2rem, 5vw, 3.5rem);
          line-height: 1.1;
        }
        
        .hero-subtitle {
          font-size: 1.15rem;
          max-width: 600px;
        }
        
        .hero-actions {
          display: flex;
          gap: 16px;
          margin-top: 12px;
        }
        
        .grid-3 {
          display: grid;
          grid-template-columns: repeat(3, 1fr);
          gap: 24px;
          margin-top: 40px;
        }
        
        .grid-2-1 {
          display: grid;
          grid-template-columns: 2fr 1fr;
          gap: 24px;
        }
        
        .stat-card {
          display: flex;
          flex-direction: column;
          gap: 8px;
        }
        
        .stat-label {
          font-size: 0.85rem;
          font-weight: 600;
          text-transform: uppercase;
          letter-spacing: 0.05em;
        }
        
        .stat-value {
          font-family: var(--font-heading);
          font-size: 2.25rem;
          font-weight: 800;
          line-height: 1.2;
        }
        
        .stat-p {
          font-size: 0.9rem;
        }
        
        .p-progress-bg {
          height: 4px;
          background: rgba(255, 255, 255, 0.05);
          border-radius: 2px;
          margin-top: 8px;
          overflow: hidden;
        }
        
        .p-progress-bar {
          height: 100%;
          background: var(--primary);
          box-shadow: 0 0 10px var(--primary-glow);
        }
        
        .card-header {
          display: flex;
          justify-content: space-between;
          align-items: center;
          margin-bottom: 32px;
        }
        
        .card-tag {
          font-size: 0.75rem;
          font-weight: 700;
          background: rgba(255, 255, 255, 0.05);
          padding: 4px 12px;
          border-radius: var(--radius-sm);
          color: var(--text-dim);
        }
        
        .signal-preview {
          display: flex;
          flex-direction: column;
          gap: 16px;
        }
        
        .signal-row {
          display: grid;
          grid-template-columns: 1fr 1fr 1fr;
          padding: 16px;
          background: rgba(255, 255, 255, 0.02);
          border-radius: var(--radius-md);
          font-weight: 600;
        }
        
        .phase-steps {
          display: flex;
          flex-direction: column;
          gap: 20px;
          margin-top: 24px;
        }
        
        .phase-step {
          display: flex;
          align-items: center;
          gap: 16px;
          font-weight: 600;
          font-size: 0.9rem;
        }
        
        .phase-step.disabled {
          opacity: 0.4;
        }
        
        .step-point {
          width: 8px;
          height: 8px;
          border-radius: 50%;
          background: var(--text-dim);
        }
        
        .phase-step.active .step-point {
          background: var(--primary);
          box-shadow: 0 0 8px var(--primary-glow);
        }
        
        .leader-list {
          display: flex;
          flex-direction: column;
          gap: 12px;
          margin-top: 20px;
        }
        
        .leader-item {
          display: flex;
          justify-content: space-between;
          padding: 12px;
          background: rgba(255, 255, 255, 0.03);
          border-radius: var(--radius-sm);
          font-size: 0.9rem;
          font-weight: 500;
        }
        
        .leader-rank {
          font-weight: 700;
          width: 24px;
          color: var(--primary);
        }
        
        .margin-top {
          margin-top: 24px;
        }
        
        @media (max-width: 900px) {
          .grid-3 { grid-template-columns: 1fr; }
          .grid-2-1 { grid-template-columns: 1fr; }
        }

        .modal-overlay {
          position: fixed;
          top: 0;
          left: 0;
          width: 100vw;
          height: 100vh;
          background: rgba(0, 0, 0, 0.85);
          backdrop-filter: blur(8px);
          z-index: 2000;
          display: flex;
        }

        .modal-content {
          position: relative;
          max-width: 500px;
          width: 90%;
          animation: modalIn 0.4s cubic-bezier(0.34, 1.56, 0.64, 1);
        }

        @keyframes modalIn {
          from { opacity: 0; transform: scale(0.9) translateY(20px); }
          to { opacity: 1; transform: scale(1) translateY(0); }
        }

        .modal-close {
          position: absolute;
          top: -48px;
          right: 0;
          background: none;
          border: none;
          color: var(--text-muted);
          font-size: 1.5rem;
          cursor: pointer;
          transition: var(--transition);
        }

        .modal-close:hover {
          color: white;
          transform: rotate(90deg);
        }
      `}</style>
    </div>
  );
}
