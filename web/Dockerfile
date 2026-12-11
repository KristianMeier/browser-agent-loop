# Trin 1: byg React-koden til almindelige HTML-, JS- og CSS-filer.
FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# Trin 2: kun de færdige filer og en lille webserver kommer med i det endelige image.
FROM nginx:1.29-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
