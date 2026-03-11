"use client";

import React, { useState, useEffect } from "react";

export default function Leaderboard() {
  const [leaders, setLeaders] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchLeaders = async () => {
      try {
        const res = await fetch("/api/backend/leaderboard?limit=50");
        if (res.ok) {
          setLeaders(await res.json());
        }
      } catch (err) {
        console.error("Failed to fetch leaderboard:", err);
      } finally {
        setLoading(false);
      }
    };
    fetchLeaders();
  }, []);
  return (
    <div className="container animate-fade">
      <section className="section-padding">
        <header className="page-header">
          <h1 className="hero-title text-gradient">Leaderboard</h1>
          <p className="text-muted">The top contributors generating alpha for the network.</p>
        </header>
        
        <div className="glass-card leaderboard-container margin-top">
          <table className="leader-table">
            <thead>
              <tr className="text-dim">
                <th>RANK</th>
                <th>CONTRIBUTOR</th>
                <th>LOG-LOSS</th>
                <th>ECE</th>
                <th>CONTRIBUTIONS</th>
                <th>POINTS</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={6} className="text-center p-12 text-dim italic">Loading rankings...</td>
                </tr>
              ) : leaders.length > 0 ? leaders.map((l, i) => (
                <tr key={l.user_id} className="leader-row">
                  <td className="rank-cell">#{i + 1}</td>
                  <td className="user-cell">
                    <div className="user-info">
                      <div className="avatar-placeholder"></div>
                      <span>{l.display_name}</span>
                    </div>
                  </td>
                  <td>{l.avg_log_loss?.toFixed(4) || "N/A"}</td>
                  <td>{l.avg_ece?.toFixed(3) || "N/A"}</td>
                  <td>{l.submission_count}</td>
                  <td className="text-primary font-bold">{Math.round(l.submission_count * 100)} CQ</td>
                </tr>
              )) : (
                <tr>
                  <td colSpan={6} className="text-center p-12 text-dim italic">No contributors yet this season.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <style jsx>{`
        .page-header {
          display: flex;
          flex-direction: column;
          gap: 12px;
        }
        
        .leaderboard-container {
          overflow-x: auto;
          padding: 0;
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
          font-size: 0.75rem;
          font-weight: 700;
          letter-spacing: 0.1em;
          text-transform: uppercase;
        }
        
        .leader-row {
          transition: var(--transition);
        }
        
        .leader-row:hover {
          background: rgba(255, 255, 255, 0.02);
        }
        
        .rank-cell {
          font-family: var(--font-heading);
          font-weight: 800;
          font-size: 1.1rem;
          color: var(--primary);
        }
        
        .user-info {
          display: flex;
          align-items: center;
          gap: 12px;
          font-weight: 600;
        }
        
        .avatar-placeholder {
          width: 32px;
          height: 32px;
          border-radius: 50%;
          background: linear-gradient(135deg, var(--primary) 0%, var(--accent) 100%);
          opacity: 0.8;
        }
        
        .font-bold {
          font-weight: 700;
        }
      `}</style>
    </div>
  );
}
