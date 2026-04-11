package main

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"time"

	"github.com/gin-gonic/gin"
)

func sseDocument(c *gin.Context) {
	id := c.Param("id")
	ctx := c.Request.Context()

	c.Header("Content-Type", "text/event-stream")
	c.Header("Cache-Control", "no-cache")
	c.Header("Connection", "keep-alive")
	c.Header("X-Accel-Buffering", "no")
	c.Status(http.StatusOK)

	flusher, ok := c.Writer.(http.Flusher)
	if !ok {
		c.JSON(http.StatusInternalServerError, gin.H{"error": "streaming not supported"})
		return
	}

	ticker := time.NewTicker(500 * time.Millisecond)
	defer ticker.Stop()

	timeout := time.After(120 * time.Second)

	for {
		select {
		case <-ctx.Done():
			return
		case <-timeout:
			writeSSE(c.Writer, "timeout", `{"status":"timeout"}`)
			flusher.Flush()
			return
		case <-ticker.C:
			data, status, err := fetchDocumentJSON(context.Background(), id)
			if err != nil {
				writeSSE(c.Writer, "error", fmt.Sprintf(`{"error":"%s"}`, err.Error()))
				flusher.Flush()
				return
			}
			writeSSE(c.Writer, "status", string(data))
			flusher.Flush()

			if status == "completed" || status == "failed" {
				return
			}
		}
	}
}

func fetchDocumentJSON(ctx context.Context, id string) ([]byte, string, error) {
	var text, status string
	var similarity *float64
	var matches []byte
	var aiSuspected *bool
	var aiConf *float64

	err := db.QueryRow(ctx,
		`SELECT text, status, similarity, matches, ai_generated_suspected, ai_confidence FROM documents WHERE id = $1`,
		id,
	).Scan(&text, &status, &similarity, &matches, &aiSuspected, &aiConf)
	if err != nil {
		return nil, "", err
	}

	resp := gin.H{
		"id":     id,
		"status": status,
	}
	if status == "completed" && similarity != nil {
		resp["similarity"] = *similarity
		reportMatches, explanation := parseReport(matches)
		resp["matches"] = reportMatches
		if explanation != nil {
			resp["explanation"] = explanation
		} else {
			resp["explanation"] = buildFallbackExplanation(*similarity, aiConf, reportMatches)
		}
		if aiSuspected != nil {
			resp["ai_generated_suspected"] = *aiSuspected
		}
		if aiConf != nil {
			resp["ai_confidence"] = *aiConf
		}
	}

	data, err := json.Marshal(resp)
	return data, status, err
}

func writeSSE(w io.Writer, event, data string) {
	fmt.Fprintf(w, "event: %s\ndata: %s\n\n", event, data)
}
