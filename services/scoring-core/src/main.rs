/// CrowdQuant Platform — Rust Scoring Engine
///
/// High-performance Redis Streams consumer for scoring predictions.
/// Reads payloads from Neon PostgreSQL (bytea), computes log-loss + ECE,
/// and persists scores back to the database.

use std::env;
use std::time::{Duration, Instant};

use actix_web::{web, App, HttpServer, HttpResponse};
use lazy_static::lazy_static;
use prometheus::{Encoder, Gauge, Histogram, TextEncoder, register_gauge, register_histogram};
use redis::AsyncCommands;
use tracing::{error, info, warn};

mod scoring;

lazy_static! {
    static ref QUEUE_DEPTH: Gauge = register_gauge!(
        "scoring_queue_depth",
        "Pending jobs in scoring queue"
    ).unwrap();

    static ref SCORING_DURATION: Histogram = register_histogram!(
        "scoring_duration_seconds",
        "Time to score a single submission",
        vec![0.01, 0.05, 0.1, 0.5, 1.0, 5.0, 10.0]
    ).unwrap();

    static ref SCORING_SUCCESS: prometheus::Counter = prometheus::register_counter!(
        "scoring_success_total",
        "Successfully scored submissions"
    ).unwrap();

    static ref SCORING_ERRORS: prometheus::IntCounterVec = prometheus::register_int_counter_vec!(
        "scoring_errors_total",
        "Scoring failures by reason",
        &["reason"]
    ).unwrap();
}

/// Application state shared across workers
struct AppState {
    redis_client: redis::Client,
    db_pool: deadpool_postgres::Pool,
}

#[actix_web::main]
async fn main() -> std::io::Result<()> {
    // Load .env file
    dotenvy::dotenv().ok();

    // Initialize tracing
    tracing_subscriber::fmt()
        .with_env_filter(
            tracing_subscriber::EnvFilter::from_default_env()
                .add_directive("scoring_core=info".parse().unwrap()),
        )
        .json()
        .init();

    let redis_url = env::var("REDIS_URL").expect("REDIS_URL required");
    let database_url = env::var("DATABASE_URL").expect("DATABASE_URL required");

    info!("Starting scoring engine");

    // Redis connection
    let redis_client = redis::Client::open(redis_url.as_str())
        .expect("Failed to create Redis client");

    // Create consumer group (ignore if exists)
    {
        let mut conn = redis_client
            .get_multiplexed_async_connection()
            .await
            .expect("Redis connection failed");

        let result: Result<(), redis::RedisError> = redis::cmd("XGROUP")
            .arg("CREATE")
            .arg("scoring_jobs")
            .arg("scoring_workers")
            .arg("$")
            .arg("MKSTREAM")
            .query_async(&mut conn)
            .await;

        match result {
            Ok(_) => info!("Created consumer group 'scoring_workers'"),
            Err(e) if e.to_string().contains("BUSYGROUP") => {
                info!("Consumer group already exists")
            }
            Err(e) => error!("Failed to create consumer group: {}", e),
        }
    }

    // PostgreSQL connection pool (Neon with SSL)
    let pg_config = database_url
        .parse::<tokio_postgres::Config>()
        .expect("Invalid DATABASE_URL");

    let tls_connector = native_tls::TlsConnector::builder()
        .build()
        .expect("Failed to build TLS connector");
    let tls = postgres_native_tls::MakeTlsConnector::new(tls_connector);

    let pool_config = deadpool_postgres::Config {
        url: Some(database_url.clone()),
        ..Default::default()
    };

    let db_pool = pool_config
        .create_pool(Some(deadpool_postgres::Runtime::Tokio1), tls)
        .expect("Failed to create DB pool");

    // Verify DB connection
    {
        let client = db_pool.get().await.expect("DB connection failed");
        let row = client.query_one("SELECT 1", &[]).await.expect("DB query failed");
        let val: i32 = row.get(0);
        assert_eq!(val, 1);
        info!("Database connected (Neon)");
    }

    let app_state = web::Data::new(AppState {
        redis_client: redis_client.clone(),
        db_pool: db_pool.clone(),
    });

    // Spawn worker tasks (one per CPU core)
    let workers = num_cpus::get().min(4); // Cap at 4 for Railway
    for i in 0..workers {
        let redis = redis_client.clone();
        let pool = db_pool.clone();
        let consumer_id = format!("scoring-consumer-{}", i);

        tokio::spawn(async move {
            worker_loop(redis, pool, consumer_id).await;
        });
    }

    info!("Spawned {} scoring workers", workers);

    // HTTP server for health + metrics
    let port: u16 = env::var("PORT")
        .unwrap_or_else(|_| "8080".to_string())
        .parse()
        .expect("Invalid PORT");

    HttpServer::new(move || {
        App::new()
            .app_data(app_state.clone())
            .route("/health", web::get().to(health_handler))
            .route("/metrics", web::get().to(metrics_handler))
    })
    .bind(("0.0.0.0", port))?
    .run()
    .await
}

