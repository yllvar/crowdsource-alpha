"use client";

import React, { useState, useEffect } from "react";

// Demo user ID — in production this comes from auth context
const USER_ID = "8268c4a6-3889-481d-a928-97b01d7d9be3";

interface Submission {
  submission_id: string;
  cycle_id: string;
  cycle_status: string;
  submitted_at: string;
  log_loss: number | null;
  ece: number | null;
  brier_score: number | null;
  weight: number | null;
  status: string;
}

export default function History() {
  const [submissions, setSubmissions] = useState<Submission[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchHistory = async () => {
      try {
        const res = await fetch(`/api/backend/history/${USER_ID}`);
        if (res.ok) {
          setSubmissions(await res.json());
        }
      } catch (err) {
        console.error("Failed to fetch history:", err);
      } finally {
        setLoading(false);
      }
    };
    fetchHistory();
  }, []);

  const totalReward = submissions.reduce(
    (acc, s) => acc + (s.weight ? Math.round(s.weight * 100) : 0),
    0
  );

  const avgLL =
    submissions.filter((s) => s.log_loss !== null).length > 0
      ? submissions.filter((s) => s.log_loss !== null).reduce((a, s) => a + (s.log_loss ?? 0), 0) /
        submissions.filter((s) => s.log_loss !== null).length
      : null;

  return (
    <div className="container animate-fade">
      <section className="section-padding">
        <header className="page-header">
          <h1 className="hero-title text-gradient">Your Submissions</h1>
          <p className="text-muted">Track your performance and rewards across alpha cycles.</p>
        </header>

        <section className="summary-grid grid-2 margin-top">
          <article className="glass-card">
            <h3 className="text-dim uppercase text-small font-bold">Total Rewards</h3>
            <div className="hero-title-small text-accent">{totalReward} CQ</div>
            <p className="text-muted">Across {submissions.length} submission{submissions.length !== 1 ? "s" : ""}</p>
          </article>
          <article className="glass-card">
            <h3 className="text-dim uppercase text-small font-bold">Avg Log-Loss</h3>
            <div className="hero-title-small text-secondary">
              {avgLL !== null ? avgLL.toFixed(4) : "—"}
            </div>
            <p className="text-muted">
              {submissions.length > 0 ? "Based on scored submissions" : "No submissions yet"}
            </p>
          </article>
        </section>

        <div className="glass-card history-container margin-top">
          <table className="leader-table">
            <thead>
              <tr className="text-dim">
                <th>CYCLE</th>
                <th>DATE SUBMITTED</th>
                <th>STATUS</th>
                <th>LOG-LOSS</th>
                <th>ECE</th>
                <th>REWARD</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={6} className="text-center p-12 text-dim italic">
                    Loading history...
                  </td>
                </tr>
              ) : submissions.length > 0 ? (
                submissions.map((s) => (
                  <tr key={s.submission_id} className="leader-row">
                    <td className="font-bold">{s.cycle_id.slice(0, 8)}…</td>
                    <td className="text-muted">
                      {s.submitted_at
                        ? new Date(s.submitted_at).toLocaleString("en-US", {
                            month: "short",
                            day: "numeric",
                            hour: "2-digit",
                            minute: "2-digit",
                          })
                        : "—"}
                    </td>
                    <td>
                      <span
                        className={`badge-small ${
                          s.status === "SCORED" ? "" : "badge-pending"
                        }`}
                      >
                        {s.status}
                      </span>
                    </td>
                    <td>{s.log_loss !== null ? s.log_loss.toFixed(4) : "—"}</td>
                    <td>{s.ece !== null ? s.ece.toFixed(4) : "—"}</td>
                    <td className="text-accent font-bold">
                      {s.weight ? `+${Math.round(s.weight * 100)} CQ` : "—"}
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={6} className="text-center p-12 text-dim italic">
                    No submissions found. Start by submitting predictions!
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <style jsx>{`
        .uppercase { text-transform: uppercase; }
        .text-small { font-size: 0.75rem; letter-spacing: 0.05em; }
        .hero-title-small { font-family: var(--font-heading); font-size: 2rem; font-weight: 800; margin-top: 8px; }
        .grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; }
        .text-center { text-align: center; }
        .p-12 { padding: 48px 24px; }
        .italic { font-style: italic; }
        
        .history-container {
          padding: 0;
          overflow-x: auto;
        }
        
        .leader-table {
          width: 100%;
          border-collapse: collapse;
          text-align: left;
        }
        
        .leader-table th, .leader-table td {
          padding: 24px;
          border-bottom: 1px solid var(--border);
        }
        
        .leader-table th {
          font-size: 0.7rem;
          font-weight: 800;
          letter-spacing: 0.1em;
        }
        
        .leader-row {
          transition: var(--transition);
        }

        .leader-row:hover {
          background: rgba(255, 255, 255, 0.02);
        }
        
        .font-bold {
          font-weight: 600;
        }
        
        .badge-small {
          background: rgba(16, 185, 129, 0.1);
          color: var(--success);
          padding: 4px 10px;
          border-radius: var(--radius-sm);
          font-size: 0.75rem;
          font-weight: 700;
        }

        .badge-pending {
          background: rgba(251, 191, 36, 0.1);
          color: #fbbf24;
        }
        
        @media (max-width: 768px) {
          .grid-2 { grid-template-columns: 1fr; }
        }
      `}</style>
    </div>
  );
}
