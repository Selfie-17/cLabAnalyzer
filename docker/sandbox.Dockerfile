# Minimal Alpine Linux container for C Sandbox execution
FROM alpine:3.19

RUN apk add --no-cache gcc musl-dev libc-dev

WORKDIR /sandbox

# Create unprivileged runner user
RUN adduser -D -u 1000 sandboxuser
USER sandboxuser

ENTRYPOINT ["/bin/sh"]
