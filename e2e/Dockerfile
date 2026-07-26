FROM node:22-bookworm-slim

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY playwright.config.ts ./
COPY e2e ./e2e

RUN npx playwright install --with-deps chromium firefox webkit

CMD ["npx", "playwright", "test"]
