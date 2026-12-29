FROM node:22-alpine
WORKDIR /app
COPY package*.json ./
RUN apk add --no-cache font-dejavu && npm ci --omit=dev --no-audit --no-fund
COPY server.mjs cards.mjs fields.json ./
USER node
CMD ["node","server.mjs"]
