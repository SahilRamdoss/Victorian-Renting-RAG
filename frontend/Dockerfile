FROM node:22-slim

WORKDIR /app

COPY root/package.json root/package-lock.json ./
RUN npm ci

COPY root/ .
RUN npm run build

EXPOSE 3000
CMD ["npm", "run", "start"]