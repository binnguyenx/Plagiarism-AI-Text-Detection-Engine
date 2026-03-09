FROM golang:1.23-alpine AS build
WORKDIR /app
COPY api/go.mod api/go.sum* ./
RUN go mod tidy 2>/dev/null || true
COPY api/ .
RUN CGO_ENABLED=0 go build -o api .

FROM alpine:3.19
WORKDIR /app
COPY --from=build /app/api .
COPY frontend /app/frontend
EXPOSE 8080
CMD ["./api"]
