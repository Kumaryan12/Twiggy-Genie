FROM node:24.16.0-bookworm-slim AS build
WORKDIR /srv
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
ARG NEXT_PUBLIC_API_URL
RUN test -n "$NEXT_PUBLIC_API_URL" && npm run build && npm prune --omit=dev

FROM node:24.16.0-bookworm-slim
WORKDIR /srv
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1
COPY --from=build --chown=node:node /srv/node_modules ./node_modules
COPY --from=build --chown=node:node /srv/.next ./.next
COPY --from=build /srv/package.json /srv/next.config.ts /srv/tsconfig.json /srv/start.mjs ./
USER node
STOPSIGNAL SIGTERM
CMD ["node", "start.mjs"]
