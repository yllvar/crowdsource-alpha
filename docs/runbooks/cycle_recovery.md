# Cycle Recovery Runbook

## Scenario: Cycle stuck at SCORING phase > 45 minutes

### Step 1: Diagnose

```bash
# Check current cycle status
psql $DATABASE_URL -c "SELECT id, status, submission_count, updated_at FROM cycles WHERE status NOT IN ('COMPLETE') ORDER BY created_at DESC LIMIT 5;"

# Check scoring progress
psql $DATABASE_URL -c "SELECT c.id, c.status, COUNT(s.id) as submissions, COUNT(sc.id) as scored FROM cycles c LEFT JOIN submissions s ON s.cycle_id = c.id AND s.deleted_at IS NULL LEFT JOIN scores sc ON sc.cycle_id = c.id WHERE c.status = 'SCORING' GROUP BY c.id, c.status;"

# Check Redis queue depth
redis-cli -u $REDIS_URL XLEN scoring_jobs

# Check scoring worker logs (Railway)
railway logs --service scoring-core --tail=100
```

### Step 2: Remediate

```bash
# Option A: Restart scoring workers
railway restart --service scoring-core

# Option B: Force complete cycle with existing scores
python scripts/force_complete_cycle.py --cycle-id <UUID>

# Option C: If orchestrator is stuck, release the lock
redis-cli -u $REDIS_URL DEL orchestrator:active_lock
```

### Step 3: Verify

```bash
# Confirm cycle completed
psql $DATABASE_URL -c "SELECT id, status, completed_at FROM cycles WHERE id = '<UUID>';"

# Confirm signal published
curl -H "Authorization: Bearer $TOKEN" https://api.crowdquant.io/signal/latest

# Check for new errors
railway logs --service crowdquant-api --tail=50 --grep="ERROR"
```

### Step 4: Post-Mortem

- Document root cause in incident log
- Update this runbook if new failure mode discovered
- Consider adding alert for this scenario if not already covered
