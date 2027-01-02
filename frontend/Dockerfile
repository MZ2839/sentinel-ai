FROM node:26-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# Only built when e2e/compose.yaml asks for it. Keep the version the same as in package.json.
FROM mcr.microsoft.com/playwright:v1.66.1-noble AS e2e
WORKDIR /app
RUN chown pwuser /app
USER pwuser
COPY --chown=pwuser package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY --chown=pwuser . .
CMD ["npx", "playwright", "test"]

FROM nginxinc/nginx-unprivileged:1.31.7-alpine3.24
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
