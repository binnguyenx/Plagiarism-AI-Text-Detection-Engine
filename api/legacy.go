package main

import (
	"net/http"

	"github.com/gin-gonic/gin"
)

// handleLegacyCheck proxies to Python or returns processing - for minimal, return mock
func handleLegacyCheck(c *gin.Context) {
	var req struct {
		Text string `json:"text"`
	}
	if err := c.ShouldBindJSON(&req); err != nil || req.Text == "" {
		c.JSON(http.StatusBadRequest, gin.H{"error": "text required"})
		return
	}
	// In full flow: create document, return 202. For sync UI: call worker or inline.
	// Minimal: trigger async and return mock, or we keep Python for sync /api/check
	c.JSON(http.StatusOK, gin.H{
		"similarity":            0.0,
		"ai_generated_suspected": false,
		"matches":               []gin.H{},
		"message":               "Use POST /api/v1/documents for async processing",
	})
}

func handleMock(c *gin.Context) {
	c.JSON(http.StatusOK, gin.H{
		"similarity":            0.92,
		"ai_generated_suspected": true,
		"ai_confidence":          0.87,
		"matches": []gin.H{
			{"text": "Machine learning is a subset of artificial intelligence.", "source": "Paper A", "score": 0.98, "cosine": 0.97, "jaccard": 0.99},
			{"text": "Deep learning uses neural networks with multiple layers.", "source": "Paper C", "score": 0.75, "cosine": 0.74, "jaccard": 0.76},
		},
	})
}