async fn health_handler() -> HttpResponse {
    HttpResponse::Ok().json(serde_json::json!({"status": "ok", "service": "scoring-core"}))
}

async fn metrics_handler() -> HttpResponse {
    let encoder = TextEncoder::new();
    let mut buffer = Vec::new();
    let metric_families = prometheus::gather();
    encoder.encode(&metric_families, &mut buffer).unwrap();
    HttpResponse::Ok()
        .content_type("text/plain; charset=utf-8")
        .body(buffer)
}

async fn worker_loop(
    redis_client: redis::Client,
    db_pool: deadpool_postgres::Pool,
    consumer_id: String,
) {
    let mut conn = match redis_client.get_multiplexed_async_connection().await {
        Ok(c) => c,
        Err(e) => {
            error!("Worker {} failed to connect to Redis: {}", consumer_id, e);
            return;
        }
    };

    info!("Worker {} started", consumer_id);

    loop {
        // Update queue depth metric
        let depth: usize = conn.xlen("scoring_jobs").await.unwrap_or(0);
        QUEUE_DEPTH.set(depth as f64);

        // Read from stream with consumer group
        let result: Result<redis::streams::StreamReadReply, redis::RedisError> =
            redis::cmd("XREADGROUP")
                .arg("GROUP")
                .arg("scoring_workers")
                .arg(&consumer_id)
                .arg("COUNT")
                .arg(10)
                .arg("BLOCK")
                .arg(5000_u64)
                .arg("STREAMS")
                .arg("scoring_jobs")
                .arg(">")
                .query_async(&mut conn)
                .await;

        let streams = match result {
            Ok(s) => s,
            Err(e) => {
                warn!("Redis read error: {}", e);
                tokio::time::sleep(Duration::from_secs(1)).await;
                continue;
            }
        };

        for stream_key in &streams.keys {
            for message in &stream_key.ids {
                let start = Instant::now();

                // Extract job data
                let submission_id: String = message
                    .map
                    .get("submission_id")
                    .and_then(|v| match v {
                        redis::Value::BulkString(b) => String::from_utf8(b.clone()).ok(),
                        _ => None,
                    })
                    .unwrap_or_default();

                let cycle_id: String = message
                    .map
                    .get("cycle_id")
                    .and_then(|v| match v {
                        redis::Value::BulkString(b) => String::from_utf8(b.clone()).ok(),
                        _ => None,
                    })
                    .unwrap_or_default();

                let user_id: String = message
                    .map
                    .get("user_id")
                    .and_then(|v| match v {
                        redis::Value::BulkString(b) => String::from_utf8(b.clone()).ok(),
                        _ => None,
                    })
                    .unwrap_or_default();

                info!(
                    submission_id = %submission_id,
                    cycle_id = %cycle_id,
                    "Processing submission"
                );

                // Score the submission
                match scoring::score_submission(
                    &db_pool,
                    &submission_id,
                    &cycle_id,
                    &user_id,
                )
                .await
                {
                    Ok(_) => {
                        // Acknowledge the message
                        let _: Result<(), _> = redis::cmd("XACK")
                            .arg("scoring_jobs")
                            .arg("scoring_workers")
                            .arg(&message.id)
                            .query_async(&mut conn)
                            .await;

                        let latency = start.elapsed().as_secs_f64();
                        SCORING_DURATION.observe(latency);
                        SCORING_SUCCESS.inc();

                        info!(
                            submission_id = %submission_id,
                            latency_ms = %(latency * 1000.0),
                            "Scored successfully"
                        );
                    }
                    Err(e) => {
                        SCORING_ERRORS.with_label_values(&["scoring_failed"]).inc();
                        error!(
                            submission_id = %submission_id,
                            error = %e,
                            "Scoring failed"
                        );
                        // Message stays in pending — will be redelivered
                    }
                }
            }
        }
    }
}
