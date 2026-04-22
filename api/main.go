package main

import (
	"context"
	"log"
	"os"

	"github.com/gin-gonic/gin"
	"github.com/jackc/pgx/v5/pgxpool"
	"github.com/redis/go-redis/v9"
)

var (
	db    *pgxpool.Pool
	rdb   *redis.Client
	queue = "doc:queue"
)

func main() {
	ctx := context.Background()
	var err error

	dbURL := getEnv("DATABASE_URL", "postgres://postgres:postgres@localhost:5432/similarity?sslmode=disable")
	db, err = pgxpool.New(ctx, dbURL)
	if err != nil {
		log.Fatalf("db: %v", err)
	}
	defer db.Close()

	redisURL := getEnv("REDIS_URL", "redis://localhost:6379")
	opt, _ := redis.ParseURL(redisURL)
	if opt == nil {
		opt = &redis.Options{Addr: "localhost:6379"}
	}
	rdb = redis.NewClient(opt)
	defer rdb.Close()

	if err := rdb.Ping(ctx).Err(); err != nil {
		log.Fatalf("redis: %v", err)
	}
	if err := ensureAdminSchema(ctx); err != nil {
		log.Fatalf("admin schema: %v", err)
	}

	r := gin.Default()
	frontend := getEnv("FRONTEND_DIR", "../frontend")
	r.Static("/static", frontend)
	r.GET("/", func(c *gin.Context) {
		c.File(frontend + "/index.html")
	})
	r.GET("/admin", func(c *gin.Context) {
		c.File(frontend + "/admin.html")
	})

	v1 := r.Group("/api/v1")
	{
		v1.POST("/documents", postDocument)
		v1.GET("/documents/:id", getDocument)
		v1.GET("/documents/:id/events", sseDocument)
	}

	admin := v1.Group("/admin", adminAuth())
	{
		admin.GET("/metrics", adminMetrics)
		admin.GET("/failed-jobs", adminListFailedJobs)
		admin.POST("/failed-jobs/:id/retry", adminRetryFailedJob)
		admin.POST("/failed-jobs/retry-bulk", adminRetryFailedJobsBulk)
	}

	// Legacy sync + mock for UI
	r.POST("/api/check", handleLegacyCheck)
	r.GET("/api/mock", handleMock)

	log.Println("API listening on :8080")
	r.Run(":8080")
}

func getEnv(k, d string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return d
}
