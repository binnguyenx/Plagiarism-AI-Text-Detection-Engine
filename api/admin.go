package main

import (
	"context"
	"encoding/json"
	"net/http"
	"strconv"
	"strings"
	"time"

	"github.com/gin-gonic/gin"
)

func adminAuth() gin.HandlerFunc {
	expected := getEnv("ADMIN_TOKEN", "dev-admin-token")
	return func(c *gin.Context) {
		token := strings.TrimSpace(c.GetHeader("X-Admin-Token"))
		if token == "" || token != expected {
			c.JSON(http.StatusUnauthorized, gin.H{"error": "unauthorized"})
			c.Abort()
			return
		}
		c.Next()
	}
}

func ensureAdminSchema(ctx context.Context) error {
	stmts := []string{
		`ALTER TABLE failed_jobs ADD COLUMN IF NOT EXISTS status VARCHAR(20) NOT NULL DEFAULT 'pending_retry'`,
		`ALTER TABLE failed_jobs ADD COLUMN IF NOT EXISTS retry_count INT NOT NULL DEFAULT 0`,
		`ALTER TABLE failed_jobs ADD COLUMN IF NOT EXISTS last_retry_at TIMESTAMPTZ`,
		`ALTER TABLE failed_jobs ADD COLUMN IF NOT EXISTS retried_by VARCHAR(100)`,
		`CREATE TABLE IF NOT EXISTS admin_actions (
			id SERIAL PRIMARY KEY,
			action VARCHAR(50) NOT NULL,
			target_type VARCHAR(30) NOT NULL,
			target_id VARCHAR(100) NOT NULL,
			actor VARCHAR(100) NOT NULL,
			payload_json JSONB,
			created_at TIMESTAMPTZ DEFAULT NOW()
		)`,
		`CREATE INDEX IF NOT EXISTS idx_failed_jobs_status_created ON failed_jobs(status, created_at DESC)`,
		`CREATE INDEX IF NOT EXISTS idx_documents_status_created ON documents(status, created_at DESC)`,
	}
	for _, s := range stmts {
		if _, err := db.Exec(ctx, s); err != nil {
			return err
		}
	}
	return nil
}

func adminMetrics(c *gin.Context) {
	ctx := context.Background()
	queueDepth := rdb.LLen(ctx, queue).Val()

	var processing, failed, completed, total, stuck int64
	_ = db.QueryRow(ctx, `SELECT COUNT(*) FROM documents WHERE status='processing'`).Scan(&processing)
	_ = db.QueryRow(ctx, `SELECT COUNT(*) FROM documents WHERE status='failed'`).Scan(&failed)
	_ = db.QueryRow(ctx, `SELECT COUNT(*) FROM documents WHERE status='completed'`).Scan(&completed)
	_ = db.QueryRow(ctx, `SELECT COUNT(*) FROM documents`).Scan(&total)
	_ = db.QueryRow(ctx, `SELECT COUNT(*) FROM documents WHERE status='processing' AND created_at < NOW() - INTERVAL '5 minutes'`).Scan(&stuck)

	successRate := 0.0
	if total > 0 {
		successRate = float64(completed) / float64(total)
	}

	c.JSON(http.StatusOK, gin.H{
		"queue_depth":     queueDepth,
		"processing":      processing,
		"failed":          failed,
		"completed":       completed,
		"total_documents": total,
		"stuck_jobs":      stuck,
		"success_rate":    successRate,
	})
}

func adminListFailedJobs(c *gin.Context) {
	ctx := context.Background()
	limit := 50
	offset := 0
	if v, err := strconv.Atoi(c.DefaultQuery("limit", "50")); err == nil && v > 0 && v <= 200 {
		limit = v
	}
	if v, err := strconv.Atoi(c.DefaultQuery("offset", "0")); err == nil && v >= 0 {
		offset = v
	}
	status := c.Query("status")

	query := `
		SELECT f.id, f.doc_id::text, f.error, f.retries, f.retry_count, f.status, f.created_at, f.last_retry_at, d.status
		FROM failed_jobs f
		LEFT JOIN documents d ON d.id = f.doc_id
	`
	args := []interface{}{}
	if status != "" {
		query += ` WHERE f.status = $1`
		args = append(args, status)
	}
	query += ` ORDER BY f.created_at DESC LIMIT $` + strconv.Itoa(len(args)+1) + ` OFFSET $` + strconv.Itoa(len(args)+2)
	args = append(args, limit, offset)

	rows, err := db.Query(ctx, query, args...)
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	defer rows.Close()

	items := []gin.H{}
	for rows.Next() {
		var (
			id          int64
			docID       string
			errText     string
			retries     int
			retryCount  int
			fStatus     string
			createdAt   time.Time
			lastRetryAt *time.Time
			docStatus   *string
		)
		if scanErr := rows.Scan(&id, &docID, &errText, &retries, &retryCount, &fStatus, &createdAt, &lastRetryAt, &docStatus); scanErr != nil {
			continue
		}
		items = append(items, gin.H{
			"id":            id,
			"doc_id":        docID,
			"error":         errText,
			"retries":       retries,
			"retry_count":   retryCount,
			"status":        fStatus,
			"created_at":    createdAt,
			"last_retry_at": lastRetryAt,
			"doc_status":    docStatus,
		})
	}
	c.JSON(http.StatusOK, gin.H{"items": items, "limit": limit, "offset": offset})
}

