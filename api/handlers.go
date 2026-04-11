package main

import (
	"context"
	"encoding/json"
	"net/http"

	"github.com/gin-gonic/gin"
	"github.com/google/uuid"
)

func parseReport(b []byte) ([]gin.H, gin.H) {
	if len(b) == 0 {
		return []gin.H{}, nil
	}

	var items []gin.H
	if err := json.Unmarshal(b, &items); err == nil {
		return items, nil
	}

	var payload struct {
		Items       []gin.H `json:"items"`
		Explanation gin.H   `json:"explanation"`
	}
	if err := json.Unmarshal(b, &payload); err == nil {
		if payload.Items == nil {
			payload.Items = []gin.H{}
		}
		return payload.Items, payload.Explanation
	}

	return []gin.H{}, nil
}

func buildFallbackExplanation(similarity float64, aiConf *float64, matches []gin.H) gin.H {
	semantic := similarity
	lexical := 0.0
	for _, m := range matches {
		if raw, ok := m["jaccard"]; ok {
			switch v := raw.(type) {
			case float64:
				if v > lexical {
					lexical = v
				}
			}
		}
	}

	var aiRisk interface{} = nil
	if aiConf != nil {
		aiRisk = *aiConf
	}

	topFactors := []string{}
	if semantic >= 0.8 {
		topFactors = append(topFactors, "High semantic similarity with corpus candidates")
	} else if semantic >= 0.6 {
		topFactors = append(topFactors, "Moderate semantic similarity detected")
	}
	if lexical >= 0.5 {
		topFactors = append(topFactors, "Strong sentence-level lexical overlap found")
	} else if lexical >= 0.3 {
		topFactors = append(topFactors, "Some lexical overlap detected")
	}
	if aiConf == nil {
		topFactors = append(topFactors, "AI signal unavailable")
	}
	if len(topFactors) == 0 {
		topFactors = append(topFactors, "Low evidence of overlap")
	}

	return gin.H{
		"final_score": similarity,
		"score_breakdown": gin.H{
			"semantic": semantic,
			"lexical":  lexical,
			"ai_risk":  aiRisk,
		},
		"top_factors": topFactors,
		"disclaimer":  "AI signal is supportive, not a plagiarism verdict.",
	}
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
		reportMatches, explanation := parseReport(matches)
		resp["matches"] = reportMatches
		if explanation != nil {
			resp["explanation"] = explanation
		} else {
			resp["explanation"] = buildFallbackExplanation(*similarity, aiConf, reportMatches)
		}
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
