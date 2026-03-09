package main

import (
	"context"
	"encoding/json"
	"net/http"

	"github.com/gin-gonic/gin"
	"github.com/google/uuid"
)

func parseMatches(b []byte) interface{} {
	if len(b) == 0 {
		return []gin.H{}
	}
	var m []gin.H
	_ = json.Unmarshal(b, &m)
	return m
}

func postDocument(c *gin.Context) {
	var req struct {
		Text string `json:"text" binding:"required"`
	}
	if err := c.ShouldBindJSON(&req); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": "text required"})
		return
	}

	id := uuid.New().String()
	ctx := context.Background()

	_, err := db.Exec(ctx,
		`INSERT INTO documents (id, text, status) VALUES ($1, $2, 'processing')`,
		id, req.Text,
	)
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}

	if err := rdb.RPush(ctx, queue, id).Err(); err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}

	c.Header("Location", "/api/v1/documents/"+id)
	c.JSON(http.StatusAccepted, gin.H{
		"id":     id,
		"status": "processing",
	})
}

func getDocument(c *gin.Context) {
	id := c.Param("id")
	ctx := context.Background()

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
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}

	resp := gin.H{
		"id":     id,
		"text":   text,
		"status": status,
	}
	if status == "completed" && similarity != nil {
		resp["similarity"] = *similarity
		resp["matches"] = parseMatches(matches)
		if aiSuspected != nil {
			resp["ai_generated_suspected"] = *aiSuspected
		} else {
			resp["ai_generated_suspected"] = *similarity > 0.85
		}
		if aiConf != nil {
			resp["ai_confidence"] = *aiConf
		}
	}

	c.JSON(http.StatusOK, resp)
}
