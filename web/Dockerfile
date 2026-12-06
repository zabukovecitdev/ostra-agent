# syntax=docker/dockerfile:1

# ---- build: compile the React app to static files ----
FROM node:22-alpine AS build
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# ---- runtime: nginx serving the files and proxying /research to the API ----
FROM nginx:1.29-alpine

# Remove setuid/setgid bits so no binary in the image can raise privileges,
# and drop the stock config and entrypoint scripts (they write to /etc).
RUN find / -xdev -perm /6000 -type f -exec chmod a-s {} + \
 && rm -rf /etc/nginx/conf.d /docker-entrypoint.d /docker-entrypoint.sh /usr/share/nginx/html/*

COPY nginx.conf /etc/nginx/nginx.conf
COPY --from=build /web/dist /usr/share/nginx/html

EXPOSE 8080

# Numeric UID so Kubernetes `runAsNonRoot` can verify it.
USER 10001:10001
ENTRYPOINT ["nginx", "-g", "daemon off;"]
