/// CrowdQuant Platform — Scoring Logic
///
/// Log-loss and ECE computation for prediction submissions.
/// Reads compressed payloads from Neon PostgreSQL bytea columns.

use std::io::Read;

use flate2::read::GzDecoder;
use thiserror::Error;
use tracing::{info, warn};
use uuid::Uuid;
use std::collections::HashMap;

#[derive(Error, Debug)]
pub enum ScoringError {
    #[error("Database error: {0}")]
    Database(#[from] tokio_postgres::Error),

    #[error("Pool error: {0}")]
    Pool(#[from] deadpool_postgres::PoolError),

    #[error("Invalid data: {0}")]
    InvalidData(String),

    #[error("Decompression error: {0}")]
    Decompression(#[from] std::io::Error),

    #[error("JSON parse error: {0}")]
    JsonParse(#[from] serde_json::Error),
}

/// Single prediction item from a submission
#[derive(serde::Deserialize, Debug)]
struct PredictionItem {
    asset: String,
    probability: f64,
}

/// Score a single submission by reading its payload from Neon
/// and computing log-loss + ECE metrics.
pub async fn score_submission(
    db_pool: &deadpool_postgres::Pool,
    submission_id: &str,
    cycle_id: &str,
    user_id: &str,
) -> Result<(), ScoringError> {
    let client = db_pool.get().await?;

    let sub_uuid: Uuid = submission_id
        .parse()
        .map_err(|e| ScoringError::InvalidData(format!("Invalid submission_id: {}", e)))?;
    let cycle_uuid: Uuid = cycle_id
        .parse()
        .map_err(|e| ScoringError::InvalidData(format!("Invalid cycle_id: {}", e)))?;
    let user_uuid: Uuid = user_id
        .parse()
        .map_err(|e| ScoringError::InvalidData(format!("Invalid user_id: {}", e)))?;

    // Read compressed payload from Neon
    let row = client
        .query_opt(
            "SELECT payload FROM submissions WHERE id = $1 AND deleted_at IS NULL",
            &[&sub_uuid],
        )
        .await?;

    let row = row.ok_or_else(|| {
        ScoringError::InvalidData(format!("Submission {} not found", submission_id))
    })?;

    let compressed_payload: &[u8] = row.get(0);

    // Decompress gzip payload
    let mut decoder = GzDecoder::new(compressed_payload);
    let mut decompressed = String::new();
    decoder.read_to_string(&mut decompressed)?;

    // Parse predictions
    let payload: serde_json::Value = serde_json::from_str(&decompressed)?;
    let predictions: Vec<PredictionItem> = if let Some(preds) = payload.get("predictions") {
        serde_json::from_value(preds.clone())?
    } else if payload.is_array() {
        serde_json::from_value(payload)?
    } else {
        return Err(ScoringError::InvalidData(
            "Cannot extract predictions from payload".to_string(),
        ));
    };

    if predictions.is_empty() {
        return Err(ScoringError::InvalidData("Empty predictions".to_string()));
    }

    // --- FETCH ACTUALS (GROUND TRUTH) ---
    let cycle_row = client
        .query_opt(
            "SELECT target_values FROM cycles WHERE id = $1",
            &[&cycle_uuid],
        )
        .await?;
    
    let cycle_row = cycle_row.ok_or_else(|| {
        ScoringError::InvalidData(format!("Cycle {} not found", cycle_id))
    })?;

    let compressed_targets: &[u8] = cycle_row.get(0);
    
    // Decompress targets
    let mut target_decoder = GzDecoder::new(compressed_targets);
    let mut target_decompressed = String::new();
    target_decoder.read_to_string(&mut target_decompressed)?;
    
    let targets: HashMap<String, i32> = serde_json::from_str(&target_decompressed)?;

    // Compute real metrics against actuals
    let log_loss = compute_log_loss(&predictions, &targets);
    let ece = compute_ece(&predictions, &targets);
    let brier = compute_brier_score(&predictions, &targets);

    info!(
        submission_id = %submission_id,
        log_loss = %log_loss,
        ece = %ece,
        brier = %brier,
        prediction_count = predictions.len(),
        matched_targets = targets.len(),
        "Computed real scores"
    );

    // Persist scores
    client
        .execute(
            r#"
            INSERT INTO scores (submission_id, cycle_id, user_id, log_loss, ece, brier_score, weight)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            ON CONFLICT (submission_id) DO UPDATE SET
                log_loss = EXCLUDED.log_loss,
                ece = EXCLUDED.ece,
                brier_score = EXCLUDED.brier_score,
                weight = EXCLUDED.weight,
                scored_at = NOW()
            "#,
            &[
                &sub_uuid,
                &cycle_uuid,
                &user_uuid,
                &log_loss,
                &ece,
                &brier,
                &compute_weight(log_loss),
            ],
        )
        .await?;

    Ok(())
}

/// Compute log-loss for a set of predictions against ground truth targets.
fn compute_log_loss(predictions: &[PredictionItem], targets: &HashMap<String, i32>) -> f64 {
    let epsilon = 1e-15;
    let mut total = 0.0;
    let mut count = 0.0;

    for p in predictions {
        if let Some(&target) = targets.get(&p.asset) {
            let prob = p.probability.clamp(epsilon, 1.0 - epsilon);
            let target_f = target as f64;
            
            // Standard Log-Loss: -(y*log(p) + (1-y)*log(1-p))
            total -= target_f * prob.ln() + (1.0 - target_f) * (1.0 - prob).ln();
            count += 1.0;
        }
    }

    if count == 0.0 { 1.0 } else { total / count }
}

/// Compute Expected Calibration Error against ground truth.
fn compute_ece(predictions: &[PredictionItem], targets: &HashMap<String, i32>) -> f64 {
    let n_bins = 10;
    let mut ece = 0.0;
    
    let mut filtered_preds = Vec::new();
    for p in predictions {
        if let Some(&t) = targets.get(&p.asset) {
            filtered_preds.push((p.probability, t as f64));
        }
    }
    
    let n = filtered_preds.len() as f64;
    if n == 0.0 { return 1.0; }

    for bin_idx in 0..n_bins {
        let lower = bin_idx as f64 / n_bins as f64;
        let upper = (bin_idx + 1) as f64 / n_bins as f64;

        let bin_items: Vec<_> = filtered_preds
            .iter()
            .filter(|(p, _)| *p >= lower && *p < upper)
            .collect();

        if !bin_items.is_empty() {
            let mean_prob: f64 = bin_items.iter().map(|(p, _)| p).sum::<f64>() / bin_items.len() as f64;
            let mean_actual: f64 = bin_items.iter().map(|(_, t)| t).sum::<f64>() / bin_items.len() as f64;
            ece += (mean_prob - mean_actual).abs() * bin_items.len() as f64 / n;
        }
    }

    ece
}

/// Compute Brier score against ground truth.
fn compute_brier_score(predictions: &[PredictionItem], targets: &HashMap<String, i32>) -> f64 {
    let mut sum = 0.0;
    let mut count = 0.0;

    for p in predictions {
        if let Some(&t) = targets.get(&p.asset) {
            sum += (p.probability - t as f64).powi(2);
            count += 1.0;
        }
    }

    if count == 0.0 { 1.0 } else { sum / count }
}

/// Compute ensemble weight from log-loss (lower loss = higher weight).
fn compute_weight(log_loss: f64) -> f64 {
    (-log_loss).exp()
}