func adminRetryFailedJob(c *gin.Context) {
	id := c.Param("id")
	actor := c.GetHeader("X-Admin-Actor")
	if actor == "" {
		actor = "admin"
	}
	retried, err := retryFailedJobsByIDs([]string{id}, actor, 1)
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	if len(retried) == 0 {
		c.JSON(http.StatusConflict, gin.H{"error": "job not retriable"})
		return
	}
	c.JSON(http.StatusOK, gin.H{"retried": retried})
}

func adminRetryFailedJobsBulk(c *gin.Context) {
	var req struct {
		IDs      []string `json:"ids"`
		MaxItems int      `json:"max_items"`
	}
	if err := c.ShouldBindJSON(&req); err != nil || len(req.IDs) == 0 {
		c.JSON(http.StatusBadRequest, gin.H{"error": "ids required"})
		return
	}
	maxItems := req.MaxItems
	if maxItems <= 0 || maxItems > 200 {
		maxItems = 100
	}
	actor := c.GetHeader("X-Admin-Actor")
	if actor == "" {
		actor = "admin"
	}
	retried, err := retryFailedJobsByIDs(req.IDs, actor, maxItems)
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	c.JSON(http.StatusOK, gin.H{"retried_count": len(retried), "retried": retried})
}

func retryFailedJobsByIDs(ids []string, actor string, maxItems int) ([]string, error) {
	ctx := context.Background()
	retried := []string{}
	for _, raw := range ids {
		if len(retried) >= maxItems {
			break
		}
		var docID string
		var curStatus string
		err := db.QueryRow(ctx, `
			SELECT f.doc_id::text, f.status
			FROM failed_jobs f
			WHERE f.id::text = $1
			ORDER BY f.created_at DESC
			LIMIT 1
		`, raw).Scan(&docID, &curStatus)
		if err != nil || curStatus == "resolved" {
			continue
		}

		tx, txErr := db.Begin(ctx)
		if txErr != nil {
			return retried, txErr
		}

		var docStatus string
		lockErr := tx.QueryRow(ctx, `SELECT status FROM documents WHERE id = $1 FOR UPDATE`, docID).Scan(&docStatus)
		if lockErr != nil || docStatus == "processing" {
			_ = tx.Rollback(ctx)
			continue
		}
		if docStatus != "failed" {
			_, _ = tx.Exec(ctx, `UPDATE failed_jobs SET status='resolved' WHERE id::text = $1`, raw)
			_ = tx.Commit(ctx)
			continue
		}

		if _, execErr := tx.Exec(ctx, `UPDATE documents SET status='processing' WHERE id = $1`, docID); execErr != nil {
			_ = tx.Rollback(ctx)
			continue
		}
		if _, execErr := tx.Exec(ctx, `
			UPDATE failed_jobs
			SET status='retried', retry_count=retry_count+1, last_retry_at=NOW(), retried_by=$2
			WHERE id::text = $1
		`, raw, actor); execErr != nil {
			_ = tx.Rollback(ctx)
			continue
		}
		payload, _ := json.Marshal(gin.H{"failed_job_id": raw, "doc_id": docID})
		_, _ = tx.Exec(ctx, `
			INSERT INTO admin_actions(action, target_type, target_id, actor, payload_json)
			VALUES ('retry', 'failed_job', $1, $2, $3::jsonb)
		`, raw, actor, string(payload))

		if commitErr := tx.Commit(ctx); commitErr != nil {
			continue
		}
		if err := rdb.RPush(ctx, queue, docID).Err(); err != nil {
			continue
		}
		retried = append(retried, docID)
	}
	return retried, nil
}
