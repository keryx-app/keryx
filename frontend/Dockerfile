FROM node:22-alpine AS base

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

# Local development (docker-compose targets this stage explicitly; source is
# bind-mounted over the copy below for hot reload).
FROM base AS dev

COPY . .

EXPOSE 3000

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

FROM base AS build

COPY . .
RUN npm run build

# Production runtime (default/last stage — this is what a plain `docker build`
# with no --target produces, i.e. what Railway builds).
FROM node:22-alpine AS production

WORKDIR /app

RUN npm install -g serve

COPY --from=build /app/dist ./dist

EXPOSE 3000

CMD ["serve", "-s", "dist", "-l", "3000"]
